"""Serve First Read and keep the JSON API at its original addresses."""
from pathlib import Path

from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

WEB = Path(__file__).resolve().parent / "web"
HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'",
}


def install(app):
    app.mount("/first-read", StaticFiles(directory=WEB / "static"), name="first-read")

    @app.get("/app", include_in_schema=False)
    @app.get("/app/sample", include_in_schema=False)
    @app.get("/app/report/{report_id}", include_in_schema=False)
    def frontend():
        return FileResponse(WEB / "index.html", headers=HEADERS)

    @app.middleware("http")
    async def web_flows(request: Request, call_next):
        path = request.url.path
        browser = request.method == "GET" and "text/html" in request.headers.get("accept", "")
        if browser and path in ("/", "/auth/start"):
            return RedirectResponse("/app", status_code=303, headers=HEADERS)
        if request.method in {"POST", "PUT", "DELETE"} and request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
            return JSONResponse({"detail": "Use this site's own form."}, status_code=403)
        response = await call_next(request)
        if path.startswith("/first-read/"):
            response.headers["Cache-Control"] = "no-cache"
        elif path not in ("/docs", "/redoc", "/openapi.json"):
            response.headers["Cache-Control"] = "no-store"
        if browser and path.startswith("/auth/"):
            if response.status_code >= 400:
                reason = "setup" if response.status_code == 503 else "signin"
                return RedirectResponse("/app?error=" + reason, status_code=303, headers=HEADERS)
            if path == "/auth/callback/linkedin" and response.status_code == 200:
                return RedirectResponse("/app", status_code=303, headers=HEADERS)
        return response
