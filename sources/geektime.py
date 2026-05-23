"""
Source: Geektime Insider (insider.geektime.co.il)
Israeli high-tech companies directory (focus on hiring companies).
The site is a Vue.js SPA — we intercept the XHR call to its API backend.
"""
import logging
import time
import requests

logger = logging.getLogger(__name__)

# Geektime Insider internal API (discovered by network inspection)
API_URL = "https://insider.geektime.co.il/api/companies"

HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://insider.geektime.co.il",
    "Referer": "https://insider.geektime.co.il/companies/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
}


def _normalize(item: dict) -> dict:
    return {
        "name": item.get("name", "") or item.get("title", ""),
        "description": item.get("description", "") or item.get("about", ""),
        "website": item.get("website", "") or item.get("url", ""),
        "linkedin_id": item.get("linkedin", "") or item.get("linkedinId", ""),
        "city": item.get("city", "") or item.get("location", ""),
        "category": item.get("category", "") or item.get("industry", ""),
        "employees": item.get("employees", "") or item.get("size", ""),
        "open_jobs": item.get("jobs", 0),
        "source": "geektime_insider",
    }


def _scrape_via_api(session: requests.Session, delay: float) -> list[dict]:
    """Try to fetch companies from the Geektime Insider JSON API."""
    companies: list[dict] = []
    page = 1
    while True:
        try:
            resp = session.get(
                API_URL,
                params={"page": page, "per_page": 100},
                timeout=20,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            logger.warning("[geektime] API request failed (page %d): %s", page, exc)
            break

        items = data if isinstance(data, list) else (
            data.get("companies") or data.get("results") or data.get("data") or []
        )
        if not items:
            break

        for item in items:
            companies.append(_normalize(item))

        logger.info("[geektime] Page %d — %d companies (total %d)", page, len(items), len(companies))

        # If server returned fewer than requested, we're done
        if len(items) < 100:
            break
        page += 1
        time.sleep(delay)

    return companies


def _scrape_via_playwright(delay: float) -> list[dict]:
    """Fallback: use Playwright to intercept the XHR and capture company data."""
    logger.info("[geektime] Falling back to Playwright interception…")
    companies: list[dict] = []

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        logger.error("[geektime] playwright not installed.")
        return []

    captured: list[dict] = []

    def handle_response(response):
        if "api" in response.url and response.status == 200:
            try:
                body = response.json()
                items = body if isinstance(body, list) else (
                    body.get("companies") or body.get("results") or []
                )
                if items:
                    captured.extend(items)
            except Exception:
                pass

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page()
        page.on("response", handle_response)
        page.goto("https://insider.geektime.co.il/companies/", timeout=30000)
        page.wait_for_load_state("networkidle", timeout=15000)
        time.sleep(3)
        # Scroll to trigger lazy-load
        for _ in range(10):
            page.keyboard.press("End")
            time.sleep(1)
        browser.close()

    for item in captured:
        companies.append(_normalize(item))
    return companies


def scrape(delay: float = 0.5) -> list[dict]:
    """Scrape Geektime Insider company list."""
    logger.info("[geektime] Starting…")
    session = requests.Session()
    session.headers.update(HEADERS)

    companies = _scrape_via_api(session, delay)

    if not companies:
        companies = _scrape_via_playwright(delay)

    logger.info("[geektime] Done — %d companies", len(companies))
    return companies
