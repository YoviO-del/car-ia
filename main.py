import os

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from database import get_db
from privacy import PrivateSessions
from auth_dependencies import get_profile
from SocialLogin.openAuth import router
from Scraping.scraping import scrape
from AIAnalysis.langchainapplication import analyzer
from storage import (check_replacement, delete_reports, find, forget_link,
                     read_dashboard, read_reports, reserve_review, save_report)
from webapp import install

secret = os.getenv("SESSION_SECRET_KEY") or os.getenv("SECRET_KEY")
if not secret or len(secret) < 32:
    raise RuntimeError("Set SESSION_SECRET_KEY to a long random secret (32+ characters)")

app = FastAPI(
    title="First Read | LinkedIn Profile Optimizer",
    description="[Open First Read](/app) in this browser, then return here to test the API.",
)
# Keep signed sessions outside the browser response handler so OAuth sets the cookie on redirect.
install(app)
app.add_middleware(PrivateSessions, secret_key=secret, session_cookie="caria",
                   max_age=28800, same_site="lax",
                   https_only=os.getenv("SESSION_HTTPS_ONLY", "true").lower() != "false")
app.include_router(router)


@app.get("/")
def me(user=Depends(get_profile)):
    return user


@app.get("/dashboard")
def dashboard(user=Depends(get_profile), db=Depends(get_db)):
    return {"account": user, **read_dashboard(db, user["user_id"])}


@app.delete("/profile-link", status_code=204)
def forget_profile_link(user=Depends(get_profile), db=Depends(get_db)):
    forget_link(db, user["user_id"])


@app.get("/reports", summary="List my saved reports", response_model=list[dict],
         responses={401: {"description": "Sign in with LinkedIn in this browser"}})
def reports(user=Depends(get_profile), db=Depends(get_db)):
    return read_reports(db, user["user_id"])


@app.get("/report/{report_id}")
def report(report_id: str, user=Depends(get_profile), db=Depends(get_db)):
    return find(read_reports(db, user["user_id"]), report_id)


async def analyze_profile(url, db):
    limit = os.getenv("FIRST_READ_DAILY_LIMIT")
    if limit is not None:
        await run_in_threadpool(reserve_review, db, int(limit))
    try:
        return await analyzer(await scrape(url))
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, "Profile analysis failed. No report saved.") from None


PROFILE_PATTERN = r"^https://(www\.)?linkedin\.com/in/[A-Za-z0-9_%.-]+/?$"


class ProfileSubmission(BaseModel):
    linkedinUser: str = Field(max_length=250, pattern=PROFILE_PATTERN)
    save_as_mine: bool = Field(default=False, strict=True)


@app.post("/analyze", status_code=201)
async def analyze(
    submission: ProfileSubmission | None = None,
    linkedinUser: str | None = Query(default=None, max_length=250, pattern=PROFILE_PATTERN, deprecated=True),
    user=Depends(get_profile), db=Depends(get_db),
    expected_replacement: str | None = Header(default=None, max_length=36),
):
    if submission is not None:
        linkedinUser = submission.linkedinUser
    elif not linkedinUser or os.getenv("VERCEL_ENV") == "production":
        raise HTTPException(422, "Submit the LinkedIn URL in the JSON request body.")
    if expected_replacement is not None:
        current = await run_in_threadpool(read_reports, db, user["user_id"])
        check_replacement(current, expected_replacement)
    result = await analyze_profile(linkedinUser, db)
    return await run_in_threadpool(save_report, db, user["user_id"], linkedinUser, result,
                                   expected_replacement=expected_replacement,
                                   save_as_mine=submission is not None and submission.save_as_mine)


@app.put("/update-report/{report_id}")
async def update(report_id: str, user=Depends(get_profile), db=Depends(get_db)):
    uid = user["user_id"]
    previous = find(await run_in_threadpool(read_reports, db, uid), report_id)
    url = previous["profile_url"]
    result = await analyze_profile(url, db)
    return await run_in_threadpool(save_report, db, uid, url, result, report_id, previous)


@app.delete("/report/{report_id}", status_code=204)
def remove(report_id: str, user=Depends(get_profile), db=Depends(get_db)):
    delete_reports(db, user["user_id"], report_id)


@app.delete("/reports", status_code=204)
def clear(user=Depends(get_profile), db=Depends(get_db)):
    delete_reports(db, user["user_id"])
