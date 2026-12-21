import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from database import database_url
from hosting import check_live_settings, sample_site
from main import analyze_profile
from models import ReviewUsage
from storage import reserve_review


class HostingTests(unittest.TestCase):
    def test_public_preview_has_no_authenticated_routes(self):
        with TestClient(sample_site()) as client:
            for path in ["/", "/app", "/app/sample"]:
                page = client.get(path)
                self.assertEqual(page.status_code, 200)
                self.assertNotIn("www-authenticate", page.headers)
                self.assertIn("data-preview", page.text)
                self.assertIn("First Read", page.text)
            self.assertEqual(client.get("/first-read/app.js").status_code, 200)
            self.assertEqual(client.get("/reports").status_code, 404)
            self.assertEqual(client.post("/analyze").status_code, 404)
            self.assertEqual(client.get("/auth/login/linkedin").url.path, "/app/sample")

    def test_live_configuration(self):
        env = {k: "placeholder" for k in ["SESSION_SECRET_KEY", "SESSION_ENCRYPTION_KEY",
               "PROFILE_INDEX_KEY", "PROFILE_DATA_KEY", "LINKEDIN_CLIENT_ID",
               "LINKEDIN_CLIENT_SECRET", "API_KEY", "OPENAI_API_KEY"]}
        env.update(CARIA_CALLBACK_URL="https://example.org/auth/callback/linkedin",
                   DATABASE_URL="postgresql://example.org/test")
        check_live_settings(env)
        self.assertEqual(database_url(env["DATABASE_URL"]).drivername, "postgresql+psycopg")
        for bad in [{"API_KEY": ""}, {"PROFILE_DATA_KEY": ""}, {"MY_SQL_URL": "mysql+pymysql://localhost/test"},
                    {"CARIA_CALLBACK_URL": "http://example.org/auth/callback/linkedin"}]:
            with self.assertRaises(RuntimeError):
                check_live_settings({**env, **bad})

    def test_limit_across_concurrent_connections(self):
        with tempfile.TemporaryDirectory() as folder:
            db = create_engine("sqlite:///" + str(Path(folder) / "quota.sqlite"))
            try:
                ReviewUsage.__table__.create(db)

                def request(_):
                    with Session(db) as session:
                        try:
                            reserve_review(session, 10)
                            return 200
                        except HTTPException as exc:
                            return exc.status_code

                with ThreadPoolExecutor(max_workers=5) as workers:
                    statuses = list(workers.map(request, range(18)))
                self.assertEqual(statuses.count(200), 10)
                self.assertEqual(statuses.count(429), 8)
                with Session(db) as session:
                    self.assertEqual(session.scalar(select(ReviewUsage.attempts)), 10)
            finally:
                db.dispose()


class LimitTests(unittest.IsolatedAsyncioTestCase):
    @patch.dict(os.environ, FIRST_READ_DAILY_LIMIT="0")
    @patch("main.scrape", new_callable=AsyncMock)
    async def test_exhausted_quota_skips_paid_provider(self, scrape):
        db = create_engine("sqlite://", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})
        self.addCleanup(db.dispose)
        ReviewUsage.__table__.create(db)
        with Session(db) as session, self.assertRaises(HTTPException) as caught:
            await analyze_profile("https://www.linkedin.com/in/example", session)
        self.assertEqual(caught.exception.status_code, 429)
        scrape.assert_not_awaited()
