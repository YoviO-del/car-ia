import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from main import app
from auth_dependencies import get_profile
from SocialLogin.openAuth import linkedin
from storage import check_replacement

HTML = {"accept": "text/html,application/xhtml+xml"}


class FirstReadTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, base_url="https://testserver")
        self.addCleanup(self.client.close)

    def test_browser_routes_and_sample(self):
        for path in ("/", "/auth/start", "/app/sample", "/app/report/abc"):
            response = self.client.get(path, headers=HTML)
            self.assertEqual(response.status_code, 200)
            self.assertIn("/first-read/app.js", response.text)
            self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(self.client.get("/").status_code, 401)
        for file in ("app.js", "site.css", "student.webp", "pencil.webp", "newsreader.woff2"):
            self.assertEqual(self.client.get("/first-read/" + file).status_code, 200)
        self.assertIn("grid-cols-",self.client.get("/first-read/site.css").text)
        self.assertEqual(self.client.get("/first-read/.env").status_code,404)

    def test_browser_callback_sets_account_and_redirects(self):
        with (
            patch.object(linkedin,"authorize_access_token",new=AsyncMock(return_value={})),
            patch.object(linkedin,"userinfo",new=AsyncMock(return_value={"sub":"fixture", "name":"Test"})),
            patch("SocialLogin.openAuth.save_login",return_value="Test"),
        ):
            result = self.client.get("/auth/callback/linkedin",headers=HTML,follow_redirects=False)
        self.assertEqual(result.status_code,303)
        self.assertEqual(result.headers["location"],"/app")
        self.assertEqual(self.client.get("/").json(),{"user_id":"fixture","name":"Test"})
        self.assertEqual(self.client.post("/auth/logout").status_code,200)
        self.assertEqual(self.client.get("/").status_code,401)

    def test_browser_signin_error_is_recoverable(self):
        result = self.client.get("/auth/callback/linkedin?state=wrong",headers=HTML,follow_redirects=False)
        self.assertEqual(result.headers["location"],"/app?error=restart")

    def test_cross_site_write(self):
        self.assertEqual(self.client.delete("/reports",headers={"sec-fetch-site":"cross-site"}).status_code,403)

    def test_replacement_matches_confirmed_oldest(self):
        items = [{"id":"old"},{"id":"second"},{"id":"third"}]
        check_replacement(items,"old")
        check_replacement(items[:2],"none")
        for value in ("none","third","wrong"):
            with self.assertRaises(HTTPException) as error:
                check_replacement(items,value)
            self.assertEqual(error.exception.status_code,409)

    @patch("main.analyze_profile", new_callable=AsyncMock)
    @patch("main.read_reports", return_value=[{"id": name} for name in ("new-oldest", "b", "c")])
    def test_changed_slots_rejected_before_provider(self, read, analyze):
        app.dependency_overrides[get_profile] = lambda: {"user_id": "fixture"}
        self.addCleanup(app.dependency_overrides.pop, get_profile)
        response = self.client.post("/analyze",
                                    params={"linkedinUser": "https://linkedin.com/in/example"},
                                    headers={"Expected-Replacement": "outdated"})
        self.assertEqual(response.status_code, 409)
        analyze.assert_not_awaited()
