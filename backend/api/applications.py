import asyncio
from pymongo.errors import DuplicateKeyError
from backend.core.celery_app import worker_available
from backend.core.config import settings
import logging
from typing import List, Optional
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from beanie import PydanticObjectId

from backend.core.security import get_current_user
from backend.models.user import UserProfile
from backend.models.job import JobPosting, JobStatus
from backend.models.resume import Resume
from backend.models.application import JobApplication, ApplicationStatus
from backend.schemas.common import APIResponse
from backend.schemas.application import ApplicationResponse, ApplicationStartRequest
from backend.automation.policy import readiness

router = APIRouter()
logger = logging.getLogger(__name__)

@router.get("", response_model=APIResponse[List[ApplicationResponse]])
async def list_applications(
    status: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: UserProfile = Depends(get_current_user)
):
    """List all job applications for the authenticated user."""
    filters = [{"user_id": current_user.to_ref()}]
    if status:
        filters.append(JobApplication.status == status)

    apps = await JobApplication.find(*filters).sort([("updated_at", -1), ("_id", 1)]).skip(offset).limit(limit).to_list()

    # Clean serialization for ObjectId fields to prevent Pydantic 500 errors
    items = []
    for app in apps:
        data = app.model_dump(by_alias=True, mode="json")
        data["_id"] = str(app.id)
        data["user_id"] = str(app.user_id.ref.id if hasattr(app.user_id, "ref") else app.user_id)
        data["job_id"] = str(app.job_id.ref.id if hasattr(app.job_id, "ref") else app.job_id)
        if app.resume_id:
            data["resume_id"] = str(app.resume_id.ref.id if hasattr(app.resume_id, "ref") else app.resume_id)
        items.append(ApplicationResponse.model_validate(data))

    return APIResponse(success=True, data=items)

@router.get("/stats", response_model=APIResponse[dict])
async def application_counts(current_user: UserProfile = Depends(get_current_user)):
    pipeline = [{"$match": {"user_id": current_user.to_ref()}},
                {"$group": {"_id": "$status", "count": {"$sum": 1}}}]
    rows = await JobApplication.get_motor_collection().aggregate(pipeline).to_list(None)
    counts = {row["_id"]: row["count"] for row in rows}
    return APIResponse(data={"counts": counts, "total": sum(counts.values()),
                             "submitted": counts.get("SUBMITTED", 0) + counts.get("SELF_REPORTED", 0),
                             "active": counts.get("QUEUED", 0) + counts.get("APPLYING", 0),
                             "manual": counts.get("REQUIRES_MANUAL_INTERVENTION", 0) + counts.get("FAILED", 0)})


@router.post("/start/{job_id}", response_model=APIResponse[ApplicationResponse])
async def start_job_application(
    job_id: str,
    request_data: Optional[ApplicationStartRequest] = None,
    current_user: UserProfile = Depends(get_current_user)
):
    """Start an automated job application for a specific job posting."""
    if not PydanticObjectId.is_valid(job_id):
        raise HTTPException(404, "Opening not found")
    job = await JobPosting.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job posting not found.")

    if settings.DEMO_MODE or job.is_demo:
        raise HTTPException(409, "Sample openings cannot receive applications.")
    if job.expires_at and job.expires_at.replace(tzinfo=timezone.utc) <= datetime.now(timezone.utc):
        raise HTTPException(409, "This opening has expired.")
    mode = request_data.mode if request_data and request_data.mode else "DRY_RUN"

    if mode == "LIVE" and await JobApplication.find_one({"user_id": current_user.to_ref(), "job_id": job.to_ref(), "status": "SELF_REPORTED"}):
        raise HTTPException(409, "You already recorded a submission for this opening.")
    # Resolve best resume
    resume = None
    if request_data and request_data.resume_id:
        if not PydanticObjectId.is_valid(request_data.resume_id):
            raise HTTPException(404, "Resume not found")
        resume = await Resume.get(request_data.resume_id)
        if not resume or not resume.is_active or str(resume.user_id.ref.id if hasattr(resume.user_id, "ref") else resume.user_id.id) != str(current_user.id):
            raise HTTPException(status_code=404, detail="Resume not found")
    if not resume:
        resume = await Resume.find(
            {"user_id": current_user.to_ref()},
            Resume.is_active == True
        ).sort([("created_at", -1)]).first_or_none()

    check = readiness(current_user, resume, job)
    if not check["ready"]:
        raise HTTPException(status_code=422, detail="; ".join(check["issues"]))
    existing = await JobApplication.find_one({"user_id": current_user.to_ref(), "job_id": job.to_ref(), "mode": mode, "status": {"$in": ["QUEUED", "APPLYING", "SUBMITTED", "REQUIRES_MANUAL_INTERVENTION"]}})
    if existing:
        raise HTTPException(status_code=409, detail="An active, submitted, or uncertain attempt already exists. Review it in Applications.")
    if not await asyncio.to_thread(worker_available):
        raise HTTPException(503, "Automation is offline. You can still apply on the employer site and record it here.")
    # Create new Application tracker record
    application = JobApplication(
        user_id=current_user,
        job_title=job.title,
        company=job.company,
        job_id=job,
        resume_id=resume,
        status=ApplicationStatus.QUEUED,
        mode=mode,
        attempt_key=f"{current_user.id}:{job.id}:{mode}",
        apply_url=job.apply_url or job.url or ""
    )
    try:
        await application.insert()
    except DuplicateKeyError:
        raise HTTPException(409, "This attempt is already tracked.")

    # Trigger Celery background worker
    try:
        from backend.workers.auto_applier import apply_to_job
        await asyncio.to_thread(apply_to_job.delay, str(application.id))
        logger.info(f"Queued background auto_apply task for Application {application.id}")
    except Exception as e:
        application.status = ApplicationStatus.REQUIRES_MANUAL_INTERVENTION
        application.error_log = "Could not confirm delivery to the worker. Review this attempt before retrying."
        await application.save()

        raise HTTPException(status_code=503, detail="Queue confirmation unavailable. Review the attempt in Applications.")

    data = application.model_dump(by_alias=True, mode="json")
    data["_id"] = str(application.id)
    data["user_id"] = str(current_user.id)
    data["job_id"] = str(job.id)
    if resume:
        data["resume_id"] = str(resume.id)

    return APIResponse(success=True, message="Automated job application started successfully.", data=ApplicationResponse.model_validate(data))

@router.put("/manual/{job_id}", response_model=APIResponse[dict])
async def record_external_application(job_id: str, current_user: UserProfile = Depends(get_current_user)):
    if not PydanticObjectId.is_valid(job_id):
        raise HTTPException(404, "Opening not found")
    job = await JobPosting.get(job_id)
    if not job or job.is_demo:
        raise HTTPException(409 if job else 404, "Only an actual opening can be recorded")
    from hashlib import sha256
    identifier = PydanticObjectId(sha256(f"manual:{current_user.id}:{job_id}".encode()).digest()[:12])
    app = JobApplication(id=identifier, user_id=current_user, job_id=job, job_title=job.title,
                         company=job.company, mode="MANUAL", status=ApplicationStatus.SELF_REPORTED,
                         apply_url=job.apply_url or job.url, completed_at=datetime.now(timezone.utc))
    try:
        await app.insert()
    except DuplicateKeyError:
        pass
    return APIResponse(data={"id": str(identifier)}, message="Recorded as applied by you")


@router.get("/{app_id}", response_model=APIResponse[ApplicationResponse])
async def get_application_details(app_id: str, current_user: UserProfile = Depends(get_current_user)):
    """Retrieve execution logs, AI answers, and screenshots for a specific application."""
    if not PydanticObjectId.is_valid(app_id):
        raise HTTPException(404, "Application not found")
    app = await JobApplication.get(app_id)
    if not app or str(app.user_id.ref.id if hasattr(app.user_id, "ref") else app.user_id.id) != str(current_user.id):
        raise HTTPException(status_code=404, detail="Application record not found.")

    data = app.model_dump(by_alias=True, mode="json")
    data["_id"] = str(app.id)
    data["user_id"] = str(app.user_id.ref.id if hasattr(app.user_id, "ref") else app.user_id)
    data["job_id"] = str(app.job_id.ref.id if hasattr(app.job_id, "ref") else app.job_id)
    if app.resume_id:
        data["resume_id"] = str(app.resume_id.ref.id if hasattr(app.resume_id, "ref") else app.resume_id)

    return APIResponse(success=True, data=ApplicationResponse.model_validate(data))

@router.get("/{app_id}/screenshots/{index}")
async def application_screenshot(app_id: str, index: int, current_user: UserProfile = Depends(get_current_user)):
    from pathlib import Path
    from fastapi.responses import FileResponse
    from backend.core.config import settings
    if not PydanticObjectId.is_valid(app_id):
        raise HTTPException(status_code=404, detail="Application not found")
    record = await JobApplication.get(app_id)
    if not record or str(record.user_id.ref.id if hasattr(record.user_id, "ref") else record.user_id.id) != str(current_user.id):
        raise HTTPException(status_code=404, detail="Application not found")
    if index < 0 or index >= len(record.screenshots):
        raise HTTPException(status_code=404, detail="Screenshot not found")
    path = Path(record.screenshots[index]).resolve()
    if not path.is_relative_to(Path(settings.STORAGE_SCREENSHOTS).resolve()) or not path.is_file():
        raise HTTPException(status_code=404, detail="Screenshot not found")
    return FileResponse(path)

@router.get("/preflight/{job_id}")
async def application_preflight(job_id: str, current_user: UserProfile = Depends(get_current_user)):
    if not PydanticObjectId.is_valid(job_id):
        raise HTTPException(status_code=404, detail="Job not found")
    job = await JobPosting.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    resume = await Resume.find({"user_id": current_user.to_ref()}, Resume.is_active == True).sort([("created_at", -1)]).first_or_none()
    return APIResponse(success=True, data=readiness(current_user, resume, job))
