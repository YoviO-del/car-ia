import logging
import os
from time import time
from urllib.parse import urlsplit

from authlib.integrations.base_client.errors import MismatchingStateError
from authlib.integrations.httpx_client import AsyncOAuth2Client
from authlib.integrations.starlette_client import OAuth, StarletteOAuth2App
from authlib.integrations.starlette_client.integration import StarletteIntegration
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
        async with AsyncOAuth2Client(
            self.client_id,
            redirect_uri=redirect_uri,
            scope="openid profile",
        ) as client:
            url, state = client.create_authorization_url(
                metadata["authorization_endpoint"], **kwargs
            )
        # Authlib binds these to the signed session and checks state on callback.
        return {"url": url, "state": state}


class LinkedInSessions(StarletteIntegration):
    """Keep three pending attempts in the signed cookie, including the newest."""

    async def set_state_data(self, session, state, data):
        prefix = f"_state_{self.name}_"
        now = time()
        pending = sorted(
            ((key, entry) for key, entry in session.items()
             if key.startswith(prefix) and entry.get("exp", 0) > now),
            key=lambda pair: pair[1]["exp"],
        )
        # Authlib replaces prior attempts. Keep only the small callback fields.
        await super().set_state_data(session, state, {
            "redirect_uri": data["redirect_uri"]
        })
        session.update(pending[-2:])

    async def get_state_data(self, session, state):
        entry = session.get(f"_state_{self.name}_{state}", {})
        if entry.get("exp", 0) <= time():
            return None
        return await super().get_state_data(session, state)


oauth = OAuth()
oauth.framework_integration_cls = LinkedInSessions
linkedin = oauth.register(
    name="linkedin",
    client_cls=LinkedInOAuth,
    client_id=os.getenv("LINKEDIN_CLIENT_ID"),
    client_secret=os.getenv("LINKEDIN_CLIENT_SECRET"),
    server_metadata_url="https://www.linkedin.com/oauth/.well-known/openid-configuration",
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


@router.get("/callback/linkedin", include_in_schema=False)
async def auth_callback(request: Request, db=Depends(get_db)):
    try:
        token = await linkedin.authorize_access_token(request)
        # Only the provider's authenticated UserInfo response supplies identity.
        info = await linkedin.userinfo(token=token)
        uid = info["sub"]
        name = info.get("name")
        if not isinstance(uid, str) or not 1 <= len(uid) <= 36 or uid.strip() != uid:
            raise ValueError("Invalid subject")
    except MismatchingStateError:
        logger.warning("LinkedIn state mismatch: cookie=%s pending=%s state_present=%s",
                       "caria" in request.cookies,
                       any(k.startswith("_state_linkedin_") for k in request.session),
                       bool(request.query_params.get("state")))
        raise HTTPException(
            401, "Sign-in session expired or missing. Start again from /auth/start in the same browser."
        ) from None
    except Exception as error:
        reason = getattr(error, "error", None)
        if reason not in ("invalid_client", "invalid_grant", "invalid_scope", "access_denied", "invalid_request"):
            reason = type(error).__name__
        logger.warning("LinkedIn callback failed (%s)", reason)
        if reason == "invalid_client":
            detail = "LinkedIn rejected client authentication during the token exchange."
        elif reason == "invalid_grant":
            detail = "LinkedIn rejected the authorization code. Start a fresh sign-in."
        else:
            detail = "LinkedIn sign-in failed. Check the server log for the error type."
        raise HTTPException(401, detail) from None

    name = await run_in_threadpool(save_login, db, uid, name)
    request.session.clear()
    request.session.update(linkedin_id=uid, name=name)
    return get_profile(request)


@router.post("/logout")
def logout(request: Request, user=Depends(get_profile)):
    request.session.clear()
    return {"signed_out": True}
