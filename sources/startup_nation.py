"""
Source: StartupNationCentral Finder (finder.startupnationcentral.org)
7000+ Israeli startups. The site is a React SPA backed by a REST API.
We reverse-engineer the internal /api/startups endpoint with pagination.

Rate-limiting: ~1 req/sec is safe. Requires free signup for full results
(the scraper sends requests without auth first; set FINDER_TOKEN in .env
to get unlimited results).
"""
import logging
import os
import time
import requests

logger = logging.getLogger(__name__)

BASE_URL = "https://finder.startupnationcentral.org"
API_STARTUPS = f"{BASE_URL}/api/startups/search"
PAGE_SIZE = 20

HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Origin": BASE_URL,
    "Referer": f"{BASE_URL}/startups/search",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
}


def _make_payload(skip: int, limit: int) -> dict:
    return {
        "filters": {
            "nationality": ["Israel"],
            "status": ["Active"],
        },
        "skip": skip,
        "limit": limit,
        "sortField": "score",
        "sortOrder": "desc",
    }


def _normalize(item: dict) -> dict:
    tags = [t.get("name", "") for t in (item.get("tags") or [])]
    investors = [i.get("name", "") for i in (item.get("investors") or [])]
    return {
        "name": item.get("name", ""),
        "description": item.get("oneLiner", "") or item.get("description", ""),
        "website": item.get("websiteUrl", ""),
        "linkedin_id": item.get("linkedinId", ""),
        "crunchbase_id": item.get("crunchbaseId", ""),
        "finder_id": item.get("slug", "") or item.get("id", ""),
        "category": ", ".join(tags[:3]),
        "city": item.get("city", ""),
        "country": item.get("country", "Israel"),
        "founded_year": item.get("foundedYear", ""),
        "funding_stage": item.get("lastFundingType", ""),
        "total_funding_usd": item.get("totalFundingAmount", ""),
        "employees": item.get("numEmployees", ""),
        "investors": "; ".join(investors[:10]),
        "source": "startup_nation_central",
    }


def scrape(token: str | None = None, delay: float = 1.0, max_pages: int = 500) -> list[dict]:
    """Scrape StartupNationCentral Finder via its internal REST API."""
    logger.info("[startup_nation] Starting…")

    token = token or os.getenv("FINDER_TOKEN", "")
    session = requests.Session()
    session.headers.update(HEADERS)
    if token:
        session.headers["Authorization"] = f"Bearer {token}"

    companies: list[dict] = []
    skip = 0

    for page_num in range(max_pages):
        try:
            resp = session.post(
                API_STARTUPS,
                json=_make_payload(skip, PAGE_SIZE),
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            logger.warning("[startup_nation] Page %d failed: %s", page_num, exc)
            time.sleep(5)
            continue

        items = data.get("startups") or data.get("results") or data.get("data") or []
        if not items:
            logger.info("[startup_nation] No more results at skip=%d", skip)
            break

        for item in items:
            companies.append(_normalize(item))

        total = data.get("total") or data.get("count") or 0
        logger.info(
            "[startup_nation] Page %d — got %d, total so far %d / %s",
            page_num + 1,
            len(items),
            len(companies),
            total or "?",
        )

        if total and len(companies) >= total:
            break

        skip += PAGE_SIZE
        time.sleep(delay)

    logger.info("[startup_nation] Done — %d companies", len(companies))
    return companies
