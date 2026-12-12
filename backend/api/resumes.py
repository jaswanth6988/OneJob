import os
import aiofiles
import asyncio
from typing import List
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from backend.models.user import UserProfile
from backend.models.resume import Resume, RoleLabel
from backend.schemas.resume import ResumeResponse, ResumeListResponse, ResumeUpdate
from backend.schemas.common import APIResponse
from backend.core.security import get_current_user
from backend.core.config import settings
from backend.core.logging import get_logger
from backend.services.resume_parser import parse_resume
from backend.services.ai_matcher import invalidate_matches

router = APIRouter()
logger = get_logger(__name__)

@router.post("/upload", response_model=APIResponse[ResumeResponse])
async def upload_resume(
    title: str = Form(...),
    version_name: str = Form(...),
    role_label: RoleLabel = Form(RoleLabel.GENERAL),
    file: UploadFile = File(...),
    current_user: UserProfile = Depends(get_current_user)
):
    # Validate file type
    filename = os.path.basename((file.filename or "").replace("\\", "/"))
    ext = filename.split(".")[-1].lower() if filename else ""
    if ext not in ["pdf", "docx"]:
        raise HTTPException(status_code=400, detail="Only PDF and DOCX files are allowed")

    # Create storage directory
    os.makedirs(settings.STORAGE_RESUMES, exist_ok=True)
    
    # Save file
    file_id = f"{current_user.id}_{datetime.now(timezone.utc).timestamp()}_{filename}"
    file_path = os.path.join(settings.STORAGE_RESUMES, file_id)
    
    try:
        async with aiofiles.open(file_path, "wb") as f:
            content = await file.read(10 * 1024 * 1024 + 1)
            if len(content) > 10 * 1024 * 1024:
                raise HTTPException(status_code=413, detail="Resume must be smaller than 10 MB")
            await f.write(content)
            
        # Parse resume (uses AI for extraction and runs PDF parsing in executor internally)
        parsed_data = await parse_resume(file_path, ext)
        
        # Create DB record
        resume = Resume(
            user_id=current_user,
            title=title,
            version_name=version_name,
            role_label=role_label,
            file_path=file_path,
            original_filename=filename,
            file_type=ext,
            parsed_text=parsed_data.raw_text,
            skills=parsed_data.skills,
            experience=parsed_data.experience,
            education=parsed_data.education,
            certifications=parsed_data.certifications
        )
        from backend.services.resume_rating import rate_resume
        resume.ats_score = rate_resume(resume.parsed_text, resume.skills)["score"]
        await invalidate_matches(current_user.id)
        await resume.insert()
        
        return APIResponse(
            success=True,
            message="Resume uploaded and parsed successfully",
            data=ResumeResponse.model_validate(resume.model_dump(by_alias=True, mode="json"))
        )
    except Exception as e:
        logger.error("Failed to process resume upload", exc_info=True)
        # Cleanup file if it was created
        if os.path.exists(file_path):
            os.remove(file_path)
        if isinstance(e, ValueError):
            raise HTTPException(status_code=422, detail="No usable résumé text. Try a text-based PDF or DOCX.")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Could not parse this resume. Check the file and AI configuration.")

@router.get("", response_model=APIResponse[List[ResumeListResponse]])
async def list_resumes(current_user: UserProfile = Depends(get_current_user)):
    resumes = await Resume.find({"user_id": current_user.to_ref()}, Resume.is_active == True).to_list()
    return APIResponse(
        success=True,
        data=[ResumeListResponse.model_validate(r.model_dump(by_alias=True, mode="json")) for r in resumes]
    )

@router.get("/{id}", response_model=APIResponse[ResumeResponse])
async def get_resume(id: str, current_user: UserProfile = Depends(get_current_user)):
    from beanie import PydanticObjectId
    try:
        obj_id = PydanticObjectId(id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid resume ID format")

    resume = await Resume.find_one(
        Resume.id == obj_id,
        {"user_id": current_user.to_ref()},
        Resume.is_active == True
    )
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
        
    return APIResponse(
        success=True,
        data=ResumeResponse.model_validate(resume.model_dump(by_alias=True, mode="json"))
    )

@router.put("/{id}", response_model=APIResponse[ResumeResponse])
async def update_resume(
    id: str,
    update_data: ResumeUpdate,
    current_user: UserProfile = Depends(get_current_user)
):
    from beanie import PydanticObjectId
    try:
        obj_id = PydanticObjectId(id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid resume ID format")

    resume = await Resume.find_one(
        Resume.id == obj_id,
        {"user_id": current_user.to_ref()},
        Resume.is_active == True
    )
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
        
    data = update_data.model_dump(exclude_unset=True)
    if data:
        data["updated_at"] = datetime.now(timezone.utc)
        await invalidate_matches(current_user.id)
        await resume.set(data)
        resume = await Resume.get(id) # Re-fetch to get updated fields
        
    return APIResponse(
        success=True,
        message="Resume updated successfully",
        data=ResumeResponse.model_validate(resume.model_dump(by_alias=True, mode="json"))
    )

@router.delete("/{id}", response_model=APIResponse)
async def delete_resume(id: str, current_user: UserProfile = Depends(get_current_user)):
    from beanie import PydanticObjectId
    try:
        obj_id = PydanticObjectId(id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid resume ID format")

    # Use find_one with combined filter — avoids broken Link attribute comparison
    resume = await Resume.find_one(
        Resume.id == obj_id,
        {"user_id": current_user.to_ref()},
        Resume.is_active == True
    )
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    # Soft delete — sets is_active=False so it disappears from lists
    await invalidate_matches(current_user.id)
    await resume.set({"is_active": False, "updated_at": datetime.now(timezone.utc)})

    return APIResponse(success=True, message="Resume deleted successfully")

@router.get("/{id}/download")
async def download_resume(id: str, current_user: UserProfile = Depends(get_current_user)):
    from beanie import PydanticObjectId
    from fastapi.responses import FileResponse
    if not PydanticObjectId.is_valid(id):
        raise HTTPException(status_code=404, detail="Resume not found")
    resume = await Resume.find_one(Resume.id == PydanticObjectId(id), {"user_id": current_user.to_ref()}, Resume.is_active == True)
    if not resume or not os.path.isfile(resume.file_path):
        raise HTTPException(status_code=404, detail="Resume file not found")
    return FileResponse(resume.file_path, filename=resume.original_filename)

@router.get("/{id}/rating")
async def resume_rating(id: str, current_user: UserProfile = Depends(get_current_user)):
    from backend.services.resume_rating import rate_resume
    result = await get_resume(id, current_user)
    return APIResponse(success=True, data=rate_resume(result.data.parsed_text, result.data.skills))
