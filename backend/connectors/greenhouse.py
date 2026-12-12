"""Read public employer job boards. No candidate data is sent to the board."""

from html import unescape
import re
import httpx
from bs4 import BeautifulSoup
from backend.connectors.base import BaseJobConnector
from backend.services.eligibility import indian_location, contains
from backend.models.job import JobPosting, RemoteType


class GreenhouseConnector(BaseJobConnector):
    complete_board = True

    def __init__(self, board, company):
        self.board = board
        self.company = company

    @property
    def source_name(self):
        return f"Greenhouse · {self.company}"

    async def fetch_jobs(
        self, keywords=None, location=None, remote_only=False, limit=None
    ):
        async with httpx.AsyncClient(timeout=25, follow_redirects=True) as client:
            result = await client.get(
                f"https://boards-api.greenhouse.io/v1/boards/{self.board}/jobs",
                params={"content": "true"},
            )
            result.raise_for_status()
            for row in result.json()["jobs"]:
                place = (row.get("location") or {}).get("name", "")
                if indian_location(place) or contains(place, "worldwide"):
                    yield row

    def normalize_job(self, raw_job):
        location = (raw_job.get("location") or {}).get("name", "")
        description = BeautifulSoup(
            unescape(raw_job.get("content") or ""), "html.parser"
        ).get_text(" ", strip=True)
        remote = RemoteType.UNKNOWN
        if re.search(r"\bhybrid\b", location, re.I):
            remote = RemoteType.HYBRID
        elif re.search(r"\bremote\b|home.based|worldwide", location, re.I):
            remote = RemoteType.REMOTE
        return JobPosting(
            source_name=self.source_name,
            source_job_id=str(raw_job["id"]),
            company=self.company,
            title=raw_job["title"],
            description=description,
            location=location,
            remote_type=remote,
            url=raw_job["absolute_url"],
            apply_url=raw_job["absolute_url"],
            posted_at=raw_job.get("first_published"),
        )
