import logging
import os
from urllib.parse import urlsplit

from authlib.integrations.base_client.errors import MismatchingStateError, OAuthError
from authlib.oauth2.client import OAuth2Client
from authlib.integrations.starlette_client import OAuth, StarletteOAuth2App
from starlette.responses import HTMLResponse, RedirectResponse
from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from database import get_db

from auth_dependencies import get_profile
from storage import profile_row

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth")


class LinkedInOAuth(StarletteOAuth2App):
    """Use the authorization code flow and identify the member via UserInfo."""

    async def create_authorization_url(self, redirect_uri=None, **kwargs):
        metadata = await self.load_server_metadata()
        # Building a redirect needs no outbound connection or HTTP client.
        client = OAuth2Client(session=None, client_id=self.client_id,
                              redirect_uri=redirect_uri, scope="openid profile")
        url, state = client.create_authorization_url(
            metadata["authorization_endpoint"], enable_extended_login="true", **kwargs
        )
        # Authlib binds these to the signed session and checks state on callback.
        return {"url": url.replace("+", "%20"), "state": state}


# Authlib 1.10 keeps multiple pending attempts and checks their expiry and
# flow. Keep the complete framework state, including its "authorize" marker.
oauth = OAuth()
linkedin = oauth.register(
    name="linkedin",
    client_cls=LinkedInOAuth,
    client_id=os.getenv("LINKEDIN_CLIENT_ID"),
    client_secret=os.getenv("LINKEDIN_CLIENT_SECRET"),
    # LinkedIn's published OpenID endpoints. Avoid discovery on each cold start.
    authorization_endpoint="https://www.linkedin.com/oauth/v2/authorization",
    token_endpoint="https://www.linkedin.com/oauth/v2/accessToken",
    userinfo_endpoint="https://api.linkedin.com/v2/userinfo",
    client_kwargs={
        "token_endpoint_auth_method": "client_secret_post",
    },
)


@router.get("/start", include_in_schema=False)
def start(request: Request):
    request.session["cookie_check"] = True
    return RedirectResponse("/auth/ready", headers={"Cache-Control": "no-store"})


@router.get("/ready", include_in_schema=False)
def ready(request: Request):
    if not request.session.get("cookie_check"):
        raise HTTPException(401, "Session cookie missing. Open /auth/start in a browser that allows cookies.")
    return HTMLResponse(
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Sign in to First Read</title>'
        '<main style="font:18px system-ui;max-width:440px;margin:12vh auto;padding:24px">'
        '<h1>Sign in to First Read</h1><p>Keep this tab open through LinkedIn sign-in.</p>'
        '<a style="display:inline-block;background:#075ca8;color:white;padding:12px 18px;'
        'border-radius:8px;text-decoration:none" href="/auth/login/linkedin">Continue with LinkedIn</a></main>',
        headers={"Cache-Control": "no-store"},
    )


@router.get("/login/linkedin", include_in_schema=False)
async def login(request: Request):
    if not linkedin.client_id or not linkedin.client_secret:
        raise HTTPException(503, "LinkedIn login is not configured")
    callback = os.getenv("CARIA_CALLBACK_URL") or str(request.url_for("auth_callback"))
    target = urlsplit(callback)
    if (target.scheme, target.netloc) != (request.url.scheme, request.url.netloc):
        # Visitors may arrive through a Vercel deployment alias. Start the
        # session on the registered origin so the callback gets its own cookie.
        if (os.getenv("VERCEL_ENV") == "production" and target.scheme == "https"
                and target.path == "/auth/callback/linkedin" and target.hostname
                and not target.username and not target.query and not target.fragment):
            return RedirectResponse(f"https://{target.netloc}/auth/login/linkedin", 303)
        raise HTTPException(400, "Start login on the same origin as the configured callback.")
    return await linkedin.authorize_redirect(request, callback)


def save_login(db, uid, name):
    with db.begin():
        row = profile_row(db, uid, create=True)
        if os.getenv("PROFILE_DATA_KEY"):
            if name:
                row.report_JSON = {**row.report_JSON, "name": name}
            return row.report_JSON.get("name")
        if name:
            row.profile_name = name
        return row.profile_name


# Only fixed codes may reach logs and the browser. Never forward raw callback
# parameters, LinkedIn's error descriptions, access tokens or member details.
ISSUES = {
    "user_cancelled_login": "cancelled",
    "user_cancelled_authorize": "consent",
    "access_denied": "consent",
    "unauthorized_scope_error": "setup",
    "invalid_scope": "setup",
    "invalid_client": "setup",
    "invalid_client_id": "setup",
    "invalid_redirect_uri": "setup",
    "redirect_uri_mismatch": "setup",
    "unauthorized_client": "setup",
    "invalid_grant": "restart",
    "invalid_request": "restart",
    "login_required": "provider",
    "interaction_required": "provider",
    "temporarily_unavailable": "unavailable",
    "server_error": "unavailable",
    "too_many_requests": "unavailable",
}


def login_failure(request, issue, detail):
    request.state.login_issue = issue
    return HTTPException(401, detail)


@router.get("/callback/linkedin", include_in_schema=False)
async def auth_callback(request: Request, db=Depends(get_db)):
    stage = "authorization" if request.query_params.get("error") else "exchange"
    try:
        # Authlib raises on a provider rejection before its normal state check.
        # Consume only this browser's matching attempt, even on cancellation.
        if stage == "authorization":
            state = request.query_params.get("state")
            attempt = await linkedin.framework.get_state_data(request.session, state) if state else None
            if not attempt or attempt.get("flow") != "authorize":
                raise MismatchingStateError()
            await linkedin.framework.clear_state_data(request.session, state)
            raise OAuthError(error=request.query_params["error"])
        if request.query_params.get("state") and not request.query_params.get("code"):
            raise MismatchingStateError()
        token = await linkedin.authorize_access_token(request)
        stage = "userinfo"
        # Only the provider's authenticated UserInfo response supplies identity.
        info = await linkedin.userinfo(token=token)
        uid = info["sub"]
        name = info.get("name")
        if not isinstance(uid, str) or not 1 <= len(uid) <= 36 or uid.strip() != uid:
            raise ValueError("Invalid subject")
    except MismatchingStateError:
        # A provider error can itself lack a usable state. Never exchange a
        # code, consume an unrelated attempt, or trust that error as identity.
        returned = request.query_params.get("state", "")
        error = request.query_params.get("error")
        has_code = bool(request.query_params.get("code"))
        cookie = "caria" in request.cookies
        pending = any(k.startswith("_state_linkedin_") for k in request.session)
        shape = "present" if f"_state_linkedin_{returned}" in request.session else "unmatched"
        reason = "code" if has_code else "incomplete"
        if error:
            reason = error if error in ISSUES else "unknown_error"
        logger.warning("LinkedIn sign-in stage=unmatched reason=%s state=%s cookie=%s pending=%s",
                       reason, shape, cookie, pending)
        issue = "restart"
        if error:
            issue = "provider"
        elif not cookie and has_code and returned:
            issue = "session"
        raise login_failure(request, issue,
                            "Start a new sign-in in the same browser.") from None
    except Exception as error:
        reason = error.error if isinstance(error, OAuthError) and isinstance(error.error, str) else None
        safe_reason = reason if reason in ISSUES else type(error).__name__
        logger.warning("LinkedIn sign-in stage=%s reason=%s", stage, safe_reason)
        raise login_failure(request, ISSUES.get(reason, "provider"),
                            "LinkedIn sign-in did not complete.") from None

    name = await run_in_threadpool(save_login, db, uid, name)
    request.session.clear()
    request.session.update(linkedin_id=uid, name=name)
    return get_profile(request)


@router.post("/logout")
def logout(request: Request, user=Depends(get_profile)):
    request.session.clear()
    return {"signed_out": True}
