"""One eligibility and ranking path for the shortlist and career chat."""

import heapq
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from backend.models.application import JobApplication
from backend.models.job import JobPosting
from backend.models.resume import Resume
from backend.services.eligibility import (
    EARLY,
    EXPERIENCED,
    INTERN,
    UNKNOWN,
    VERSION,
    profile_skills,
    enrich,
)
from backend.services.job_filters import build_job_filters

from backend.services.matching import location_fit, role_matches, skill_fit

EXPERIENCE_OPTIONS = {
    "fresher": (EARLY, INTERN),
    "early": (EARLY, INTERN),
    "intern": (INTERN,),
    "experienced": (EXPERIENCED,),
    "unknown": (UNKNOWN,),
    "any": None,
}


async def matching_resume(user, resume_id=None):
    from fastapi import HTTPException

    query = {"user_id": user.to_ref(), "is_active": True}
    if resume_id is not None:
        query["_id"] = resume_id
    resume = await Resume.find(query).sort("-created_at").first_or_none()
    if resume_id is not None and not resume:
        raise HTTPException(404, "Résumé unavailable. Select another résumé or use the latest one.")
    return resume


async def shortlist(
    user,
    role=None,
    location=None,
    experience=None,
    remote_india=None,
    page=1,
    page_size=12,
    posted_days=None,
    order="recommended",
    skills_only=False,
    min_skills=0,
    batch=None,
    resume_id=None,
):
    def split(value, defaults):
        return defaults if value is None else [x.strip() for x in value.split(",") if x.strip()]

    roles = split(role, user.preferred_roles)
    places = split(location, user.preferred_locations)
    band = experience or user.experience_target
    remote = user.include_remote_india if remote_india is None else remote_india
    resume = await matching_resume(user, resume_id)
    skills = profile_skills(resume)
    total = 0
    best = []
    capacity = page * page_size
    query = build_job_filters()
    inventory = await JobPosting.find(query).count()
    now = datetime.now(timezone.utc)
    cutoffs = [now - timedelta(days=d) for d in (1, 7, 30)]
    if posted_days:
        query = {"$and": [query, {"posted_at": {"$gte": now - timedelta(days=posted_days), "$lte": now}}]}
    attempts = JobApplication.get_motor_collection().find(
        {"user_id": user.to_ref(), "mode": {"$ne": "DRY_RUN"},
         "status": {"$in": ["SELF_REPORTED", "SUBMITTED", "APPLYING", "QUEUED", "REQUIRES_MANUAL_INTERVENTION"]}},
        {"job_id": 1, "apply_url": 1})
    applied_ids, applied_urls = set(), set()
    async for attempt in attempts:
        applied_ids.add(attempt["job_id"].id)
        if attempt.get("apply_url"):
            applied_urls.add(attempt["apply_url"])
    bands = EXPERIENCE_OPTIONS[band]
    if bands:
        query = {
            "$and": [
                query,
                {
                    "$or": [
                        {"seniority_level": {"$in": list(bands)}},
                        {"eligibility_version": {"$ne": VERSION}},
                    ]
                },
            ]
        }
    if batch:
        query = {"$and": [query, {"$or": [
            {"normalized_fields.batches": batch},
            {"eligibility_version": {"$ne": VERSION}},
        ]}]}
    # Exclude other candidates’ scores and large fields from the ranking cursor.
    collection = JobPosting.get_motor_collection()
    fields = {"user_matches": 0, "match_result": 0, "tags": 0}
    async for row in collection.find(query, fields):
        job = JobPosting.model_validate(row)
        if job.eligibility_version != VERSION:
            enrich(job)
        batches = job.normalized_fields.get("batches", [])
        if batch and batch not in batches:
            continue
        url = job.apply_url or job.url
        if job.id in applied_ids or url in applied_urls:
            continue
        if not job.is_demo:
            try:
                route = urlsplit(url)
                if route.scheme not in ("http", "https") or not route.hostname:
                    continue
            except ValueError:
                continue
        posted = job.posted_at
        if posted and posted.tzinfo is None:
            posted = posted.replace(tzinfo=timezone.utc)
        if posted and posted > now:
            continue
        loc = job.location or ""
        if bands and job.seniority_level not in bands:
            continue
        eligible, local = location_fit(loc, places, job.remote_type == "REMOTE", remote)
        if not eligible:
            continue
        if roles and not role_matches(job.title, roles):
            continue
        mentions = {k.strip().casefold(): k.strip() for k in job.skills_required if k.strip()}
        shared = sorted(skills[key] for key in mentions.keys() & skills.keys())
        if len(shared) < max(min_skills, int(skills_only)):
            continue
        minimum = job.normalized_fields.get("minimum_years")
        if band == "fresher" and ((minimum or 0) > 0 or
                (minimum is None and not job.normalized_fields.get("freshers"))):
            continue
        reasons = [job.seniority_level]
        if minimum is not None:
            reasons.append(
                f"Experience requirement starts at {minimum} year{'s' if minimum != 1 else ''}"
            )
        if loc:
            reasons.append(loc)
        if shared:
            reasons.append("Résumé skills: " + ", ".join(shared[:5]))
        mentioned = len(mentions)
        item = {
            "batches": batches,
            "skill_count": mentioned,
            "minimum_years": minimum,
            "id": str(job.id),
            "title": job.title,
            "company": job.company,
            "location": loc,
            "experience": job.seniority_level,
            "source": job.source_name,
            "reason": " · ".join(reasons),
            "demo": job.is_demo,
            "checked_at": job.last_seen_at,
            "posted_at": posted,
            "apply_url": None if job.is_demo else url,
            "shared_skills": shared,
            "other_skills": sorted(mentions[key] for key in mentions.keys() - skills.keys())[:8] if resume else [],
            "limited_detail": not job.description.strip() or job.description.startswith("View full description on LinkedIn"),
        }
        total += 1
        # Rechecking an old listing never advances its publication date.
        timestamp = posted.timestamp() if posted else 0
        freshness = sum(posted >= cutoff for cutoff in cutoffs) if posted else 0
        fit = (skill_fit(len(shared), mentioned), len(shared), int(local))
        rank = ((timestamp, *fit) if order == "newest" else (*fit, freshness, timestamp))
        rank += (job.discovered_at.timestamp(), str(job.id))
        if len(best) < capacity:
            heapq.heappush(best, (rank, item))
        elif rank > best[0][0]:
            heapq.heapreplace(best, (rank, item))
    items = [item for _, item in sorted(best, reverse=True)][(page - 1) * page_size :]
    return {
        "items": items,
        "total": total,
        "inventory": inventory,
        "page": page,
        "page_size": page_size,
        "roles": roles,
        "locations": places,
        "experience": band,
        "remote_india": remote,
        "resume": resume.title if resume else None,
    }
