"""Run against a local OneJob test instance. Creates a synthetic account and résumé."""

import io
import os
from uuid import uuid4
from docx import Document
from playwright.sync_api import sync_playwright, expect

url = os.environ.get("ONEJOB_TEST_URL", "http://127.0.0.1:3000")
email = f"graduate-{uuid4().hex[:10]}@example.com"
password = "BrowserFixture123!"
with sync_playwright() as browser_api:
    browser = browser_api.chromium.launch(
        executable_path=os.getenv("ONEJOB_TEST_CHROMIUM"), args=["--no-sandbox"]
    )
    page = browser.new_page(viewport={"width": 1280, "height": 860})
    page.set_default_timeout(15000)
    page.goto(url)
    page.get_by_role("button", name="Create an account").click()
    page.get_by_label("Full name").fill("Graduate Test")
    page.get_by_label("Email address").fill(email)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Create account", exact=True).click()
    page.get_by_role("link", name="My resumes", exact=True).click()
    doc = Document()
    doc.add_paragraph("Hyderabad graduate. Projects in Python, SQL and FastAPI.")
    blob = io.BytesIO()
    doc.save(blob)
    page.get_by_label("Upload résumé").set_input_files(
        {
            "name": "Graduate.docx",
            "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "buffer": blob.getvalue(),
        }
    )
    expect(page.get_by_role("link", name="Find jobs for this résumé")).to_be_visible()
    page.get_by_role("link", name="Match jobs", exact=True).click()
    expect(page.get_by_role("link", name="Use latest résumé")).to_be_visible()
    expect(page.get_by_text("Ranked using Graduate.")).to_be_visible()
    page.get_by_label("Target role").fill("Software Engineer")
    page.get_by_label("City or country").fill("Hyderabad")
    page.get_by_role("button", name="Show my matches").click()
    expect(page.get_by_text("Search preferences saved.")).to_be_visible()
    page.get_by_label("Shared résumé skills").select_option("2")
    page.get_by_label("Graduation year").select_option(index=1)
    page.get_by_role("button", name="Clear result filters").click()
    expect(page.get_by_label("Graduation year")).to_have_value("")
    page.get_by_label("Sort openings").select_option("newest")
    page.get_by_label("Posted within").select_option("7")
    page.get_by_role("button", name="Show all dates").click()
    page.get_by_text("Find and compare jobs from LinkedIn or Naukri").click()
    assert "Hyderabad" in page.get_by_role("link",name="LinkedIn").get_attribute("href")
    assert "software-engineer-jobs-in-hyderabad" in page.get_by_role("link",name="Naukri").get_attribute("href")
    page.get_by_label("Job title",exact=True).fill("Graduate Developer")
    page.get_by_label("Job description").fill("2026 graduates. 0–2 years of experience in Python and Docker")

    page.get_by_role("button",name="Compare with my résumé").click()
    expect(page.get_by_text("Skills also found in Graduate · Python")).to_be_visible()
    page.get_by_text("Find and compare jobs from LinkedIn or Naukri").click()
    cards = page.locator(".student-jobs article.job-card")
    expect(cards.first).to_be_visible()
    title = cards.first.locator("h3").inner_text()
    assert "senior" not in title.lower()
    page.get_by_role("button", name="Save " + title, exact=True).first.click()
    expect(
        page.get_by_role("button", name="Unsave " + title, exact=True).first
    ).to_be_visible()
    cards.first.get_by_role("link", name="View opening").click()
    expect(page.get_by_role("heading", name=title, exact=True)).to_be_visible()
    if os.getenv("ONEJOB_TEST_TRACK") == "1":
        # Use only a disposable test DB containing synthetic openings.
        page.get_by_role("button", name="I submitted this application").click()
        expect(
            page.get_by_text("Recorded as applied by you.", exact=False).first
        ).to_be_visible()
        page.get_by_role("link", name="Applications", exact=True).click()
        expect(page.get_by_text("Applied · reported by you")).to_be_visible()
    else:
        expect(page.get_by_text("Sample opening.", exact=False)).to_be_visible()
    if os.getenv("ONEJOB_TEST_TRACK") != "1":
        # Render a synthetic office and check the map query without contacting Google.
        from urllib.parse import parse_qs, urlparse
        def office(route):
            response = route.fetch()
            payload = response.json()
            payload["data"].update(is_demo=False, company="Demo & Co", location="Hyderabad", remote_type="HYBRID")
            route.fulfill(response=response, json=payload)
        page.route("**/api/jobs/" + page.url.split("/")[-1], office)
        page.reload()
        map_link = page.get_by_role("link", name="Open in Google Maps")
        query = parse_qs(urlparse(map_link.get_attribute("href")).query)
        assert query["query"] == ["Demo & Co, Hyderabad"]
    page.get_by_role("link", name="Career assistant", exact=True).click()
    page.get_by_placeholder("Ask your AI career coach anything...").fill(
        "Which companies are hiring for me?"
    )
    page.get_by_placeholder("Ask your AI career coach anything...").press("Enter")
    expect(
        page.locator('a[href^="/jobs/"]').filter(has_text=title).first
    ).to_be_visible()
    page.get_by_role("button", name="Sign out").click()
    page.get_by_label("Email address").fill(email)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.get_by_role("link", name="Find jobs", exact=True).click()
    expect(page.get_by_label("City or country")).to_have_value("Hyderabad")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    # Simulate the queue contract without starting live imports or submitting applications.
    if os.getenv("ONEJOB_TEST_TRACK") != "1":
        page.route("**/api/jobs/discovery/latest", lambda route: route.fulfill(
            json={"data": {"state": "never", "sources": []}}))
        page.route("**/api/jobs/crawl", lambda route: route.fulfill(json={"data": "test-task"}))
        page.route("**/api/jobs/crawl/status/test-task", lambda route: route.fulfill(
            json={"data": "PARTIAL"}))
        page.reload()
        expect(page.get_by_text("awaiting first import", exact=False)).to_be_attached()
        page.get_by_role("button", name="Show my matches").click()
        expect(page.get_by_text("Some sources refreshed.", exact=False)).to_be_visible()
        expect(page.locator(".student-jobs article.job-card").first).to_be_visible()
    browser.close()
    print(
        "Browser journey passed: signup, upload, target, shortlist, bookmark, detail, chat, sign-out, sign-in and mobile layout."
    )
