"""
Template for your own data source.

Copy this file to sources/my_source.py, adjust _parse_item(), set your URL
in .env (CUSTOM_SOURCE_JSON_URL), and register the module in main.py SOURCE_MAP.

Expected JSON shapes (any one):
  - list of company objects
  - {"companies": [...]} or {"data": [...]}
"""
from __future__ import annotations

import logging
import os

import requests

logger = logging.getLogger(__name__)

DEFAULT_URL = "https://example.com/api/companies.json"


def _parse_item(item: dict) -> dict:
    """Map your API/JSON fields to the scraper record schema."""
    return {
        "name": item.get("name", "") or item.get("company", ""),
        "description": item.get("description", ""),
        "website": item.get("website", "") or item.get("url", ""),
        "linkedin_id": item.get("linkedin_id", "") or item.get("linkedin", ""),
        "crunchbase_id": item.get("crunchbase_id", "") or item.get("crunchbase", ""),
        "category": item.get("category", "") or item.get("sector", ""),
        "city": item.get("city", ""),
        "source": "custom_example",
    }


def _extract_items(payload) -> list[dict]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("companies", "data", "items", "results"):
            if isinstance(payload.get(key), list):
                return payload[key]
    return []


def scrape(url: str | None = None, session: requests.Session | None = None) -> list[dict]:
    """
    Fetch JSON from CUSTOM_SOURCE_JSON_URL (or passed url) and return company records.

    session is optional (used by tests to inject a mocked session).
    """
    url = url or os.getenv("CUSTOM_SOURCE_JSON_URL", DEFAULT_URL)
    logger.info("[custom_example] Fetching %s", url)

    http = session or requests.Session()
    if session is None:
        http.headers.update({"User-Agent": "israel-tech-scraper/1.0"})

    resp = http.get(url, timeout=60)
    resp.raise_for_status()
    items = _extract_items(resp.json())

    companies = []
    for item in items:
        if not isinstance(item, dict):
            continue
        record = _parse_item(item)
        if record.get("name"):
            companies.append(record)

    logger.info("[custom_example] Done — %d companies", len(companies))
    return companies
