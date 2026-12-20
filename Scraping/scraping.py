import os

import httpx
from fastapi import HTTPException


async def scrape(url: str) -> dict:
    key = os.getenv("API_KEY")
    if not key:
        raise HTTPException(503, "Apify is not configured")
    async with httpx.AsyncClient(timeout=150) as client:
        response = await client.post(
            "https://api.apify.com/v2/acts/harvestapi~linkedin-profile-scraper/run-sync-get-dataset-items",
            headers={"Authorization": f"Bearer {key}"},
            json={"queries": [url], "profileScraperMode": "Profile details no email ($4 per 1k)"},
        )
        response.raise_for_status()
        rows = response.json()
    if not rows:
        raise HTTPException(404, "LinkedIn profile not found")
    if len(rows) != 1 or rows[0].get("error") or not rows[0].get("firstName"):
        raise HTTPException(502, "Unexpected profile response")
    return rows[0]
