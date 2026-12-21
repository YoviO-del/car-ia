"""Collect only the submitted member's own post text and two profile images."""
import asyncio
from io import BytesIO
from urllib.parse import unquote, urlsplit

import httpx
from PIL import Image, ImageOps


MAX_POSTS = 3
POST_API = "https://api.apify.com/v2/acts/harvestapi~linkedin-profile-posts/run-sync-get-dataset-items"
MAX_IMAGE_BYTES = 3 * 1024 * 1024


def slug(value):
    if not isinstance(value, str):
        return ""
    if value.startswith("https://"):
        try:
            url = urlsplit(value)
        except ValueError:
            return ""
        if url.hostname not in {"linkedin.com", "www.linkedin.com"} or not url.path.startswith("/in/"):
            return ""
        value = url.path[4:]
    value = unquote(value.strip("/")).casefold()
    return value if "/" not in value else ""


def original_posts(items, member):
    result = []
    avatar = None
    if not isinstance(items, list) or not member:
        return result, avatar
    for item in items:
        if not isinstance(item, dict) or item.get("type", "post") != "post":
            continue
        if any(item.get(k) for k in ("error", "isRepost", "isQuote", "isQuotePost", "repostedBy",
                                     "repostedPost", "resharedPost", "quotedPost")):
            continue
        author = item.get("author")
        if not isinstance(author, dict) or author.get("type", "profile") != "profile":
            continue
        if slug(author.get("publicIdentifier") or author.get("linkedinUrl")) != member:
            continue
        avatar = avatar or author.get("avatar")
        text = item.get("content") or item.get("text")
        if isinstance(text, str):
            text = text.strip()[:3000]
            if text and not (text.startswith(("https://", "http://")) and len(text.split()) == 1) and text not in result:
                result.append(text)
        if len(result) == MAX_POSTS:
            break
    return result, avatar


async def fetch_posts(client, key, url, member):
    try:
        response = await client.post(POST_API, headers={"Authorization": f"Bearer {key}"},
            json={"targetUrls": [url], "maxPosts": MAX_POSTS, "includeQuotePosts": False,
                  "includeReposts": False, "scrapeReactions": False, "scrapeComments": False},
            params={"maxItems": MAX_POSTS, "timeout": 50}, timeout=55)
        response.raise_for_status()
        return original_posts(response.json(), member)
    except (httpx.HTTPError, ValueError):
        # A post lookup is optional. Never turn a provider failure into a zero.
        return [], None


def candidates(*pictures):
    urls = []
    for picture in pictures:
        if isinstance(picture, dict):
            sizes = picture.get("sizes")
            options = [picture.get("url")]
            if isinstance(sizes, list):
                options.extend(s.get("url") for s in sizes if isinstance(s, dict))
        else:
            options = [picture]
        for url in options:
            if (isinstance(url, str) and len(url) <= 4096
                    and url.startswith("https://media.licdn.com/dms/image/")
                    and url not in urls):
                urls.append(url)
    return urls[:2]


def decode_image(raw):
    # Only pass decoded pixels. Keep original links and metadata out of model requests.
    with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as image:
        w, h = image.size
        if min(w, h) < 64 or w * h > 8_000_000 or getattr(image, "is_animated", False):
            return None
        image.thumbnail((1600, 1000))
        pixels = ImageOps.exif_transpose(image).convert("RGB")
        pixels.info.clear()
        buf = BytesIO()
        pixels.save(buf, format="JPEG", quality=90)
        return buf.getvalue()


async def fetch_picture(client, urls):
    for url in urls:
        try:
            async with client.stream("GET", url, timeout=6, follow_redirects=False,
                                     headers={"Accept-Encoding": "identity"}) as response:
                if (response.status_code != 200 or response.headers.get("content-encoding", "identity") != "identity"
                        or response.headers.get("content-type", "").split(";")[0].lower()
                        not in {"image/jpeg", "image/png", "image/webp"}):
                    continue
                if int(response.headers.get("content-length", "0")) > MAX_IMAGE_BYTES:
                    continue
                raw = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(raw) + len(chunk) > MAX_IMAGE_BYTES:
                        break
                    raw.extend(chunk)
                else:
                    picture = await asyncio.to_thread(decode_image, raw)
                    if picture:
                        return picture
        except (httpx.HTTPError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            continue
    return None


async def collect(client, key, url, profile):
    member = slug(profile.get("publicIdentifier")) or slug(profile.get("linkedinUrl")) or slug(url)
    results = await asyncio.gather(
        asyncio.wait_for(fetch_posts(client, key, url, member), 57),
        asyncio.wait_for(fetch_picture(client, candidates(profile.get("profilePicture"), profile.get("photo"))), 14),
        asyncio.wait_for(fetch_picture(client, candidates(profile.get("coverPicture"))), 14),
        return_exceptions=True,
    )
    # Discard any similarly named fields from the provider. Only verified inputs are eligible.
    profile.pop("posts", None)
    profile.pop("_review_images", None)
    if isinstance(results[0], tuple):
        posts, avatar = results[0]
        if posts:
            profile["posts"] = posts
        if not isinstance(results[1], bytes) and avatar:
            extra = [u for u in candidates(avatar)
                     if u not in candidates(profile.get("profilePicture"), profile.get("photo"))]
            if extra:
                try:
                    results[1] = await asyncio.wait_for(fetch_picture(client, extra), 10)
                except (TimeoutError, httpx.HTTPError, OSError, ValueError):
                    pass
    images = {k: v for k, v in zip(("headshot", "cover_photo"), results[1:]) if isinstance(v, bytes)}
    if images:
        profile["_review_images"] = images
