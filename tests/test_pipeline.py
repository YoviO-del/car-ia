import os
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException

from AIAnalysis.langchainapplication import Analysis, Sections, analyzer
from Scraping.scraping import scrape


class PipelineTests(unittest.IsolatedAsyncioTestCase):
    @patch.dict(os.environ, API_KEY="test")
    async def test_scrape(self):
        url = "https://www.linkedin.com/in/test"
        row = {"firstName": "Student", "about": "Engineer"}
        with patch.object(httpx.AsyncClient, "post", new_callable=AsyncMock) as post:
            req = httpx.Request("POST", "https://example.org")
            post.return_value = httpx.Response(200, json=[row], request=req)
            self.assertEqual(await scrape(url), row)
            self.assertEqual(post.await_args.kwargs["json"]["queries"], [url])
            post.return_value = httpx.Response(200, json=[], request=req)
            with self.assertRaises(HTTPException) as error:
                await scrape(url)
            self.assertEqual(error.exception.status_code, 404)

    @patch.dict(os.environ, OPENAI_API_KEY="test")
    @patch("AIAnalysis.langchainapplication.ChatOpenAI")
    async def test_scoring(self, model):
        sections = {k: {"score": 8, "reasoning": "Good"} for k in Sections.model_fields}
        output = Analysis(overall_score=80, sections=sections, priority_improvements=["Add metrics"])
        call = AsyncMock(return_value=output)
        model.return_value.with_structured_output.return_value.ainvoke = call
        result = await analyzer({"about": "Engineer", "email": "private@example.org"})
        self.assertNotIn("private@example.org", str(call.await_args))
        self.assertEqual(result["sections"]["about"]["score"], 8)
        for key in ("headshot", "cover_photo", "posts"):
            self.assertIsNone(result["sections"][key]["score"])
            self.assertFalse(result["sections"][key]["evaluated"])
