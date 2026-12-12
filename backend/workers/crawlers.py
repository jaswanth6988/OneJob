import asyncio
import logging
from backend.core.celery_app import celery_app, run_async
from backend.core.database import init_db, close_db
from backend.connectors.remoteok import RemoteOKConnector
from backend.connectors.linkedin import LinkedInConnector
from backend.connectors.adzuna import AdzunaConnector
from backend.connectors.remotive import RemotiveConnector
from backend.connectors.jobicy import JobicyConnector
from backend.connectors.arbeitnow import ArbeitnowConnector
from backend.connectors.rss import RssConnector
from backend.models.job import RemoteType
from backend.connectors.greenhouse import GreenhouseConnector
from backend.core.config import settings
from backend.core.database import get_database
from datetime import datetime, timezone
from backend.services.job_manager import job_manager

logger = logging.getLogger(__name__)


async def _async_crawl_all_sources(search_query: str = None, user_id: str = None, close_db_on_finish: bool = True, location: str = None):
    await init_db()

    total_new_jobs = 0
    connectors = [
        LinkedInConnector(),
        RssConnector("FoundIt Freshers India", "https://www.foundit.in/rss/fresher-jobs.xml", RemoteType.UNKNOWN),
        RssConnector("FoundIt IT India", "https://www.foundit.in/rss/it-software-software-services-jobs.xml", RemoteType.UNKNOWN),
        RemoteOKConnector(),
        RemotiveConnector(),
        AdzunaConnector(),
        JobicyConnector(),
        ArbeitnowConnector(),
        RssConnector("WeWorkRemotely", "https://weworkremotely.com/categories/remote-programming-jobs.rss"),
        RssConnector("Python.org", "https://www.python.org/jobs/feed/rss/", RemoteType.UNKNOWN),
        RssConnector("DevITjobs", "https://devitjobs.com/rss", RemoteType.UNKNOWN),
    ]

    for slug, company in settings.GREENHOUSE_BOARDS.items():
        connectors.append(GreenhouseConnector(slug, company))
    from backend.models.user import UserProfile
    user = await UserProfile.get(user_id) if user_id else None
    keywords = [search_query] if search_query else (user.preferred_roles if user else []) or ["software engineer"]
    city = location or (user.preferred_locations[0] if user and user.preferred_locations else None)
    from backend.services.discovery import SearchTarget, extra_sources
    connectors.extend(extra_sources(SearchTarget(tuple(keywords), city)))

    board_slots = asyncio.Semaphore(6)

    async def fetch(connector):
        if isinstance(connector, AdzunaConnector) and not (connector.app_id and connector.app_key):
            return {"source": connector.source_name, "state": "unconfigured"}
        try:
            if isinstance(connector, GreenhouseConnector):
                async with board_slots:
                    return await job_manager.save_jobs_from_connector(connector, keywords, city)
            return await job_manager.save_jobs_from_connector(connector, keywords, city)
        except Exception as exc:
            logger.warning("Discovery failed for %s (%s)", connector.source_name, type(exc).__name__)
            return {"source": connector.source_name, "state": "failed"}
    try:
        reports = await asyncio.gather(*(fetch(connector) for connector in connectors))
        report = {"sources": reports, "completed_at": datetime.now(timezone.utc).isoformat()}
        success = sum(row["state"] == "ok" for row in reports)
        report["state"] = "failed" if not success else "partial" if any(row["state"] == "failed" for row in reports) else "ok"
        await get_database().discovery.update_one({"_id": "latest"}, {"$set": report}, upsert=True)
        if not success:
            raise RuntimeError("No job source could be refreshed")
        return report
    finally:
        if close_db_on_finish:
            await close_db()


@celery_app.task(name="backend.workers.crawlers.crawl_all_sources")
def crawl_all_sources(search_query=None, user_id=None, location=None):
    return run_async(_async_crawl_all_sources(search_query, user_id, location=location))
