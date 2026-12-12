"""One eligibility and ranking path for the shortlist and career chat."""

import re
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
    contains,
    enrich,
    indian_location,
    location_terms,
)
from backend.services.job_filters import build_job_filters

ROLE_ALIASES = {
    "software": (
        "software",
        "developer",
        "sde",
        "backend",
        "back end",
        "frontend",
        "full stack",
        "fullstack",
    ),
    "data": ("data", "analytics", "business intelligence", "power bi"),
    "security": ("security", "soc", "cybersecurity"),
    "ai": ("ai", "machine learning", "artificial intelligence", "ml"),
}
EXPERIENCE_OPTIONS = {
    "fresher": (EARLY, INTERN),
    "early": (EARLY, INTERN),
    "intern": (INTERN,),
    "experienced": (EXPERIENCED,),
    "unknown": (UNKNOWN,),
    "any": None,
}


def role_matches(title, requested):
    for role in requested:
        if contains(title, role):
            return True
        # Expand family names only. A specific role such as "data engineer"
        # should not automatically include unrelated roles in the same family.
        terms = re.findall(r"[\w+#.]+", role.lower())
        terms = [
            t
            for t in terms
            if t not in {"junior", "associate", "graduate", "fresher", "entry", "level"}
        ]
        if terms in (["software", "engineer"], ["software", "engineering"]):
            terms = ["software"]
        if terms and all(
            any(contains(title, a) for a in ROLE_ALIASES.get(t, (t,))) for t in terms
        ):
            return True
    return False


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
):
    roles = [role] if role else user.preferred_roles if role is None else []
    places = (
        [location] if location else user.preferred_locations if location is None else []
    )
    band = experience or user.experience_target
    remote = user.include_remote_india if remote_india is None else remote_india
    resume = (
        await Resume.find({"user_id": user.to_ref()}, Resume.is_active == True)
        .sort("-created_at")
        .first_or_none()
    )
    skills = {s.casefold(): s for s in resume.skills} if resume else {}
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
                        {"eligibility_version": {"$ne": 3}},
                    ]
                },
            ]
        }
    # Exclude other candidates’ scores and large fields from the ranking cursor.
    collection = JobPosting.get_motor_collection()
    fields = {"user_matches": 0, "match_result": 0, "tags": 0}
    async for row in collection.find(query, fields):
        job = JobPosting.model_validate(row)
        if job.eligibility_version != 3:
            enrich(job)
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
        local = any(
            any(contains(loc, t) for t in location_terms(place)) for place in places
        )
        if any(place.casefold() == "india" for place in places):
            local = local or indian_location(loc)
        remote_ok = job.remote_type == "REMOTE" and (
            indian_location(loc) or contains(loc, "worldwide")
        )
        if re.search(r"(?:except|excluding|outside)\s+(?:of\s+)?india", loc, re.I):
            remote_ok = False
            if any(p.casefold() == "india" for p in places):
                local = False
        if places and not (local or (remote and remote_ok)):
            continue
        if roles and not role_matches(job.title, roles):
            continue
        shared = sorted({skills[k.casefold()] for k in job.skills_required if k.casefold() in skills})
        if skills_only and not shared:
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
        item = {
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
            "other_skills": sorted({k for k in job.skills_required if k.casefold() not in skills})[:8] if resume else [],
            "limited_detail": not job.description.strip() or job.description.startswith("View full description on LinkedIn"),
        }
        total += 1
        # Rechecking an old listing never advances its publication date.
        timestamp = posted.timestamp() if posted else 0
        freshness = sum(posted >= cutoff for cutoff in cutoffs) if posted else 0
        fit = (bool(shared), len(shared), int(local))
        rank = ((timestamp, *fit) if order == "newest" else (freshness, *fit, timestamp))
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
