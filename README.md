# First Read

First Read helps students decide what to edit on a LinkedIn profile. It turns the available profile text into a short list of priorities, then explains the reasoning behind each section score. Students can revisit a report after editing their profile and run the review again.

**React 19 · Tailwind CSS 4 · FastAPI · PostgreSQL · MySQL · SQLAlchemy · LangChain · OpenAI · Apify**

[Sign in with LinkedIn](https://first-read-three.vercel.app/app) to review a profile, or [explore the fictional sample](https://first-read-three.vercel.app/app/sample) without an account. The hosted service allows 10 review attempts per UTC day across all accounts.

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

Open the [sample report](http://127.0.0.1:8000/app/sample). Read the numbered edits in priority order, select **Experience**, then step through the sections with **Next**. On a phone, open **Section scores** to jump to a section.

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

The Vercel entrypoint is `hosting:app`. Production uses LinkedIn sign-in and Neon PostgreSQL. Preview deployments and installations without the live flag expose only the sample. Local development uses `main:app`.

For live reviews, configure the following in the production environment only.

1. Use a hosted MySQL connection in `MY_SQL_URL` or a PostgreSQL connection in `DATABASE_URL`. Use TLS. Keep only the selected variable set. Initialize the hosted database with `python -m database` from a trusted environment using that connection. This creates `profile_information` and `review_usage`. No local reports are copied.
2. Register `https://first-read-three.vercel.app/auth/callback/linkedin` for this deployment, and set `CARIA_CALLBACK_URL` to the same address. Other deployments must use their own production hostname.
3. Add a fresh `SESSION_SECRET_KEY`, both LinkedIn credentials, `API_KEY` for Apify and `OPENAI_API_KEY` as production secrets. Create separate Fernet keys with `cryptography.fernet.Fernet.generate_key()` for `PROFILE_DATA_KEY` and `SESSION_ENCRYPTION_KEY`. Generate a separate `PROFILE_INDEX_KEY` with `secrets.token_urlsafe(32)`. Losing the data or index key can make saved reports inaccessible. Plan a migration before changing either key or connecting a legacy database.
4. Set `FIRST_READ_LIVE=1` last. Redeploy and verify sign-in and account isolation before sharing live reviews. Remove the flag and redeploy to return to the sample. The public sample never calls the providers.

Use `vercel deploy --prod` from the linked repository root. Keep `.vercel`, environment files, generated user data and local environments outside deployment uploads.

## Architecture

1. **Sign-in.** [Authlib and FastAPI](SocialLogin/openAuth.py) handle LinkedIn's authorization code flow. The authenticated UserInfo subject identifies the account. Production sessions use signed, encrypted, HttpOnly cookies over HTTPS with an eight-hour lifetime.
2. **Profile retrieval.** [FastAPI](main.py) validates the URL. The [Apify client](Scraping/scraping.py) requests a single profile and rejects missing or ambiguous responses.
3. **Review.** [LangChain and Pydantic](AIAnalysis/langchainapplication.py) produce eight section entries and an ordered list of edits. Python checks the available evidence and calculates the overall score. [React](web/src/Report.jsx) numbers the priorities and lists unscored sections.
4. **History.** [SQLAlchemy](storage.py) stores up to three reports per account. Each entry has a UUID, a UTC timestamp, the submitted URL and the report. Production uses a pseudonymous account key and an [encrypted document](privacy.py) for the name and report history.

### How student profiles are scored

The rubric considers progress toward 500 connections, a concise About section and resume, relevant recent work, education and academic honors, professional activities, leadership and substantive posts. Students can earn full credit with a single well-described role. The rubric directs the reviewer to account for career stage and avoid deductions for opportunities a student has yet to earn.

The reviewer receives text. Headshots and cover photos receive self-check guidance. Posts are scored only when their text is available. Each evaluated section receives 0 to 10 points. The overall score is the mean of evaluated scores multiplied by 10, rounded to the nearest integer. The sample scores 41 out of 50, or 82 out of 100. A genuine zero counts. An unavailable score is excluded. If no section can be evaluated, the overall score is unavailable.

New reports include `rubric_version: 2` and `unavailable_sections`. Existing reports retain their previous scores until the user requests a fresh review.

### What happens if two tabs save at once?

The browser sends `Expected-Replacement` with the confirmed oldest report ID or `none` when a slot is free. The server checks the value before calling the providers and again under a database row lock when saving. If the replacement target changed, the API returns `409` so the user can review the new list. A provider call may already have completed. A failed analysis leaves the existing reports intact.

## API

FastAPI serves the [web app](webapp.py) and [interactive API docs](http://127.0.0.1:8000/docs) on the same origin. The default API base in [`web/src/data.js`](web/src/data.js) is empty. Use the signed-in browser session for these routes.

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/` | Return the signed-in account for JSON clients. HTML requests redirect to `/app`. |
| POST | `/analyze` | Send `{"linkedinUser":"https://www.linkedin.com/in/example"}` in the JSON body. Returns a new report with status 201. |
| GET | `/reports` | List the account's reports, oldest first. |
| GET | `/report/{report_id}` | Retrieve one saved report. |
| PUT | `/update-report/{report_id}` | Review the saved URL again and keep the report ID. |
| DELETE | `/report/{report_id}` | Delete one report and return 204. |
| DELETE | `/reports` | Delete all reports for this account and return 204. |
| POST | `/auth/logout` | Clear the session. |

Missing sessions return `401`. An unknown report or one owned by another account returns `404`. The HTML sign-in callback returns to `/app`.

Both analysis and refresh reserve a place in a shared daily counter before calling providers. After 10 attempts the service returns `429` until midnight UTC. Failed provider calls count. Provider charges vary.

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

The [22 Python tests](tests) cover sign-in, encrypted sessions and report storage, ownership, replacement conflicts, refreshes, deletion, the student rubric, score calculations, browser routes, hosting and the daily quota. The [7 Node tests](web/test/data.test.js) check URL normalization, score coverage, history order and request formatting. The suites use simulated providers and cannot measure the quality of live advice.

## Data and limitations

LinkedIn sign-in identifies the reviewer. It does not establish ownership of the submitted profile. Submit only profiles you have permission to process. The app sends profile URLs in HTTPS request bodies to keep them out of routine access URLs. Apify receives the URL and OpenAI receives selected profile fields. The application decrypts stored reports when the owner reads them. Daily quota counts and operational metadata are separate from the encrypted document. Scores are writing feedback and do not predict hiring outcomes.

Keep the local launcher on loopback. The production database starts independently of your local database. Existing local MySQL records and local development cookies do not automatically receive production encryption.
