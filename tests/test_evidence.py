import json
import os
import unittest
from io import BytesIO
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException
from PIL import Image

from AIAnalysis.langchainapplication import Analysis, Sections, analyzer
from Scraping.evidence import MAX_IMAGE_BYTES, candidates, original_posts
from Scraping.scraping import scrape


URL = "https://www.linkedin.com/in/student/"
CDN = "https://media.licdn.com/dms/image/"
PHOTO = CDN + "portrait?sig=example"
BANNER = CDN + "cover?sig=example"
AUTHOR = {"type": "profile", "linkedinUrl": URL + "?ref=mobile"}
POST = {"type": "post", "content": "I built the club website.", "author": AUTHOR}


def picture(width, height):
    buf = BytesIO()
    Image.new("RGB", (width, height), "blue").save(buf, "PNG")
    return httpx.Response(200, content=buf.getvalue(), headers={"Content-Type": "image/png"})


def fake_model(model):
    results = {key: {"score": 8, "reasoning": "Observation."} for key in Sections.model_fields}
    call = AsyncMock(return_value=Analysis(sections=results, priority_improvements=[]))
    model.return_value.with_structured_output.return_value.ainvoke = call
    return call


@patch.dict(os.environ, API_KEY="test", OPENAI_API_KEY="test")
class EvidenceTests(unittest.IsolatedAsyncioTestCase):
    async def retrieve(self, profile, posts, images):
        seen = []

        def respond(request):
            seen.append(str(request.url))
            if request.url.host == "api.apify.com":
                self.assertEqual(request.headers["authorization"], "Bearer test")
                body = json.loads(request.content)
                if "targetUrls" in body:
                    self.assertEqual(body["targetUrls"], [URL])
                    self.assertEqual(body["maxPosts"], 3)
                    for opt in ("includeReposts", "includeQuotePosts", "scrapeReactions", "scrapeComments"):
                        self.assertIs(body[opt], False)
                    return posts if isinstance(posts, httpx.Response) else httpx.Response(201, json=posts)
                self.assertEqual(body["queries"], [URL])
                return httpx.Response(201, json=[profile])
            self.assertNotIn("authorization", request.headers)
            return images[str(request.url)]

        client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        with patch("Scraping.scraping.httpx.AsyncClient", return_value=client):
            row = await scrape(URL)
        self.assertEqual(len(seen), 2 + len(images))
        return row

    @patch("AIAnalysis.langchainapplication.review_model")
    async def test_images_and_text_reach_the_correct_sections(self, model):
        call = fake_model(model)
        row = await self.retrieve(
            {"firstName": "Student", "profilePicture": {"url": PHOTO},
             "coverPicture": {"sizes": [{"url": BANNER}]}, "education": [{"degree": "BS", "logo": PHOTO}]},
            [POST, POST], {PHOTO: picture(300, 300), BANNER: picture(1200, 300)})
        report = await analyzer(row)
        self.assertEqual(report["post_count"], 1)
        for key in ("headshot", "cover_photo", "posts"):
            self.assertEqual(report["sections"][key]["score"], 8)
        blocks = call.await_args.args[0][1][1]
        self.assertEqual([block["type"] for block in blocks], ["text", "text", "image_url", "text", "image_url"])
        self.assertTrue(blocks[1]["text"].endswith("headshot"))
        self.assertTrue(blocks[3]["text"].endswith("cover_photo"))
        self.assertNotIn(CDN, str(blocks))
        self.assertIn(POST["content"], blocks[0]["text"])
        self.assertNotIn("data:image", json.dumps(report))
        self.assertNotIn(POST["content"], json.dumps(report))

    @patch("AIAnalysis.langchainapplication.review_model")
    async def test_expired_links_redirects_and_post_outage_do_not_cost_points(self, model):
        call = fake_model(model)
        row = await self.retrieve(
            {"firstName": "Student", "about": "Developer", "profilePicture": PHOTO,
             "coverPicture": BANNER, "posts": [POST], "_review_images": {"headshot": "pretend"}},
            httpx.Response(503), {PHOTO: httpx.Response(403), BANNER: httpx.Response(302, headers={"Location":"https://example.org"})})
        report = await analyzer(row)
        self.assertEqual(report["overall_score"], 80)
        self.assertEqual(report["post_count"], 0)
        for k in ("headshot", "cover_photo", "posts"):
            self.assertIsNone(report["sections"][k]["score"])
        self.assertNotIn(CDN, str(call.await_args))

    async def test_invalid_image_data_and_size_are_rejected(self):
        row = await self.retrieve(
            {"firstName": "Student", "profilePicture": PHOTO, "coverPicture": BANNER}, [],
            {PHOTO: httpx.Response(200, content=b"invalid", headers={"Content-Type":"image/jpeg"}),
             BANNER: httpx.Response(200, headers={"Content-Type":"image/png", "Content-Length":str(MAX_IMAGE_BYTES+1)})})
        self.assertNotIn("_review_images", row)
        self.assertEqual(candidates("http://media.licdn.com/dms/image/test", "https://other.test/test",
                                    "https://media.licdn.com.example.org/dms/image/p", "https://media.licdn.com@other.test/dms/image/p"), [])

    async def test_a_broken_photo_does_not_hide_the_cover(self):
        row = await self.retrieve(
            {"firstName": "Student", "profilePicture": PHOTO, "coverPicture": BANNER},
            [], {PHOTO: httpx.Response(404), BANNER: picture(800, 200)})
        self.assertEqual(set(row["_review_images"]), {"cover_photo"})

    async def test_missing_profile_can_use_verified_post_and_its_author_photo(self):
        row = await self.retrieve({"error": "Profile not found"},
            [{**POST, "author": {**AUTHOR, "avatar": {"url": PHOTO}}}], {PHOTO: picture(200, 200)})
        self.assertEqual(row["posts"], [POST["content"]])
        self.assertIn("headshot", row["_review_images"])

    async def test_empty_result_has_no_made_up_report(self):
        with self.assertRaises(HTTPException) as err:
            await self.retrieve({"error": "Profile not found"}, [], {})
        self.assertEqual(err.exception.status_code, 404)

    def test_skip_unrelated_authors_shares_replies_and_metadata(self):
        items = [
            {**POST, "author": {"publicIdentifier":"another", "avatar":PHOTO}},
            {**POST, "isRepost":True}, {**POST, "quotedPost":{"content":"repost"}},
            {**POST, "type":"comment"}, {**POST, "content":"https://example.org"},
            {**POST, "author":None}, {"type":"post", "author":AUTHOR, "likes":53},
        ]
        self.assertEqual(original_posts(items, "student"), ([], None))
        texts, _ = original_posts([{**POST, "content": str(n)} for n in range(8)], "student")
        self.assertEqual(texts, ["0", "1", "2"])
