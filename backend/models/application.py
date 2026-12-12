from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
from enum import Enum
from pymongo import IndexModel
from pydantic import Field
from beanie import Document, Indexed, Link

from backend.models.user import UserProfile
from backend.models.job import JobPosting
from backend.models.resume import Resume

class ApplicationStatus(str, Enum):
    SELF_REPORTED = "SELF_REPORTED"
    QUEUED = "QUEUED"
    APPLYING = "APPLYING"
    SUBMITTED = "SUBMITTED"
    DRY_RUN_COMPLETE = "DRY_RUN_COMPLETE"
    REQUIRES_MANUAL_INTERVENTION = "REQUIRES_MANUAL_INTERVENTION"
    FAILED = "FAILED"

class JobApplication(Document):
    user_id: Link[UserProfile]
    job_id: Link[JobPosting]
    resume_id: Optional[Link[Resume]] = None
    
    job_title: str = ""
    company: str = ""
    status: ApplicationStatus = ApplicationStatus.QUEUED
    mode: str = "DRY_RUN"  # Options: DRY_RUN, LIVE
    attempt_key: Optional[str] = None
    apply_url: str = ""
    
    submitted_fields: Dict[str, Any] = Field(default_factory=dict)
    ai_answers: List[Dict[str, str]] = Field(default_factory=list)
    screenshots: List[str] = Field(default_factory=list)
    error_log: Optional[str] = None
    
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "job_applications"
        indexes = [IndexModel([("attempt_key", 1)], unique=True,
                              partialFilterExpression={"attempt_key": {"$type": "string"}})]
