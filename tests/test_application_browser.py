"""Run explicitly with Chromium installed. Every request is served by this fixture."""

import os
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from playwright.async_api import BrowserContext, BrowserType
from backend.automation.engine import PlaywrightAutomationEngine
from backend.core.config import settings

FORM = """<form onsubmit="event.preventDefault(); document.querySelector('output').innerText=window.receipt">
<label>Email<input aria-label="Email" type=email required></label>
<label>Résumé<input aria-label="Résumé" type=file required></label>
<button>Submit application</button></form><output></output>"""


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "mode,receipt,expected",
    [
        ("DRY_RUN", "Application received", "DRY_RUN_COMPLETE"),
        ("LIVE", "Application received", "SUBMITTED"),
        ("LIVE", "Processing", "REQUIRES_MANUAL_INTERVENTION"),
    ],
)
async def test_form(monkeypatch, tmp_path, mode, receipt, expected):
    original_launch = BrowserType.launch
    original_page = BrowserContext.new_page

    async def launch(browser, **kwargs):
        return await original_launch(
            browser, executable_path=os.getenv("ONEJOB_TEST_CHROMIUM"), headless=True
        )

    async def page(context):
        tab = await original_page(context)

        async def serve(route):
            if route.request.url == "https://fixture.example/apply":
                await route.fulfill(
                    content_type="text/html; charset=utf-8",
                    body=FORM + "<script>window.receipt='" + receipt + "'</script>",
                )
            else:
                await route.abort()

        await tab.route("**/*", serve)
        return tab

    monkeypatch.setattr(BrowserType, "launch", launch)
    monkeypatch.setattr(BrowserContext, "new_page", page)
    monkeypatch.setattr(settings, "STORAGE_SCREENSHOTS", str(tmp_path))
    resume = tmp_path / "example.pdf"
    resume.write_bytes(b"Synthetic file upload")
    record = SimpleNamespace(
        id="test", mode=mode, save=AsyncMock(), attempt_key="test", error_log=None
    )
    job = SimpleNamespace(apply_url="https://fixture.example/apply", url="")
    user = SimpleNamespace(name="Student", email="student@example.com")
    result = await PlaywrightAutomationEngine(timeout_ms=1500).execute_application(
        record, job, user, SimpleNamespace(file_path=str(resume))
    )
    assert result.status.value == expected
    assert result.submitted_fields["Email"] == user.email
    assert result.screenshots
