import os
import unittest
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlsplit

import httpx
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from main import app
from SocialLogin.openAuth import linkedin


HTML = {"accept": "text/html,application/xhtml+xml"}
START = "/auth/login/linkedin"
CALLBACK = "/auth/callback/linkedin"
ORIGIN = "https://testserver"


class SignInTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, CARIA_CALLBACK_URL=ORIGIN + CALLBACK,
                                     SESSION_ENCRYPTION_KEY=Fernet.generate_key().decode()))
        self.enterContext(patch.object(linkedin, "client_id", "example"))
        self.enterContext(patch.object(linkedin, "client_secret", "example-secret"))
        app.middleware_stack = None
        self.addCleanup(setattr, app, "middleware_stack", None)
        self.browser = self.enterContext(TestClient(app, base_url=ORIGIN, follow_redirects=False))

    def start(self):
        response = self.browser.get(START, headers=HTML)
        self.assertEqual(response.status_code, 302)
        uri = urlsplit(response.headers["location"])
        self.assertEqual(uri.scheme + "://" + uri.netloc + uri.path,
                         "https://www.linkedin.com/oauth/v2/authorization")
        self.assertIn("scope=openid%20profile", uri.query)
        args = parse_qs(uri.query)
        self.assertEqual(args["redirect_uri"], [ORIGIN + CALLBACK])
        self.assertEqual(args["enable_extended_login"], ["true"])
        self.assertNotIn("client_secret", args)
        self.assertIn("httponly", response.headers["set-cookie"].lower())
        return args["state"][0]

    def complete(self, **params):
        result = self.browser.get(CALLBACK, params=params, headers=HTML)
        self.assertEqual(result.status_code, 303)
        self.assertEqual(result.headers["cache-control"], "no-store")
        return result.headers["location"]

    def test_provider_errors_are_separate_and_private(self):
        reasons = {"user_cancelled_login":"cancelled", "user_cancelled_authorize":"consent",
                   "access_denied":"consent", "unauthorized_scope_error":"setup",
                   "server_error":"unavailable", "unknown-private-string":"provider"}
        with patch.object(linkedin, "fetch_access_token", new_callable=AsyncMock) as exchange:
            for error, issue in reasons.items():
                with self.subTest(error=error):
                    state = self.start()
                    with self.assertLogs("SocialLogin.openAuth", "WARNING") as logs:
                        link = self.complete(error=error, error_description="private-detail", state=state)
                    self.assertEqual(link, "/app?error=" + issue)
                    self.assertNotIn(state, str(logs.output))
                    self.assertNotIn("private", str(logs.output))
                    self.assertEqual(self.browser.get("/dashboard").status_code, 401)
            exchange.assert_not_awaited()

    def test_missing_cookie_stale_state_and_rejected_attempt(self):
        with patch.object(linkedin, "fetch_access_token", new_callable=AsyncMock) as exchange:
            state = self.start()
            self.assertEqual(self.complete(state="wrong", code="x"), "/app?error=restart")
            self.assertEqual(self.complete(state=state, error="access_denied"), "/app?error=consent")
            # A rejected attempt was consumed and cannot be reused with a code.
            self.start()
            self.assertEqual(self.complete(state=state, code="x"), "/app?error=restart")
            state = self.start()
            self.browser.cookies.clear()
            self.assertEqual(self.complete(state=state, code="x"), "/app?error=session")
            exchange.assert_not_awaited()

    def test_success_after_cancellation_without_discovery_or_extra_guest_request(self):
        calls = []

        def provider(request):
            calls.append((request.method, str(request.url)))
            if request.method == "POST":
                self.assertEqual(parse_qs(request.content.decode())["redirect_uri"], [ORIGIN + CALLBACK])
                return httpx.Response(200, json={"access_token":"example", "token_type":"Bearer"})
            self.assertEqual(request.headers["authorization"], "Bearer example")
            return httpx.Response(200, json={"sub":"test-account", "name":"Alex"})

        with (patch.dict(linkedin.client_kwargs, transport=httpx.MockTransport(provider)),
              patch("SocialLogin.openAuth.save_login", return_value="Alex")):
            self.assertIn("data-guest", self.browser.get("/app").text)
            self.assertNotIn("data-guest", self.browser.get("/app/sample").text)
            self.assertEqual(self.complete(error="user_cancelled_login", state=self.start()),
                             "/app?error=cancelled")
            self.assertEqual(self.complete(code="one-use", state=self.start()), "/app")
        self.assertEqual(calls, [("POST", "https://www.linkedin.com/oauth/v2/accessToken"),
                                 ("GET", "https://api.linkedin.com/v2/userinfo")])
        self.assertNotIn("data-guest", self.browser.get("/app").text)
        self.assertEqual(self.browser.get("/").json()["user_id"], "test-account")
        self.assertEqual(self.browser.post("/auth/logout").status_code, 200)
        self.assertIn("data-guest", self.browser.get("/app").text)

    def test_production_alias_redirects_before_setting_a_cookie(self):
        with patch.dict(os.environ, VERCEL_ENV="production"):
            result = self.browser.get("https://example-alias.vercel.app" + START, headers=HTML)
        self.assertEqual(result.status_code, 303)
        self.assertEqual(result.headers["location"], ORIGIN + START)
        self.assertNotIn("set-cookie", result.headers)

    def test_multiple_pending_attempts_preserve_the_authorization_flow(self):
        first = self.start()
        self.start()
        with (patch.object(linkedin, "fetch_access_token", new_callable=AsyncMock) as exchange,
              patch.object(linkedin, "userinfo", new_callable=AsyncMock,
                           return_value={"sub":"fixture", "name":"Alex"}),
              patch("SocialLogin.openAuth.save_login", return_value="Alex")):
            self.assertEqual(self.complete(state=first, code="first-tab"), "/app")
            self.assertEqual(exchange.await_args.kwargs["redirect_uri"], ORIGIN + CALLBACK)
            self.assertEqual(self.complete(state=first, code="first-tab"), "/app?error=restart")
            exchange.assert_awaited_once()

    def test_missing_flow_marker_is_rejected_before_exchange(self):
        # Simulate the old lossy session adapter without ever accepting a
        # legacy entry as a valid authorization flow.
        save = linkedin.framework.set_state_data

        async def legacy(session, state, data):
            await save(session, state, {"redirect_uri": data["redirect_uri"]})

        with patch.object(linkedin.framework, "set_state_data", new=legacy):
            stale = self.start()
        with patch.object(linkedin, "fetch_access_token", new_callable=AsyncMock) as exchange:
            self.assertEqual(self.complete(state=stale, code="old"), "/app?error=restart")
            exchange.assert_not_awaited()
        self.assertEqual(self.browser.get("/").status_code, 401)

    def test_provider_error_from_another_attempt_never_signs_in_or_clears_valid_state(self):
        state = self.start()
        with patch.object(linkedin, "fetch_access_token", new_callable=AsyncMock) as exchange:
            with self.assertLogs("SocialLogin.openAuth", "WARNING") as logs:
                link = self.complete(state="unrelated-private", error="user_cancelled_login",
                                     error_description="private", code="private")
            self.assertEqual(link, "/app?error=provider")
            self.assertIn("stage=unmatched reason=user_cancelled_login", str(logs.output))
            self.assertNotIn("private", str(logs.output))
            self.assertEqual(self.browser.get("/").status_code, 401)
            self.assertEqual(self.complete(state=state, error="access_denied"), "/app?error=consent")
            exchange.assert_not_awaited()

    def test_only_assets_can_be_cached_on_the_cdn(self):
        header = "vercel-cdn-cache-control"
        self.assertIn("s-maxage", self.browser.get("/first-read/app.js").headers[header])
        for route in ("/app", "/dashboard", "/reports", START):
            response = self.browser.get(route, headers=HTML)
            self.assertNotIn(header, response.headers)
            self.assertEqual(response.headers["cache-control"], "no-store")

    def test_token_failure_is_not_a_cookie_error(self):
        response = httpx.Response(400, json={"error":"invalid_grant", "error_description":"private"})
        with patch.dict(linkedin.client_kwargs, transport=httpx.MockTransport(lambda _: response)):
            self.assertEqual(self.complete(state=self.start(), code="bad"), "/app?error=restart")
        self.assertEqual(self.browser.get("/").status_code, 401)
