import httpx
from urllib.parse import parse_qs, urlsplit
import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from database import engine, get_db
from main import app
from SocialLogin.openAuth import linkedin

URL = "https://www.linkedin.com/in/example-student"
QUERY = {"linkedinUser": URL}


class BackendTests(unittest.TestCase):
    def setUp(self):
        if engine.dialect.name != "mysql" or engine.url.host not in ("localhost", "127.0.0.1"):
            self.skipTest("Requires local MySQL")
        conn = engine.connect()
        self.addCleanup(conn.close)
        # A temporary table shadows the real table only on this connection.
        ddl = conn.exec_driver_sql("SHOW CREATE TABLE profile_information").one()[1]
        conn.exec_driver_sql(ddl.replace("CREATE TABLE", "CREATE TEMPORARY TABLE", 1))
        conn.commit()

        def cleanup():
            conn.rollback()
            conn.exec_driver_sql("DROP TEMPORARY TABLE profile_information")
            conn.commit()

        self.addCleanup(cleanup)

        def test_db():
            with Session(conn) as db:
                yield db

        app.dependency_overrides[get_db] = test_db
        self.addCleanup(app.dependency_overrides.pop, get_db)
        self.a = TestClient(app, base_url="https://testserver")
        self.b = TestClient(app, base_url="https://testserver")
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)
        self.uid = str(uuid4())

    def login(self, client, uid, name="Student"):
        with (
            patch.object(linkedin, "authorize_access_token", new=AsyncMock(return_value={"access_token": "demo"})),
            patch.object(linkedin, "userinfo", new=AsyncMock(return_value={"sub": uid, "name": name})),
        ):
            self.assertEqual(client.get("/auth/callback/linkedin").json()["user_id"], uid)

    def test_linkedin_exchange(self):
        # Exercise Authlib's real redirect, session checks and token serialization.
        def provider(request):
            if request.url.path == "/token":
                form = parse_qs(request.content.decode())
                self.assertNotIn("code_verifier", form)
                self.assertEqual(form["grant_type"], ["authorization_code"])
                self.assertEqual(form["client_secret"], ["test-secret"])
                self.assertEqual(form["client_id"], ["test-id"])
                self.assertEqual(form["redirect_uri"], ["https://testserver/auth/callback/linkedin"])
                return httpx.Response(200, json={"access_token": "demo", "token_type": "Bearer", "id_token": "unused"})
            self.assertEqual(request.url.path, "/v2/userinfo")
            self.assertEqual(request.headers["authorization"], "Bearer demo")
            return httpx.Response(200, json={"sub": self.uid, "name": "Test"})

        metadata = {"authorization_endpoint": "https://example.org/authorize",
                    "userinfo_endpoint": "https://api.linkedin.com/v2/userinfo",
                    "token_endpoint": "https://example.org/token", "_loaded_at": 1}
        with (
            patch.object(linkedin, "client_id", "test-id"),
            patch.object(linkedin, "client_secret", "test-secret"),
            patch.object(linkedin, "server_metadata", metadata),
            patch.dict(linkedin.client_kwargs, transport=httpx.MockTransport(provider)),
            patch.dict("os.environ", CARIA_CALLBACK_URL=""),
        ):
            self.assertEqual(self.a.get("/auth/start").status_code, 200)
            self.assertEqual(self.b.get("/auth/ready").status_code, 401)
            start = self.a.get("/auth/login/linkedin", follow_redirects=False)
            # A second login in a different tab must not invalidate the first.
            self.a.get("/auth/login/linkedin", follow_redirects=False)
            params = parse_qs(urlsplit(start.headers["location"]).query)
            self.assertNotIn("code_challenge", params)
            self.assertEqual(params["scope"], ["openid profile"])
            state = params["state"][0]
            other = self.b.get("/auth/callback/linkedin", params={"code": "test", "state": state})
            self.assertEqual(other.status_code, 401)
            result = self.a.get("/auth/callback/linkedin", params={"code": "test", "state": state})
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(self.a.get("/").json()["user_id"], self.uid)
            replay = self.a.get("/auth/callback/linkedin", params={"code": "test", "state": state})
            self.assertEqual(replay.status_code, 401)

    def test_access(self):
        for method, path in [("GET", "/"), ("GET", "/reports"), ("GET", "/report/x"),
                             ("POST", "/analyze"), ("PUT", "/update-report/x"),
                             ("DELETE", "/report/x"), ("DELETE", "/reports")]:
            self.assertEqual(self.a.request(method, path).status_code, 401)
        self.assertEqual(self.a.get("/auth/callback/linkedin?code=invalid&state=invalid").status_code, 401)
        self.login(self.a, self.uid)
        self.assertEqual(self.a.post("/analyze", params={"linkedinUser": "https://example.org"}).status_code, 422)
        self.a.post("/auth/logout")
        self.assertEqual(self.a.get("/reports").status_code, 401)

    @patch("main.scrape", return_value={"firstName": "Test"})
    @patch("main.analyzer")
    def test_reports(self, analyze, scrape):
        self.login(self.a, self.uid)
        self.login(self.b, str(uuid4()))
        self.assertEqual(self.a.get("/reports").json(), [])
        items = []
        for score in range(4):
            analyze.return_value = {"overall_score": score, "sections": {"posts": {"score": None}}}
            response = self.a.post("/analyze", params=QUERY)
            self.assertEqual(response.status_code, 201)
            items.append(response.json())
        self.assertEqual(len({x["id"] for x in items}), 4)
        self.login(self.a, self.uid, "Updated")
        self.assertEqual(self.a.get("/reports").json(), items[1:])
        self.assertEqual(self.b.get("/reports").json(), [])
        rid = items[1]["id"]
        path = "/report/" + rid
        update = "/update-report/" + rid
        self.assertEqual(self.b.get(path).status_code, 404)
        self.assertEqual(self.b.delete(path).status_code, 404)
        self.assertEqual(self.b.put(update).status_code, 404)
        self.assertEqual(scrape.await_count, 4)
        analyze.side_effect = ValueError("provider failure")
        self.assertEqual(self.a.put(update).status_code, 502)
        self.assertEqual(self.a.get(path).json(), items[1])
        analyze.side_effect = None
        analyze.return_value = {"overall_score": 95}
        changed = self.a.put(update).json()
        self.assertEqual(changed["id"], rid)
        self.assertEqual(self.a.get(path).json()["report"]["overall_score"], 95)
        self.assertEqual(self.a.delete(path).status_code, 204)
        self.assertEqual(len(self.a.get("/reports").json()), 2)
        self.assertEqual(self.a.delete("/reports").status_code, 204)
        self.assertEqual(self.a.get("/reports").json(), [])
        self.login(self.a, self.uid, None)
        self.assertEqual(self.a.get("/").json()["name"], "Updated")

    def test_no_row(self):
        from auth_dependencies import get_profile
        app.dependency_overrides[get_profile] = lambda: {"user_id": self.uid}
        self.addCleanup(app.dependency_overrides.pop, get_profile)
        self.assertEqual(self.a.get("/reports").json(), [])
