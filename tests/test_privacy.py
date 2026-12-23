import os
import unittest
from unittest.mock import patch, AsyncMock

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from database import get_db
from main import app
from models import Profile, ReviewUsage
from SocialLogin.openAuth import linkedin


class PrivacyTests(unittest.TestCase):
    def setUp(self):
        keys={k:Fernet.generate_key().decode() for k in
              ("PROFILE_DATA_KEY", "PROFILE_INDEX_KEY", "SESSION_ENCRYPTION_KEY")}
        values = patch.dict(os.environ, **keys, VERCEL_ENV="production", FIRST_READ_DAILY_LIMIT="10")
        values.start()
        self.addCleanup(values.stop)
        db = create_engine("sqlite://", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})
        for cls in (Profile, ReviewUsage):
            cls.__table__.create(db)
        self.db = db
        self.addCleanup(db.dispose)

        def session():
            with Session(db) as conn:
                yield conn
        app.dependency_overrides[get_db] = session
        self.addCleanup(app.dependency_overrides.pop, get_db)
        app.middleware_stack = None
        self.addCleanup(setattr, app, "middleware_stack", None)
        self.client = TestClient(app,base_url="https://testserver")
        self.addCleanup(self.client.close)

    def login(self, uid):
        with patch.object(linkedin, "authorize_access_token", new=AsyncMock(return_value={})), \
             patch.object(linkedin, "userinfo", new=AsyncMock(return_value={"name":"Example Name","sub":uid})):
            response=self.client.get("/auth/callback/linkedin")
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json()["name"],"Example Name")

    @patch("main.scrape", new_callable=AsyncMock,return_value={"about":"Private evidence"})
    @patch("main.analyzer",new_callable=AsyncMock,return_value={"overall_score":75,"note":"Private result"})
    def test_encrypted_history_and_owner_isolation(self, analyze, scrape):
        self.login("example-owner")
        url="https://www.linkedin.com/in/example-student"
        created=self.client.post("/analyze",json={"linkedinUser":url})
        self.assertEqual(created.status_code,201)
        self.assertEqual(self.client.get("/reports").json(),[created.json()])
        self.assertEqual(self.client.post("/analyze",params={"linkedinUser":url}).status_code,422)
        scrape.assert_awaited_once_with(url)
        with self.db.connect() as conn:
            raw=str(conn.execute(text("SELECT * FROM profile_information")).one())
        self.assertIn("encrypted",raw)
        for marker in ["example-owner","Example Name","Private result",url]:
            self.assertNotIn(marker,raw)
        self.login("other-account")
        self.assertEqual(self.client.get("/reports").json(),[])
        self.assertEqual(self.client.get("/report/"+created.json()["id"]).status_code,404)
        self.login("example-owner")
        self.assertEqual(self.client.get("/reports").json(),[created.json()])
        self.assertEqual(self.client.post("/auth/logout").status_code,200)
        self.assertEqual(self.client.get("/reports").status_code,401)

    def test_mismatched_cookie_key_rejects_session(self):
        self.login("test-session")
        self.assertEqual(self.client.get("/").status_code,200)
        os.environ["SESSION_ENCRYPTION_KEY"]=Fernet.generate_key().decode()
        app.middleware_stack=None
        self.assertEqual(self.client.get("/").status_code,401)

    @patch("main.analyze_profile", new_callable=AsyncMock, return_value={"overall_score":82})
    def test_personal_shortcut_is_explicit_encrypted_and_account_scoped(self, review):
        mine = "https://www.linkedin.com/in/owner"
        other = "https://www.linkedin.com/in/classmate"
        self.assertEqual(self.client.get("/dashboard").status_code, 401)
        self.assertEqual(self.client.delete("/profile-link").status_code, 401)
        self.login("first")
        def submit(url, remember=False):
            return self.client.post("/analyze", json={"linkedinUser":url, "save_as_mine":remember})
        def dashboard():
            return self.client.get("/dashboard").json()
        self.assertEqual(submit(other).status_code, 201)
        self.assertIsNone(dashboard()["my_profile_url"])
        self.assertEqual(submit(mine, True).status_code, 201)
        self.assertEqual(submit(other).status_code, 201)
        self.assertEqual(dashboard()["my_profile_url"], mine)
        self.assertEqual(len(dashboard()["reports"]), 3)
        self.client.post("/auth/logout")
        self.login("second")
        self.assertIsNone(dashboard()["my_profile_url"])
        self.assertEqual(dashboard()["reports"], [])
        self.client.delete("/profile-link")
        self.login("first")
        self.assertEqual(dashboard()["my_profile_url"], mine)
        self.client.delete("/reports")
        self.assertEqual(dashboard()["my_profile_url"], mine)
        with self.db.connect() as conn:
            self.assertNotIn(mine, str(conn.execute(text("SELECT * FROM profile_information")).all()))
        self.assertEqual(self.client.delete("/profile-link").status_code, 204)
        self.assertIsNone(dashboard()["my_profile_url"])
        self.assertEqual(review.await_count, 3)

    @patch("main.analyze_profile", new_callable=AsyncMock, return_value={"overall_score":80})
    def test_link_change_requires_success_and_preserves_reports(self, review):
        self.login("first")
        data={"linkedinUser":"https://www.linkedin.com/in/first","save_as_mine":True}
        saved=self.client.post("/analyze",json=data)
        self.assertEqual(saved.status_code,201)
        data["linkedinUser"]="https://www.linkedin.com/in/changed"
        self.assertEqual(self.client.post("/analyze",json=data,headers={"Expected-Replacement":"bad"}).status_code,409)
        review.assert_awaited_once()
        review.side_effect=ValueError("provider error")
        with self.assertRaises(ValueError):
            self.client.post("/analyze",json=data)
        self.assertEqual(self.client.get("/dashboard").json()["my_profile_url"],saved.json()["profile_url"])
        review.side_effect=None
        self.assertEqual(self.client.post("/analyze",json=data).status_code,201)
        self.assertEqual(self.client.get("/dashboard").json()["my_profile_url"],data["linkedinUser"])
        self.assertEqual(self.client.delete("/profile-link",headers={"sec-fetch-site":"cross-site"}).status_code,403)
        self.assertEqual(self.client.delete("/profile-link").status_code,204)
        self.assertEqual(len(self.client.get("/reports").json()),2)

    @patch("main.analyze_profile",new_callable=AsyncMock)
    def test_sample_requires_only_a_session_check(self, review):
        self.login("student")
        with patch("main.read_dashboard",side_effect=AssertionError("private data requested")), \
             patch("main.read_reports",side_effect=AssertionError("history requested")):
            self.assertEqual(self.client.get("/app/sample").status_code,200)
            self.assertEqual(self.client.get("/").json()["user_id"],"student")
            self.client.post("/auth/logout")
            self.assertEqual(self.client.get("/app/sample").status_code,200)
            self.assertEqual(self.client.get("/").status_code,401)
        review.assert_not_awaited()
