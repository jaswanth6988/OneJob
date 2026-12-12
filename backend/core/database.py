import logging
from datetime import timedelta
from typing import Any
import motor.motor_asyncio
from beanie import init_beanie
from backend.core.config import settings

# Import all models to register with Beanie
from backend.models.user import UserProfile
from backend.models.resume import Resume
from backend.models.job import JobPosting
from backend.models.application import JobApplication
from backend.models.manual_review import ManualReviewItem
from backend.models.ai_event import AIEventLog

logger = logging.getLogger(__name__)

# Global db client
class Database:
    client: Any = None

db = Database()

async def init_db() -> None:
    """Initialize persistent storage, or an explicitly selected disposable demo."""
    if db.client is not None:
        return
    models = [
        UserProfile,
        Resume,
        JobPosting,
        JobApplication,
        ManualReviewItem,
        AIEventLog,
    ]
    if settings.DEMO_MODE:
        if settings.APP_ENV.lower() == "production":
            raise RuntimeError("Demo mode requires a development environment")
        from mongomock_motor import AsyncMongoMockClient
        client = AsyncMongoMockClient()
    else:
        client = motor.motor_asyncio.AsyncIOMotorClient(settings.MONGO_URL, serverSelectionTimeoutMS=3000)
    try:
        if not settings.DEMO_MODE:
            await client.admin.command("ping")
        await init_beanie(database=client[settings.MONGO_DB], document_models=models)
        db.client = client
        if settings.DEMO_MODE:
            await _seed_demo()
        else:
            await _upgrade_existing_jobs()
    except Exception:
        client.close()
        db.client = None
        raise


async def _upgrade_existing_jobs():
    from backend.services.eligibility import enrich
    collection = JobPosting.get_motor_collection()
    async for job in JobPosting.find({"eligibility_version": {"$ne": 2}}):
        enrich(job)
        # Old rows have no source-check timestamp. Age them out until refreshed.
        expiry = job.expires_at or job.updated_at + timedelta(days=7)
        await collection.update_one({"_id": job.id, "updated_at": job.updated_at}, {"$set": {
            "expires_at": expiry,
            "seniority_level": job.seniority_level, "skills_required": job.skills_required,
            "normalized_fields": job.normalized_fields, "eligibility_version": 2}})


async def _seed_demo():
    from backend.services.eligibility import enrich
    examples = [
        ("Graduate Software Engineer", "Hyderabad", "HYBRID", "Python and SQL. Freshers welcome."),
        ("Junior Data Analyst", "Remote, India", "REMOTE", "SQL and Excel. 0–2 years of experience."),
        ("Software Engineering Intern", "Bengaluru", "ONSITE", "Python internship for current students."),
        ("Senior Backend Engineer", "Hyderabad", "HYBRID", "Python. Minimum 5 years of experience."),
    ]
    for i, (title, city, mode, detail) in enumerate(examples):
        await enrich(JobPosting(source_name="Demo catalogue", source_job_id=str(i), title=title,
                    company="Example employer", location=city, remote_type=mode, description=detail,
                    url="", is_demo=True, duplicate_key=f"demo:{i}")).insert()


async def close_db():
    if db.client is not None:
        db.client.close()
        db.client = None


def get_database():
    return db.client[settings.MONGO_DB]
