from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from backend.models.job import JobPosting
from backend.services.eligibility import enrich


def posting_date(raw):
    for key in (
        "date",
        "publication_date",
        "pubDate",
        "pub_date",
        "created",
        "pub_date_zoned",
    ):
        value = raw.get(key)
        if not isinstance(value, str):
            continue
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            try:
                return parsedate_to_datetime(value)
            except (ValueError, TypeError):
                continue
    return None


class JobManagerService:
    async def save_jobs_from_connector(self, connector, keywords=None, location=None):
        counts = {
            "source": connector.source_name,
            "fetched": 0,
            "added": 0,
            "updated": 0,
            "invalid": 0,
        }
        collection = JobPosting.get_motor_collection()
        now = datetime.now(timezone.utc)
        async for raw in connector.fetch_jobs(keywords=keywords, location=location):
            counts["fetched"] += 1
            try:
                job = enrich(connector.normalize_job(raw))
                if not job.title.strip() or not job.url.startswith(
                    ("https://", "http://")
                ):
                    raise ValueError("Missing title or source link")
            except (KeyError, TypeError, ValueError):
                counts["invalid"] += 1
                continue
            key = f"{job.source_name}:{job.source_job_id or job.url}"
            job.duplicate_key = key
            job.posted_at = job.posted_at or posting_date(raw)
            job.updated_at = job.last_seen_at = now
            job.expires_at = job.expires_at or now + timedelta(days=7)
            fields = job.model_dump(
                exclude={
                    "id",
                    "score",
                    "status",
                    "match_result",
                    "user_matches",
                    "created_at",
                    "discovered_at",
                }
            )
            fields["eligibility_version"] = 2
            # Preserve bookmarks and historical records when refreshing pre-upgrade rows.
            existing = await collection.find_one({"duplicate_key": key}, {"_id": 1})
            from bson import ObjectId

            identity = (
                existing["_id"]
                if existing
                else ObjectId(sha256(key.encode()).digest()[:12])
            )
            result = await collection.update_one(
                {"_id": identity},
                {
                    "$set": fields,
                    "$setOnInsert": {"created_at": now, "discovered_at": now},
                },
                upsert=True,
            )
            counts["added" if result.upserted_id else "updated"] += 1
        if getattr(connector, "complete_board", False) and counts["invalid"] == 0:
            # This source returns a complete snapshot. Expire openings absent from it.
            await collection.update_many(
                {"source_name": connector.source_name, "last_seen_at": {"$lt": now}},
                {"$set": {"expires_at": now}},
            )
        counts["state"] = (
            "failed"
            if counts["invalid"] and counts["invalid"] == counts["fetched"]
            else "ok"
        )
        return counts


job_manager = JobManagerService()
