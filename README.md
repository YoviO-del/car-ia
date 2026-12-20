# First Read

First Read helps students decide what to edit on a LinkedIn profile. It turns the available profile text into a short list of priorities, then explains the reasoning behind each section score. Students can revisit a report after editing their profile and run the review again.

**React 19 · Tailwind CSS 4 · FastAPI · MySQL · SQLAlchemy · LangChain · OpenAI · Apify**

[Open the public demo](https://first-read-three.vercel.app) or [explore the fictional sample](https://first-read-three.vercel.app/app/sample). No tester password is required.

[Try the sample](#try-the-sample) · [Configure live reviews](#configure-live-reviews) · [Architecture](#architecture) · [API](#api) · [Tests](#tests)

## Try the sample

The fictional sample runs locally without a LinkedIn account, MySQL server, API keys or Node.js. The compiled frontend is checked in. Use Python 3.11+ in a new PowerShell window.

```powershell
git clone https://github.com/YoviO-del/car-ia.git
cd car-ia
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:MY_SQL_URL = "sqlite://"
$env:SESSION_SECRET_KEY = .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
.\Start-First-Read.cmd
```

Open the [sample report](http://127.0.0.1:8000/app/sample). Expand the priorities, select **Experience**, then step through the sections with **Next**. On a phone, open **Section scores** to jump to a section.

| Sample section | Score | What the reader learns |
| --- | --- | --- |
| Experience | 7/10 | The internship lists tools but leaves out the problem and who benefited. |
| About | 8/10 | The opening could name the role the student wants. |
| Headshot | Not evaluated | The reviewer has no image evidence. An unavailable score is different from zero. |

The [sample data](web/src/data.js) lives in the browser. SQLite only satisfies the server's startup configuration for this walkthrough. Stop the server with Ctrl+C and close this shell before configuring live reviews so the temporary variables do not override your settings.

## Configure live reviews

Use a fresh PowerShell window in the repository root with the Python dependencies installed. Copy [`.env.example`](.env.example) to `.env` if you do not already have one. Keep credentials out of Git. Process variables take precedence over `.env`, followed by the legacy `.venv-1/.env` file.

| Setting | Purpose |
| --- | --- |
| `MY_SQL_URL` | SQLAlchemy connection string for an existing MySQL 8.0.13+ database, using the `mysql+pymysql` driver. |
| `SESSION_SECRET_KEY` | Random signing secret of at least 32 characters. Generate one locally with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. |
| `SESSION_HTTPS_ONLY` | Set to `false` for local HTTP only. Use `true` for HTTPS. The Windows launcher defaults to local HTTP. |
| `LINKEDIN_CLIENT_ID`, `LINKEDIN_CLIENT_SECRET` | Credentials for [Sign In with LinkedIn using OpenID Connect](https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/sign-in-with-linkedin-v2). |
| `CARIA_CALLBACK_URL` | Register `http://127.0.0.1:8000/auth/callback/linkedin` with LinkedIn for local use. Keep the same scheme, hostname and port throughout sign-in. |
| `API_KEY` | Apify token for the [LinkedIn profile scraper](https://apify.com/harvestapi/linkedin-profile-scraper). |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | OpenAI credentials and a model that supports structured output. The default model is `gpt-4o-mini`. |

Create missing tables in a new database, then start the server. The first command leaves existing tables unchanged and does not perform migrations.

```powershell
.\.venv\Scripts\python.exe -m database
.\Start-First-Read.cmd
```

Open [First Read](http://127.0.0.1:8000/app), sign in and submit a public LinkedIn profile URL you have permission to review. **Creating or refreshing a report can incur Apify and OpenAI charges.** The dashboard lists the newest report first. Reanalyzing updates the same report. Creating a fourth report asks you to confirm which one it will replace.

For a manual launch, set the cookie policy in your environment and run `python -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log` from the activated virtual environment.

## Hosting on Vercel

The Vercel entrypoint is `hosting:app`. It serves the sample by default, including on preview deployments. The public demo has no account, saved-report or provider routes. Local development still uses `main:app`.

For live reviews, configure the following in the production environment only.

1. Use a hosted MySQL connection in `MY_SQL_URL` or a PostgreSQL connection in `DATABASE_URL`. Use TLS. Keep only the selected variable set. Initialize the hosted database with `python -m database` from a trusted environment using that connection. This creates `profile_information` and `review_usage`. No local reports are copied.
2. Register `https://first-read-three.vercel.app/auth/callback/linkedin` for this deployment, and set `CARIA_CALLBACK_URL` to the same address. Other deployments must use their own production hostname.
3. Add a fresh `SESSION_SECRET_KEY`, both LinkedIn credentials, `API_KEY` for Apify and `OPENAI_API_KEY` as server-only settings. The production entrypoint enforces secure cookies and a site-wide cap of 10 analysis attempts per UTC day. Refreshes and unsuccessful provider calls count against this cap.
4. Set `FIRST_READ_LIVE=1` last. Redeploy and verify sign-in and account isolation before sharing live reviews. Remove the flag and redeploy to return to the sample. The public sample never calls the providers.

Use `vercel deploy --prod` from the linked repository root. Keep `.vercel`, environment files, generated user data and local environments outside deployment uploads.

## Architecture

1. **Sign-in.** [Authlib and FastAPI](SocialLogin/openAuth.py) handle LinkedIn's authorization code flow. The authenticated UserInfo subject identifies the account. A signed session cookie keeps the browser signed in for up to eight hours.
2. **Profile retrieval.** [FastAPI](main.py) validates the URL. The [Apify client](Scraping/scraping.py) requests a single profile and rejects missing or ambiguous responses.
3. **Review.** [LangChain and Pydantic](AIAnalysis/langchainapplication.py) turn selected fields into a validated report with an overall score out of 100, eight section entries and ordered edits. Available sections score from 0 to 10. Both photos and missing posts receive a null score. The UI adds a coaching question for each section.
4. **History.** [SQLAlchemy](storage.py) stores up to three reports per account in MySQL. Each entry has a UUID, a UTC timestamp, the submitted URL and the report. [React](web/src/App.jsx) displays the result and lets the user refresh, delete or revisit reports.

### What happens if two tabs save at once?

The browser sends `Expected-Replacement` with the confirmed oldest report ID or `none` when a slot is free. The server checks the value before calling the providers and again under a MySQL row lock when saving. If the replacement target changed, the API returns `409` so the user can review the new list. A provider call may already have completed. A failed analysis leaves the existing reports intact.

## API

FastAPI serves the [web app](webapp.py) and [interactive API docs](http://127.0.0.1:8000/docs) on the same origin. The default API base in [`web/src/data.js`](web/src/data.js) is empty. Use the signed-in browser session for these routes.

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/` | Return the signed-in account for JSON clients. HTML requests redirect to `/app`. |
| POST | `/analyze` | Pass a public URL such as `https://www.linkedin.com/in/example` in the `linkedinUser` query parameter. Returns a new report with status 201. |
| GET | `/reports` | List the account's reports, oldest first. |
| GET | `/report/{report_id}` | Retrieve one saved report. |
| PUT | `/update-report/{report_id}` | Review the saved URL again and keep the report ID. |
| DELETE | `/report/{report_id}` | Delete one report and return 204. |
| DELETE | `/reports` | Delete all reports for this account and return 204. |
| POST | `/auth/logout` | Clear the session. |

Missing sessions return `401`. An unknown report or one owned by another account returns `404`. The HTML sign-in callback returns to `/app`.

## Tests

From the repository root, run the Python suite against a local MySQL database with the table initialized. The database tests use synthetic accounts in connection-local temporary tables and require permission to create them. They skip on other database configurations. The tests simulate LinkedIn, Apify and OpenAI calls.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

For the frontend, use Node.js 22+ to install dependencies, run tests and rebuild the checked-in files in `web/static`.

```powershell
cd web
npm.cmd ci
npm.cmd test
npm.cmd run build
cd ..
```

The [16 Python tests](tests) cover sign-in, session handling, report ownership, replacement conflicts, refreshes, deletion, provider responses, browser routes, hosting settings and the daily quota. The [4 Node tests](web/test/data.test.js) check URL normalization, missing scores, history order and API client behavior. The automated suites do not verify live provider availability or scoring accuracy.

## Data and limitations

This is a portfolio demo. LinkedIn sign-in identifies the reviewer. It does not establish ownership of the submitted profile. Apify receives the URL, and OpenAI receives selected profile fields. URLs may appear in request or proxy logs. The scores are writing feedback and do not predict hiring outcomes.

Keep the launcher on loopback. For a remote demo, use HTTPS, secure cookies, a matching registered callback and restricted access. Before a public deployment, add rate limits, stronger CSRF controls and log redaction.
