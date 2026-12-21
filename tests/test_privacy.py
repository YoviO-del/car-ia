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
