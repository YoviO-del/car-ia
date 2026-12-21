import os

import httpx
from fastapi import HTTPException
from Scraping.evidence import collect


async def scrape(url: str) -> dict:
    key = os.getenv("API_KEY")
    if not key:
        raise HTTPException(503, "Apify is not configured")
    async with httpx.AsyncClient(timeout=95) as client:
        response = await client.post(
            "https://api.apify.com/v2/acts/harvestapi~linkedin-profile-scraper/run-sync-get-dataset-items",
            headers={"Authorization": f"Bearer {key}"},
            params={"maxItems": 1, "timeout": 90},
            json={"queries": [url], "profileScraperMode": "Profile details no email ($4 per 1k)"},
        )
        response.raise_for_status()
        rows = response.json()
        if not rows or (isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict)
                        and str(rows[0].get("error", "")).lower() == "profile not found"):
            partial = {}
            await collect(client, key, url, partial)
            if partial:
                return partial
            raise HTTPException(404, "No public profile or original posts were available. Check the profile link and visibility.")
        if (not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict)
                or rows[0].get("error") or not rows[0].get("firstName")):
            raise HTTPException(502, "Unexpected profile response")
        await collect(client, key, url, rows[0])
        return rows[0]
