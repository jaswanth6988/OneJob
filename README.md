# OneJob

OneJob helps a candidate turn a résumé and a search target into a shortlist of openings. The main search, bookmarks, employer links, and manual application tracker work without an AI provider.

## Run with persistent storage

Install Docker with Compose. From the project root, create the local configuration and generate two independent secrets.

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32)); print(secrets.token_hex(32))"
```

Put the first value in `MONGO_PASSWORD` and the second in `JWT_SECRET_KEY` in `.env`. If upgrading an existing installation, keep its MongoDB credentials, signing key, database name, Compose project name and volumes. Back up its database and copy existing résumé and screenshot files into the shared documents volume before switching the application over.

```bash
docker compose up --build -d
docker compose ps
```

Open [OneJob](http://localhost:3000). The web server proxies API requests to FastAPI. Compose starts MongoDB, Redis, the API, the web server, a Celery worker, and an hourly scheduler. A one-time service queues the initial import. Open **Find jobs → Source status** to see whether it completed and which sources contributed. An empty catalogue during the first import is expected.

## The candidate journey

1. Create an account and open **My resumes**. Upload a text-based PDF or DOCX up to 10 MB. Review the extracted text and skills. Scanned files without readable text need a text export.
2. Choose **Find jobs for this résumé**. Enter your target roles and locations, choose an experience level, then select **Show my matches**. New accounts start with India and fresher / 0–2 years. Multiple roles or cities can be separated by commas. By default the latest active résumé supplies the ranking skills. To choose a version, open **My resumes → Match jobs** on its card. That selection applies to this shortlist and its external listing comparison. Career chat still uses the latest active résumé.
3. Review the company, opening, source and reasons. India-eligible remote jobs can be included explicitly alongside a city. Roles with insufficient experience evidence are available under **Experience unspecified**. **Browse all openings** exposes advanced filters and saved searches.
4. Use the bookmark to shortlist an opening. Career chat can retrieve the same openings for your saved target. A question can also name a supported role or a city.
5. Open an employer application and complete it on the destination site. When finished, use **I submitted this application** to record your own confirmation. The tracker labels self-reports, previews, confirmed automated submissions and uncertain attempts separately.

## Finding recent openings

In persistent mode, **Show my matches** saves the target, loads the current shortlist and requests a background import. The results refresh when the worker finishes. Check **Source status** for partial failures. Demo mode uses sample listings only.

**Posted within** uses the source publication date. A reimport cannot make an old listing new. Undated listings appear only with **Any time**. **Recent, then skill fit** groups postings by the last day, week, month and remaining listings, then prioritizes shared skills and location within each group. **Newest first** sorts by publication time. The optional résumé filter requires one shared skill. Skill mentions are evidence for review, not proof of qualification. Reported, pending and submitted applications stay out of that user's shortlist. Opening an external link does not mark it as applied.

For a future read-only agent or MCP integration, implement `DiscoveryProvider.connectors(SearchTarget)` in `backend/services/discovery.py` and register a trusted provider in `PROVIDERS`. Return adapter instances immediately and perform network I/O in their `fetch_jobs` methods. Each adapter normalizes results to `JobPosting` with a stable source ID, original URL and publication date when known. The worker passes roles and one location to the provider. The registry ships empty. No MCP server, account access or automatic submission is enabled by this hook.

## Job sources and optional AI

The importer reads public employer Greenhouse boards and several public feeds. Configure `GREENHOUSE_BOARDS` as a JSON object mapping board tokens to employer names. Employer-board imports keep India and worldwide locations. Openings removed from a successfully fetched board expire, and other listings age out after seven days without being seen. Source reports distinguish unavailable sources, missing credentials, and successful refreshes. Job availability can change between refreshes.

Set `GEMINI_API_KEY` and a model available to that account in `GEMINI_MODEL` to enable generated coaching, writing suggestions and optional detailed scoring. These features send relevant résumé or job text to the provider. Without a key, skill extraction, evidence-based shortlisting, skill comparisons and template interview questions remain available. Detailed AI scores are estimates. No measured prep-time or hiring-outcome claim is made.

## Disposable local demo

Requires Python 3.11+ and Node 22+. The demo stores accounts and four labeled example openings in memory. Use sample résumés for this mode. Applications to demo employers are disabled. Run both commands below from the repository root in separate terminals after activating a Python virtual environment.

```bash
pip install -r backend/requirements-dev.txt
DEMO_MODE=true python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

```bash
cd frontend
npm ci
npm run dev -- --hostname 127.0.0.1
```

On PowerShell set `$env:DEMO_MODE = "true"` before running Uvicorn. Open [the local app](http://localhost:3000). In persistent mode a database failure stops startup. It never switches the application into demo mode automatically.

## Verify

```bash
python -m pytest -q
npm --prefix frontend ci
npm --prefix frontend run build
```

With the disposable demo running, exercise sign-up, upload, search preferences, shortlist, bookmarks, job detail, career chat, sign-out, sign-in and mobile layout in Chromium.

```bash
python -m playwright install chromium
python tests/student_browser.py
python -m pytest -q tests/test_application_browser.py
```

`ONEJOB_TEST_URL` selects a different local test server. `ONEJOB_TEST_CHROMIUM` selects an installed Chromium executable. CI runs the API tests, production build and demo browser journey on pull requests. The interactive API documentation is available via the local backend at `/api/docs`; the application health endpoint is `/api/health`.

## External boards and maps

In Find jobs, expand **Find and compare jobs from LinkedIn or Naukri**. The links use the first saved role and location. Complete login or CAPTCHA on the original board. Paste the title and requirements to compare them with the selected résumé. This comparison runs on the OneJob backend without storing the listing or calling an AI provider. It highlights skill mentions and experience signals. Check the original requirements before applying.

Employer details include a Google Maps search for a named company and advertised location. Remote-only and demo openings omit the map. To enable the optional in-page map, set a browser key restricted to your site and the Maps Embed API in NEXT_PUBLIC_GOOGLE_MAPS_KEY before building the frontend. Compose reads it from the root .env. The iframe loads when the candidate asks to show it.

## Checking match quality

The recommended order uses the number of distinct shared skills divided by the number
of distinct skills detected on the listing plus two. The adjustment reduces the advantage
of very short descriptions. Ties favour more shared skills, a local match and then
recency. Choose **Newest first** to prioritise publication date. A skill mention
does not establish proficiency or indicate that an employer requires it.

**Graduation year** requires explicit batch wording. It can miss openings that accept
all graduates. **Shared résumé skills** requires a minimum overlap and may hide
incomplete LinkedIn listings. Clear result filters before widening your target.
Check fees, degree, exclusions, dates and application status on the original source.

Run the pure regression checks with
`python -m unittest backend.tests.test_matching_rules`. For a release evaluation,
have candidates independently label a fresh pool of listings for their target and
résumé before viewing rankings. Track precision at ten, recall over the labelled pool,
empty searches, stale links and missed seniority requirements separately by role.
Passing the regression suite does not establish a production accuracy percentage.
