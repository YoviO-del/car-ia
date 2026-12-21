"""Vercel entrypoint. A preview must never fall back to local credentials."""
import os
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from webapp import HEADERS, WEB


def sample_site():
    site = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    site.mount("/first-read", StaticFiles(directory=WEB / "static"), name="first-read")
    template = (WEB / "index.html").read_text(encoding="utf-8")
    shell = template.replace("<html ", "<html data-preview ", 1)

    @site.get("/")
    @site.get("/app")
    @site.get("/app/sample")
    def preview():
        return HTMLResponse(shell, headers=HEADERS)

    @site.get("/auth/login/linkedin")
    def preview_login():
        return RedirectResponse("/app/sample", status_code=303)

    return site


def check_live_settings(settings):
    required = ("SESSION_SECRET_KEY", "SESSION_ENCRYPTION_KEY", "PROFILE_DATA_KEY",
                "PROFILE_INDEX_KEY", "LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET",
                "API_KEY", "OPENAI_API_KEY", "CARIA_CALLBACK_URL")
    if any(not settings.get(key) for key in required):
        raise RuntimeError("Missing production credentials")
    callback = urlsplit(settings["CARIA_CALLBACK_URL"])
    if (callback.scheme != "https" or not callback.hostname or callback.username
            or callback.path != "/auth/callback/linkedin" or callback.query or callback.fragment):
        raise RuntimeError("Specify a fixed HTTPS callback for this deployment")
    db = urlsplit(settings.get("MY_SQL_URL") or settings.get("DATABASE_URL") or "")
    if db.scheme not in ("mysql+pymysql", "postgres", "postgresql", "postgresql+psycopg") or (
            db.hostname in (None, "localhost", "127.0.0.1", "::1")):
        raise RuntimeError("A hosted SQL database is required")


if os.environ.get("VERCEL_ENV") == "production" and os.environ.get("FIRST_READ_LIVE") == "1":
    check_live_settings(os.environ)
    os.environ["SESSION_HTTPS_ONLY"] = "true"
    os.environ["FIRST_READ_DAILY_LIMIT"] = "10"
    from main import app
else:
    app = sample_site()
