import asyncio
import uuid
from beanie import PydanticObjectId
from backend.core.config import settings
from backend.core.celery_app import worker_available
import logging
from fastapi import APIRouter, Depends, HTTPException, Query
from typing import List, Optional, Literal
from beanie.operators import RegEx, In

from backend.core.security import get_current_user
from backend.models.user import UserProfile
from backend.models.job import JobPosting, JobStatus
from backend.schemas.common import PaginatedResponse, APIResponse
from backend.schemas.job import JobFilters, JobResponse
from pydantic import BaseModel, Field, ConfigDict

logger = logging.getLogger(__name__)

_local_crawl_tasks: dict[str, str] = {}

async def _run_local_crawl(task_id: str, search_query: Optional[str], user_id: str, location: Optional[str] = None):
    _local_crawl_tasks[task_id] = "PENDING"
    try:
        from backend.workers.crawlers import _async_crawl_all_sources
        report = await _async_crawl_all_sources(search_query=search_query, user_id=user_id, close_db_on_finish=False, location=location)
        _local_crawl_tasks[task_id] = "PARTIAL" if report["state"] == "partial" else "SUCCESS"
        logger.info(f"Local crawl completed successfully for task {task_id}")
    except Exception as e:
        logger.error(f"Local crawl failed for task {task_id}: {e}")
        _local_crawl_tasks[task_id] = "FAILURE"

class CrawlRequest(BaseModel):
    search: Optional[str] = None
    location: Optional[str] = None

router = APIRouter()

def personalized_job(job, user):
    data = job.model_dump(by_alias=True, mode="json")
    match = job.user_matches.get(str(user.id), {})
    data.update(score=match.get("score", 0), match_result=match.get("match_result", {}), status=match.get("status", "NEW"))
    return JobResponse.model_validate(data)


@router.get("", response_model=APIResponse[PaginatedResponse[JobResponse]])
async def list_jobs(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(None, max_length=200),
    location: Optional[str] = Query(None, max_length=200),
    company: Optional[str] = Query(None, max_length=200),
    remote_type: Optional[str] = None, source: Optional[str] = None,
    seniority: Optional[str] = None, industry: Optional[str] = None,
    skills: Optional[str] = Query(None, max_length=300),
    min_score: Optional[float] = Query(None, ge=0, le=100),
    status: Optional[str] = None,
    posted_days: Optional[int] = Query(None, ge=1, le=365),
    salary_only: bool = False, include_expired: bool = False, saved: bool = False,
    sort_by: str = Query("latest", pattern="^(latest|oldest|score|company)$"),
    current_user: UserProfile = Depends(get_current_user)
):
    from backend.services.job_filters import build_job_filters
    from beanie import PydanticObjectId
    arguments = dict(locals())
    arguments.update(min_score=None, status=None)
    query = build_job_filters(**arguments)
    personal = f"user_matches.{current_user.id}"
    if min_score is not None:
        query = {"$and": [query, {f"{personal}.score": {"$gte": min_score}}]}
    if status:
        query = {"$and": [query, {f"{personal}.status": status}]}
    if saved:
        query = {"$and": [query, {"_id": {"$in": [PydanticObjectId(i) for i in current_user.saved_jobs]}}]}
    find_query = JobPosting.find(query)
    total = await find_query.count()
    sorts = {"latest": [("discovered_at", -1)], "oldest": [("discovered_at", 1)], "score": [(f"{personal}.score", -1)], "company": [("company", 1)]}
    jobs = await find_query.sort(sorts[sort_by] + [("_id", 1)]).skip((page - 1) * page_size).limit(page_size).to_list()
    return APIResponse(success=True, data=PaginatedResponse(
        items=[personalized_job(j, current_user) for j in jobs],
        total=total, page=page, page_size=page_size, pages=(total + page_size - 1) // page_size))

class ListingText(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    resume_id: Optional[PydanticObjectId] = None
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=30000)


@router.post("/compare", response_model=APIResponse[dict])
async def compare_listing(listing: ListingText, current_user: UserProfile = Depends(get_current_user)):
    from backend.services.recommendations import matching_resume
    from backend.services.eligibility import experience_band, required_years, skills_in, plain_text, graduation_years, profile_skills
    resume = await matching_resume(current_user, listing.resume_id)
    if not resume:
        raise HTTPException(422, "Upload a résumé before comparing an opening.")
    text = plain_text(listing.description)
    skills = skills_in(listing.title + " " + text)
    known = profile_skills(resume)
    return APIResponse(data={
        "resume": resume.title,
        "level": experience_band(listing.title, text),
        "batches": graduation_years(listing.title + " " + text),
        "minimum": required_years(listing.title, text),
        "shared": [skill for skill in skills if skill.casefold() in known],
        "other": [skill for skill in skills if skill.casefold() not in known],
    })


@router.get("/shortlist", response_model=APIResponse[dict])
async def get_shortlist(
    role: Optional[str] = Query(None, max_length=180),
    location: Optional[str] = Query(None, max_length=180),
    experience: Optional[Literal["early", "fresher", "intern", "experienced", "unknown", "any"]] = None,
    posted_days: Optional[int] = Query(None, ge=1, le=90),
    skills_only: bool = False,
    resume_id: Optional[PydanticObjectId] = None,
    batch: Optional[int] = Query(None, ge=2000, le=2099),
    min_skills: int = Query(0, ge=0, le=10),
    order: Literal["recommended", "newest"] = "recommended",
    remote_india: Optional[bool] = None, page: int = Query(1, ge=1, le=10000),
    page_size: int = Query(12, ge=1, le=50), current_user: UserProfile = Depends(get_current_user)
):
    from backend.services.recommendations import shortlist
    return APIResponse(data=await shortlist(
        current_user, role, location, experience, remote_india, page, page_size,
        posted_days=posted_days, order=order, skills_only=skills_only, min_skills=min_skills, batch=batch,
        resume_id=resume_id,
    ))


@router.get("/facets", response_model=APIResponse[dict])
async def job_facets(current_user: UserProfile = Depends(get_current_user)):
    collection = JobPosting.get_motor_collection()
    return APIResponse(success=True, data={
        "sources": sorted(x for x in await collection.distinct("source_name") if x),
        "seniority": sorted(x for x in await collection.distinct("seniority_level") if x),
        "industries": sorted(x for x in await collection.distinct("industry") if x),
        "saved_jobs": current_user.saved_jobs,
    })

@router.put("/{id}/save", response_model=APIResponse[dict])
async def save_job(id: str, current_user: UserProfile = Depends(get_current_user)):
    from beanie import PydanticObjectId
    if not PydanticObjectId.is_valid(id) or not await JobPosting.get(id):
        raise HTTPException(status_code=404, detail="Job not found")
    await current_user.update({"$addToSet": {"saved_jobs": id}})
    return APIResponse(success=True, data={"saved": True})

@router.delete("/{id}/save", response_model=APIResponse[dict])
async def unsave_job(id: str, current_user: UserProfile = Depends(get_current_user)):
    await current_user.update({"$pull": {"saved_jobs": id}})
    return APIResponse(success=True, data={"saved": False})

@router.post("/crawl", response_model=APIResponse[str])
async def trigger_crawl(req: Optional[CrawlRequest] = None, current_user: UserProfile = Depends(get_current_user)):
    """Trigger a crawl task via Celery if available, or in-process background task if Redis is offline"""
    search_str = req.search if req else None
    user_id_str = str(current_user.id)

    if settings.DEMO_MODE:
        raise HTTPException(409, "Demo mode uses example listings. Live discovery requires persistent mode.")
    city = req.location if req else None
    if await asyncio.to_thread(worker_available):
        from backend.workers.crawlers import crawl_all_sources
        task = await asyncio.to_thread(crawl_all_sources.delay, search_str, user_id_str, city)
        return APIResponse(data=task.id, message="Discovery queued")
    if settings.APP_ENV == "production":
        raise HTTPException(503, "Discovery worker unavailable. Existing listings are still available.")
    task_id = str(uuid.uuid4())
    _local_crawl_tasks[task_id] = "PENDING"
    asyncio.create_task(_run_local_crawl(task_id, search_str, user_id_str, city))
    return APIResponse(data=task_id, message="Local discovery started")


@router.get("/discovery/latest", response_model=APIResponse[dict])
async def latest_discovery(current_user: UserProfile = Depends(get_current_user)):
    from backend.core.database import get_database
    report = await get_database().discovery.find_one({"_id": "latest"}, {"_id": 0})
    return APIResponse(data=report or {"state": "demo" if settings.DEMO_MODE else "never", "sources": []})


@router.get("/crawl/status/{task_id}", response_model=APIResponse[str])
async def get_crawl_status(task_id: str, current_user: UserProfile = Depends(get_current_user)):
    """Check status of a background crawl task"""
    if task_id in _local_crawl_tasks:
        return APIResponse(success=True, data=_local_crawl_tasks[task_id])
    try:
        from backend.core.celery_app import celery_app
        res = celery_app.AsyncResult(task_id)
        state = await asyncio.to_thread(lambda: res.status)
        if state == "SUCCESS" and isinstance(res.result, dict) and res.result.get("state") == "partial":
            state = "PARTIAL"
        return APIResponse(data=state)
    except Exception:
        raise HTTPException(503, "Could not read discovery status")

@router.post("/score", response_model=APIResponse[str])
async def trigger_score(current_user: UserProfile = Depends(get_current_user)):
    """Manually trigger the scoring task"""
    if not settings.GEMINI_API_KEY or not await asyncio.to_thread(worker_available):
        raise HTTPException(503, "AI scoring needs a configured provider and an available worker.")
    from backend.workers.scorer import score_new_jobs
    task = await asyncio.to_thread(score_new_jobs.delay, str(current_user.id))
    return APIResponse(data=task.id, message="Scoring queued")

@router.get("/{id}", response_model=APIResponse[JobResponse])
async def get_job(id: str, current_user: UserProfile = Depends(get_current_user)):
    """Get a single job by ID"""
    if not PydanticObjectId.is_valid(id):
        raise HTTPException(404, "Job not found")
    job = await JobPosting.get(id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
        
    return APIResponse(success=True, data=personalized_job(job, current_user))

@router.post("/{id}/score", response_model=APIResponse[JobResponse])
async def score_single_job(id: str, current_user: UserProfile = Depends(get_current_user)):
    """Synchronously score a single job"""
    if not PydanticObjectId.is_valid(id):
        raise HTTPException(404, "Job not found")
    job = await JobPosting.get(id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
        
    from backend.core.config import settings
    if not settings.GEMINI_API_KEY:
        raise HTTPException(status_code=503, detail="Configure GEMINI_API_KEY to enable AI matching")
    from backend.models.resume import Resume
    from backend.services.ai_matcher import ai_matcher
    
    active_resumes = await Resume.find(Resume.is_active == True, {"user_id": current_user.to_ref()}).sort("-created_at").limit(1).to_list()
    if not active_resumes:
        raise HTTPException(status_code=400, detail="No active resumes found. Upload and activate a resume first.")
        
    try:
        updated_job = await ai_matcher.score_job(job, active_resumes, current_user)
        await JobPosting.find_one(JobPosting.id == job.id).update({"$set": {f"user_matches.{current_user.id}": {"score": updated_job.score, "match_result": updated_job.match_result, "status": updated_job.status}}})
        updated_job = await JobPosting.get(id)
        return APIResponse(success=True, data=personalized_job(updated_job, current_user))
    except (ValueError, RuntimeError):
        raise HTTPException(503, "AI scoring unavailable. Your shortlist still works.")

