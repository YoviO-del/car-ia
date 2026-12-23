# First Read

First Read helps students decide what to edit on a LinkedIn profile. It reviews available profile details, the headshot, the cover photo and up to three original posts. Each report starts with a numbered list of priorities and explains each section score. Students can revisit a report after editing their profile and run the review again.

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
| Headshot | 9/10 | The lighting is even. A little more space above the head would help the circular crop. |
| Cover photo | 8/10 | Move lettering away from the profile picture. |
| Posts | 7/10 | The workshop post explains a skill. The certification post needs a concrete example. |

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
| `API_KEY` | Apify token for the [profile scraper](https://apify.com/harvestapi/linkedin-profile-scraper) and [original posts lookup](https://apify.com/harvestapi/linkedin-profile-posts/input-schema). |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | OpenAI credentials and a model supporting [image inputs](https://developers.openai.com/api/docs/guides/images-vision) and structured output. The default is `gpt-4o-mini`. |

Create missing tables in a new database, then start the server. The first command leaves existing tables unchanged and does not perform migrations.

```powershell
.\.venv\Scripts\python.exe -m database
.\Start-First-Read.cmd
```

Open [First Read](http://127.0.0.1:8000/app) and sign in. Choose **Review my profile**, select a previously reviewed link or enter yours, then choose **Save and review**. After a successful review the button uses your saved link across sessions. The app never assumes that a previously reviewed profile belongs to you. Choose **Change link** to replace or remove the shortcut. **Review another profile** keeps it unchanged.

The sample is fictional. Its header checks the current session and offers **My reports** and **Sign out** for a signed-in viewer. Guests can sign in with LinkedIn. The sample never loads report history or starts an analysis. Preview deployments skip session checks and link back home.

**Creating or refreshing a report can incur Apify and OpenAI charges.** The dashboard lists the newest report first. Reanalyzing updates the same report. Creating a fourth report asks you to confirm which one it will replace.

For a manual launch, set the cookie policy in your environment and run `python -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log` from the activated virtual environment.

## Hosting on Vercel

The Vercel entrypoint is `hosting:app`. Production uses LinkedIn sign-in and Neon PostgreSQL. Preview deployments and installations without the live flag expose only the sample. Local development uses `main:app`.

During a Vercel build, [publish_assets.py](publish_assets.py) copies the compiled files from `web/static` to `public/first-read` for CDN delivery. HTML and API responses stay dynamic. The sign-in page skips the anonymous dashboard request, and the AI client loads only when a review needs it.

For live reviews, configure the following in the production environment only.

1. Use a hosted MySQL connection in `MY_SQL_URL` or a PostgreSQL connection in `DATABASE_URL`. Use TLS. Keep only the selected variable set. Initialize the hosted database with `python -m database` from a trusted environment using that connection. This creates `profile_information` and `review_usage`. No local reports are copied.
2. Register `https://first-read-three.vercel.app/auth/callback/linkedin` for this deployment, and set `CARIA_CALLBACK_URL` to the same address. Other deployments must use their own production hostname.
3. Add a fresh `SESSION_SECRET_KEY`, both LinkedIn credentials, `API_KEY` for Apify and `OPENAI_API_KEY` as production secrets. Create separate Fernet keys with `cryptography.fernet.Fernet.generate_key()` for `PROFILE_DATA_KEY` and `SESSION_ENCRYPTION_KEY`. Generate a separate `PROFILE_INDEX_KEY` with `secrets.token_urlsafe(32)`. Losing the data or index key can make saved reports inaccessible. Plan a migration before changing either key or connecting a legacy database.
4. Set `FIRST_READ_LIVE=1` last. Redeploy and verify sign-in and account isolation before sharing live reviews. Remove the flag and redeploy to return to the sample. The public sample never calls the providers.

Use `vercel deploy --prod` from the linked repository root. Keep `.vercel`, environment files, generated user data and local environments outside deployment uploads.

## Architecture

1. **Sign-in.** [Authlib and FastAPI](SocialLogin/openAuth.py) handle LinkedIn's authorization code flow. The authenticated UserInfo subject identifies the account. Production sessions use signed, encrypted, HttpOnly cookies over HTTPS with an eight-hour lifetime.
2. **Profile retrieval.** [FastAPI](main.py) validates the URL. The [Apify client](Scraping/scraping.py) requests one profile. A [separate lookup](Scraping/evidence.py) requests up to three original posts, checks authorship and excludes reposts, quoted posts, comments and reactions. If the profile is unavailable, a matching original post can still supply text and an author photo.
3. **Review.** [LangChain and Pydantic](AIAnalysis/langchainapplication.py) produce eight section entries and an ordered list of edits. Python checks the available evidence and calculates the overall score. [React](web/src/Report.jsx) numbers the priorities and lists unscored sections.
4. **History.** [SQLAlchemy](storage.py) stores up to three reports per account. Each entry has a UUID, a UTC timestamp, the submitted URL and the report. Production uses a pseudonymous account key and an [encrypted document](privacy.py) for the name and report history.

### How student profiles are scored

The rubric considers progress toward 500 connections, a concise About section and resume, relevant recent work, education and academic honors, professional activities, leadership and substantive posts. Students can earn full credit with a single well-described role. The rubric directs the reviewer to account for career stage and avoid deductions for opportunities a student has yet to earn.

The server retrieves images from LinkedIn's media host over HTTPS, rejects redirects, validates the file size and pixel dimensions, and decodes the image in memory. The reviewer receives the images labeled by section. It can assess framing, lighting and legibility. A URL alone cannot earn a photo score. Posts are scored only when original text is available. One post is enough. The reviewer does not infer posting frequency.

Each evaluated section receives 0 to 10 points. The overall score is the mean of evaluated scores multiplied by 10, rounded to the nearest integer. The fictional sample scores 65 out of 80, or 81 out of 100. A genuine zero counts. An unavailable section is labeled **Not evaluated** and excluded. If no section can be evaluated, the overall score is unavailable.

New reports include `rubric_version: 3`, `unavailable_sections` and a count of original posts when text is available. Existing reports retain their previous scores until the user selects **Reanalyze**. This makes new provider requests and uses one of the shared daily attempts.

### What happens if two tabs save at once?

The browser sends `Expected-Replacement` with the confirmed oldest report ID or `none` when a slot is free. The server checks the value before calling the providers and again under a database row lock when saving. If the replacement target changed, the API returns `409` so the user can review the new list. A provider call may already have completed. A failed analysis leaves the existing reports intact.

## API

FastAPI serves the [web app](webapp.py) and [interactive API docs](http://127.0.0.1:8000/docs) on the same origin. The default API base in [`web/src/data.js`](web/src/data.js) is empty. Use the signed-in browser session for these routes.

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/` | Return the signed-in account for JSON clients. HTML requests redirect to `/app`. |
| GET | `/dashboard` | Return the account, its reports and the optional saved profile URL. |
| POST | `/analyze` | Send `{"linkedinUser":"https://www.linkedin.com/in/example"}` in the JSON body. Optional `save_as_mine: true` sets the shortcut in the same transaction as a successful report. Returns 201. |
| DELETE | `/profile-link` | Remove the current account’s shortcut without deleting reports. Returns 204. |
| GET | `/reports` | List the account's reports, oldest first. |
| GET | `/report/{report_id}` | Retrieve one saved report. |
| PUT | `/update-report/{report_id}` | Review the saved URL again and keep the report ID. |
| DELETE | `/report/{report_id}` | Delete one report and return 204. |
| DELETE | `/reports` | Delete the account's report history and return 204. The separate profile shortcut remains until removed. |
| POST | `/auth/logout` | Clear the session. |

Missing sessions return `401`. An unknown report or one owned by another account returns `404`. The HTML sign-in callback returns to `/app`.

### Troubleshooting sign-in

Start from the [production app](https://first-read-three.vercel.app/app). Complete the LinkedIn prompt in the same browser. After a cancellation or expired link, use the sign-in button again to start a fresh attempt. When the browser does not return the session, open the site in a regular browser tab and check its site cookie permission. A configuration warning calls for checking the registered callback and the app's OpenID Connect product.

Local and hosted installs pin the same Authlib release. Let Authlib retain the complete authorization state in the encrypted production session, including the flow marker and redirect URI. Filtering this record down to the redirect URI causes valid callbacks to fail. Run the sign-in tests before upgrading Authlib.

The server records the failed stage and an allowlisted reason or exception type. Keep authorization codes, callback URLs with query parameters, session cookies and tokens out of support messages. A rejected sign-in never triggers a paid analysis.

Both analysis and refresh reserve a place in a shared daily counter before calling providers. After 10 attempts the service returns `429` until midnight UTC. Failed calls count. A review can incur charges for the profile lookup, the post lookup and AI processing of text and images. The limit counts review attempts, so the dollar cost varies.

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

The [Python tests](tests) cover sign-in, encrypted storage, account isolation, report history, the rubric, image validation, authorship checks, missing evidence, hosting and the daily quota. The [Node tests](web/test/data.test.js) check URL normalization, score coverage, history order and request formatting. The automated suites use simulated providers.

## Data and limitations

[LinkedIn sign-in](https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/sign-in-with-linkedin-v2) identifies the reviewer and keeps reports associated with their account. The public profile lookup is separate. Signing in does not unlock private posts or establish ownership of a submitted URL. Use your own profile or get permission from the person you are helping.

Apify receives the submitted URL over HTTPS. OpenAI receives selected profile fields, available profile images and up to three original post texts. First Read saves the encrypted report and profile URL in production. It does not save source images or whole scraper responses in its database. Feedback may refer to details from the profile. Daily quota counts and operational metadata are separate from the encrypted document. Scores assess presentation and do not predict hiring outcomes.

Keep the local launcher on loopback. The production database starts independently of your local database. Existing local MySQL records and local development cookies do not automatically receive production encryption.
