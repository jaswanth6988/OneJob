import io
from unittest.mock import AsyncMock
import pytest
from docx import Document
from backend.tests.test_api import client, account
from backend.connectors.greenhouse import GreenhouseConnector
from backend.models.job import JobPosting
from backend.services.eligibility import (
    experience_band,
    EARLY,
    EXPERIENCED,
    INTERN,
    UNKNOWN,
)
from backend.services.job_manager import job_manager
from backend.core.config import settings


@pytest.mark.parametrize(
    "title,description,expected",
    [
        ("Associate Software Engineer", "Minimum 5 years of experience", EXPERIENCED),
        ("Graduate Engineer Trainee", "Python development", EARLY),
        ("Software Engineer", "Requires 0–2 years of experience", EARLY),
        ("Document Intelligence Analyst II", "2 years of experience", EXPERIENCED),
        ("Supervisor - Managed Services", "Minimum 2 years of experience", EXPERIENCED),
        ("Software Engineer II", "Python and SQL", EXPERIENCED),
        ("Data Science Intern", "Our company is 20 years old", INTERN),
        ("Engineer", "Join a company founded 10 years ago", UNKNOWN),
    ],
)
def test_eligibility(title, description, expected):
    assert experience_band(title, description) == expected


@pytest.mark.asyncio
async def test_upload_to_recommendations_chat_and_tracker(
    client, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "STORAGE_RESUMES", str(tmp_path))
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    h = await account(client)
    other = await account(client, "second@example.com")
    board = GreenhouseConnector("test", "Example employer")
    rows = [
        ("Junior Software Engineer", "Hyderabad", "2026 graduates. Python and SQL."),
        (
            "Associate Software Engineer",
            "Hyderabad",
            "Minimum 4 years of experience. Python.",
        ),
        ("Graduate Developer", "Remote, India", "Java"),
        ("Graduate Developer", "Remote, USA", "Python and SQL"),
        ("Graduate Developer", "Bengaluru", "Python"),
    ]

    async def fetch(**kwargs):
        for i, (title, city, content) in enumerate(rows):
            yield {
                "id": i,
                "title": title,
                "content": content,
                "location": {"name": city},
                "absolute_url": f"https://example.org/jobs/{i}",
            }

    monkeypatch.setattr(board, "fetch_jobs", fetch)
    counts = await job_manager.save_jobs_from_connector(board)
    assert counts["added"] == 5
    assert (await job_manager.save_jobs_from_connector(board))["updated"] == 5
    assert await JobPosting.count() == 5
    listing = {"title": "Associate Developer", "description": "Minimum 5 years of experience with Python and ReactJS"}
    assert (await client.post("/api/jobs/compare",json=listing)).status_code == 401
    doc = Document()
    doc.add_paragraph("Graduate student in Hyderabad. Projects in Python and SQL.")
    blob = io.BytesIO()
    doc.save(blob)
    response = await client.post(
        "/api/resumes/upload",
        headers=h,
        data={"title": "Graduate", "version_name": "1"},
        files={"file": ("graduate.docx", blob.getvalue())},
    )
    assert response.status_code == 200
    assert {"Python", "SQL"} <= set(response.json()["data"]["skills"])
    comparison = await client.post("/api/jobs/compare", headers=h, json=listing)
    assert comparison.headers["cache-control"] == "private, no-store"
    assert comparison.json()["data"]["level"] == EXPERIENCED
    assert comparison.json()["data"]["shared"] == ["Python"]
    assert comparison.json()["data"]["other"] == ["React"]
    assert (await client.post("/api/jobs/compare",headers=other,json=listing)).status_code == 422
    assert await JobPosting.count() == 5
    await client.put(
        "/api/preferences",
        headers=h,
        json={
            "preferred_roles": ["Software Engineer"],
            "preferred_locations": ["Hyderabad"],
            "include_remote_india": True,
        },
    )
    matches = (await client.get("/api/jobs/shortlist", headers=h)).json()["data"][
        "items"
    ]
    assert [j["title"] for j in matches] == [
        "Junior Software Engineer",
        "Graduate Developer",
    ]
    assert "Python" in matches[0]["reason"]
    matched = await client.get("/api/jobs/shortlist?skills_only=true", headers=h)
    assert [row["title"] for row in matched.json()["data"]["items"]] == ["Junior Software Engineer"]
    resume_id = response.json()["data"].get("_id") or response.json()["data"]["id"]
    selected = f"/api/jobs/shortlist?resume_id={resume_id}"
    assert (await client.get(selected, headers=h)).json()["data"]["items"] == matches
    assert (await client.get(selected, headers=other)).status_code == 404
    private = dict(listing, resume_id=resume_id)
    assert (await client.post("/api/jobs/compare", headers=other, json=private)).status_code == 404
    strict = await client.get("/api/jobs/shortlist?batch=2026&min_skills=2", headers=h)
    assert [j["title"] for j in strict.json()["data"]["items"]] == ["Junior Software Engineer"]
    assert strict.json()["data"]["items"][0]["skill_count"] == 2
    for query in ["batch=2027", "min_skills=3"]:
        result = await client.get("/api/jobs/shortlist?" + query, headers=h)
        assert result.json()["data"]["total"] == 0
    assert (await client.get("/api/jobs/shortlist?min_skills=-1", headers=h)).status_code == 422
    reply = (
        await client.post(
            "/api/chat",
            headers=h,
            json={"message": "Which companies are hiring for me?"},
        )
    ).json()["data"]
    assert reply["openings"] == matches
    job_id = matches[0]["id"]
    await client.put(f"/api/jobs/{job_id}/save", headers=h)
    assert (await client.get("/api/jobs?saved=true", headers=h)).json()["data"][
        "total"
    ] == 1
    for _ in range(2):
        assert (
            await client.put("/api/applications/manual/" + job_id, headers=h)
        ).status_code == 200
    tracked = (await client.get("/api/applications", headers=h)).json()["data"]
    assert len(tracked) == 1 and tracked[0]["status"] == "SELF_REPORTED"
    assert (await client.get("/api/applications", headers=other)).json()["data"] == []
    assert (await client.get("/api/jobs/facets", headers=h)).json()["data"]["seniority"]
    stats = (await client.get("/api/applications/stats", headers=h)).json()["data"]
    assert stats["total"] == stats["submitted"] == 1
    rows.clear()
    await job_manager.save_jobs_from_connector(board)
    assert (await client.get("/api/jobs/shortlist", headers=h)).json()["data"][
        "total"
    ] == 0


@pytest.mark.asyncio
async def test_unreadable_resume_and_provider_failure(client, monkeypatch, tmp_path):
    from backend.models.user import UserProfile
    from backend.models.resume import Resume

    h = await account(client)
    monkeypatch.setattr(settings, "STORAGE_RESUMES", str(tmp_path))
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    response = await client.post(
        "/api/resumes/upload",
        headers=h,
        data={"title": "empty", "version_name": "1"},
        files={"file": ("empty.pdf", b"not a PDF")},
    )
    assert response.status_code == 422 and not list(tmp_path.iterdir())
    user = await UserProfile.find_one({"email": "one@example.com"})
    await Resume(
        user_id=user,
        title="graduate",
        version_name="1",
        file_path="sample",
        file_type="pdf",
        original_filename="cv.pdf",
    ).insert()
    job = JobPosting(
        source_name="source",
        source_job_id="1",
        title="Graduate",
        company="ACME",
        description="Python",
        url="https://example.org",
    )
    await job.insert()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test")
    monkeypatch.setattr(
        "backend.services.ai_matcher.generate_content", AsyncMock(return_value={})
    )
    response = await client.post(f"/api/jobs/{job.id}/score", headers=h)
    assert response.status_code == 503
    assert not (await JobPosting.get(job.id)).user_matches


@pytest.mark.asyncio
async def test_zero_experience_has_its_own_target(client):
    h = await account(client)
    for i, (title, description) in enumerate(
        [
            ("Graduate Software Engineer", "Freshers welcome"),
            ("Associate Software Engineer", "Required: 2 years of experience"),
            ("Associate Software Engineer", "Minimum 5 years of experience"),
            ("Software Engineer", "Work on our platform"),
        ]
    ):
        await JobPosting(
            title=title,
            description=description,
            company="Test",
            location="Hyderabad",
            url="https://example.org",
            source_job_id=str(i),
            source_name="Test",
        ).insert()
    early = (
        await client.get("/api/jobs/shortlist?experience=early", headers=h)
    ).json()["data"]
    fresher = (
        await client.get("/api/jobs/shortlist?experience=fresher", headers=h)
    ).json()["data"]
    unspecified = (
        await client.get("/api/jobs/shortlist?experience=unknown", headers=h)
    ).json()["data"]
    assert early["total"] == 2
    assert (
        fresher["total"] == 1
        and fresher["items"][0]["title"] == "Graduate Software Engineer"
    )
    assert (
        unspecified["total"] == 1
        and unspecified["items"][0]["title"] == "Software Engineer"
    )


@pytest.mark.asyncio
async def test_no_key_tailoring_returns_observed_skills(monkeypatch):
    from types import SimpleNamespace
    from backend.services.resume_tailor import resume_tailor

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    resume = SimpleNamespace(
        title="Graduate", skills=["Python"], parsed_text="Python projects"
    )
    opening = SimpleNamespace(
        id=None,
        title="Junior engineer",
        company="Example",
        skills_required=["Python", "SQL"],
        description="Python and SQL",
    )
    analysis = await resume_tailor.tailor(resume, opening)
    assert analysis["method"] == "skills"
    assert analysis["skills_to_highlight"] == ["Python"]
    assert analysis["keyword_gaps"] == ["SQL"]
    assert "tailored_ats_score" not in analysis


@pytest.mark.asyncio
async def test_publication_window_and_private_application_history(client, monkeypatch):
    from datetime import datetime, timedelta, timezone

    user = await account(client)
    other = await account(client, "second@example.com")
    board = GreenhouseConnector("test", "Campus Labs")
    now = datetime.now(timezone.utc)

    async def fetch(**kwargs):
        for i, hours in enumerate([None, 500, 25, 2, -24]):
            yield {
                "id": i,
                "title": f"Graduate Developer {chr(65+i)}",
                "content": "Python",
                "location": {"name": "Hyderabad, India"},
                "absolute_url": f"https://example.org/jobs/{i}",
                "first_published": now - timedelta(hours=hours) if hours else None,
            }

    monkeypatch.setattr(board, "fetch_jobs", fetch)
    for _ in range(2):
        await job_manager.save_jobs_from_connector(board)

    async def results(headers, days):
        response = await client.get(
            f"/api/jobs/shortlist?order=newest&posted_days={days}", headers=headers
        )
        assert response.status_code == 200
        return [j for j in response.json()["data"]["items"] if j["company"] == board.company]

    week = await results(user, 7)
    assert [j["apply_url"] for j in week] == [
        "https://example.org/jobs/3", "https://example.org/jobs/2"
    ]
    assert await results(user, 1) == week[:1]
    assert (await client.put("/api/applications/manual/" + week[0]["id"], headers=user)).status_code == 200
    assert await results(user, 7) == week[1:]
    assert await results(other, 7) == week
    assert (await client.get("/api/jobs/shortlist?posted_days=0", headers=user)).status_code == 422


def test_discovery_extension_is_opt_in(monkeypatch):
    from backend.services import discovery

    target = discovery.SearchTarget(("Developer",), "Hyderabad")
    assert list(discovery.extra_sources(target)) == []

    class Provider:
        def connectors(self, request):
            assert request == target
            return [GreenhouseConnector("sample", "Sample")]

    monkeypatch.setattr(discovery, "PROVIDERS", (Provider(),))
    assert next(discovery.extra_sources(target)).company == "Sample"
