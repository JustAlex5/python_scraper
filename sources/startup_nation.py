"""
Source: StartupNationCentral Finder (finder.startupnationcentral.org)
7000+ Israeli startups. The site is a React SPA backed by a REST API.
We reverse-engineer the internal /api/startups endpoint with pagination.

Authentication (pick one in .env):
  - FINDER_TOKEN — Bearer token from browser DevTools (fastest if you already have it)
  - FINDER_EMAIL + FINDER_PASSWORD — log in via POST /api/login (Sanctum-style)
  - Same credentials + FINDER_USE_PLAYWRIGHT_LOGIN=1 — browser login when API is blocked (Cloudflare)
"""
import logging
import os
import time
from typing import Any

import requests

logger = logging.getLogger(__name__)

BASE_URL = "https://finder.startupnationcentral.org"
API_STARTUPS = f"{BASE_URL}/api/startups/search"
LOGIN_URL = f"{BASE_URL}/api/login"
PAGE_SIZE = 20
DEVICE_NAME = "python_scrapper"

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

_LOGIN_SELECTORS = {
    "open": [
        'button:has-text("Sign in")',
        'button:has-text("Log in")',
        'a:has-text("Sign in")',
        'a:has-text("Log in")',
    ],
    "email": ['input[type="email"]', 'input[name="email"]', 'input[autocomplete="email"]'],
    "password": ['input[type="password"]', 'input[name="password"]'],
    "submit": [
        'button[type="submit"]',
        'button:has-text("Sign In")',
        'button:has-text("Sign in")',
    ],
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


def _extract_token(data: Any) -> str:
    """Pull a bearer token from common API response shapes."""
    if isinstance(data, str) and data.strip():
        return data.strip()
    if not isinstance(data, dict):
        return ""
    for key in ("token", "access_token", "accessToken", "jwt", "authToken"):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    for nest in ("data", "result", "auth", "user"):
        nested = data.get(nest)
        if isinstance(nested, dict):
            found = _extract_token(nested)
            if found:
                return found
    return ""


def _first_visible(page, selectors: list[str], timeout_ms: int = 5000):
    """Click or fill the first selector that appears on the page."""
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            loc.wait_for(state="visible", timeout=timeout_ms)
            return loc
        except Exception:
            continue
    return None


def login(
    email: str,
    password: str,
    *,
    session: requests.Session | None = None,
) -> str:
    """
    Obtain a Finder Bearer token using email and password.

    Returns the token string, or raises RuntimeError on failure.
    """
    email = (email or "").strip()
    password = password or ""
    if not email or not password:
        raise ValueError("FINDER_EMAIL and FINDER_PASSWORD are required for login")

    sess = session or requests.Session()
    sess.headers.update(HEADERS)

    body = {"email": email, "password": password, "device_name": DEVICE_NAME}
    logger.info("[startup_nation] Logging in as %s…", email)

    resp = sess.post(LOGIN_URL, json=body, timeout=30)
    if resp.status_code == 403 and "cloudflare" in resp.text.lower():
        raise RuntimeError(
            "Finder blocked the login request (Cloudflare). "
            "Set FINDER_USE_PLAYWRIGHT_LOGIN=1 or provide FINDER_TOKEN from your browser."
        )

    if resp.status_code >= 400:
        detail = resp.text[:300]
        raise RuntimeError(f"Finder login failed ({resp.status_code}): {detail}")

    try:
        data = resp.json()
    except ValueError as exc:
        raise RuntimeError("Finder login returned non-JSON response") from exc

    token = _extract_token(data)
    if not token:
        raise RuntimeError(f"Finder login succeeded but no token in response: {list(data.keys())}")

    logger.info("[startup_nation] Login OK — token acquired")
    return token


def _login_via_playwright(email: str, password: str) -> str:
    """Log in through the Finder UI and capture the Bearer token."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is required for browser login. "
            "Run: pip install playwright && playwright install chromium"
        ) from exc

    email = email.strip()
    captured: dict[str, str] = {"token": ""}

    def on_response(response):
        if captured["token"] or "/api/" not in response.url:
            return
        try:
            if response.status not in (200, 201):
                return
            body = response.json()
            token = _extract_token(body)
            if token:
                captured["token"] = token
        except Exception:
            pass

    logger.info("[startup_nation] Browser login for %s…", email)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=HEADERS["User-Agent"],
            viewport={"width": 1280, "height": 900},
        )
        page = context.new_page()
        page.on("response", on_response)

        page.goto(f"{BASE_URL}/startups/search", timeout=60000, wait_until="domcontentloaded")
        page.wait_for_timeout(2000)

        open_btn = _first_visible(page, _LOGIN_SELECTORS["open"], timeout_ms=8000)
        if open_btn:
            open_btn.click()
            page.wait_for_timeout(1000)

        email_input = _first_visible(page, _LOGIN_SELECTORS["email"])
        password_input = _first_visible(page, _LOGIN_SELECTORS["password"])
        if not email_input or not password_input:
            browser.close()
            raise RuntimeError("Could not find Finder login form fields in the page")

        email_input.fill(email)
        password_input.fill(password)

        submit = _first_visible(page, _LOGIN_SELECTORS["submit"])
        if submit:
            submit.click()
        else:
            password_input.press("Enter")

        page.wait_for_timeout(8000)

        if not captured["token"]:
            storage = page.evaluate(
                """() => {
                    const read = (store) => {
                        const out = {};
                        for (let i = 0; i < store.length; i++) {
                            const k = store.key(i);
                            out[k] = store.getItem(k);
                        }
                        return out;
                    };
                    return { local: read(localStorage), session: read(sessionStorage) };
                }"""
            )
            for bucket in (storage.get("local") or {}, storage.get("session") or {}):
                for key, val in bucket.items():
                    if not val or "token" not in key.lower():
                        continue
                    cleaned = val.strip().strip('"')
                    if len(cleaned) > 20:
                        captured["token"] = cleaned
                        break
                if captured["token"]:
                    break

        browser.close()

    if not captured["token"]:
        raise RuntimeError(
            "Browser login finished but no token was found. "
            "Check credentials, email verification, or set FINDER_TOKEN manually."
        )

    logger.info("[startup_nation] Browser login OK — token acquired")
    return captured["token"]


def resolve_token(
    token: str | None = None,
    email: str | None = None,
    password: str | None = None,
    *,
    use_playwright_login: bool | None = None,
    session: requests.Session | None = None,
) -> str:
    """
    Resolve a Bearer token: explicit token > env > email/password login.
    """
    token = (token or os.getenv("FINDER_TOKEN", "")).strip()
    if token:
        return token

    email = (email or os.getenv("FINDER_EMAIL", "")).strip()
    password = password or os.getenv("FINDER_PASSWORD", "")
    if not email or not password:
        return ""

    if use_playwright_login is None:
        use_playwright_login = os.getenv("FINDER_USE_PLAYWRIGHT_LOGIN", "").lower() in (
            "1",
            "true",
            "yes",
        )

    if use_playwright_login:
        return _login_via_playwright(email, password)

    try:
        return login(email, password, session=session)
    except RuntimeError as exc:
        if "Cloudflare" in str(exc):
            logger.warning("[startup_nation] %s — retrying with Playwright login", exc)
            return _login_via_playwright(email, password)
        raise


def scrape(
    token: str | None = None,
    email: str | None = None,
    password: str | None = None,
    delay: float = 1.0,
    max_pages: int = 500,
    use_playwright_login: bool | None = None,
) -> list[dict]:
    """Scrape StartupNationCentral Finder via its internal REST API."""
    logger.info("[startup_nation] Starting…")

    session = requests.Session()
    session.headers.update(HEADERS)

    try:
        auth_token = resolve_token(
            token=token,
            email=email,
            password=password,
            use_playwright_login=use_playwright_login,
            session=session,
        )
    except (RuntimeError, ValueError) as exc:
        logger.error("[startup_nation] Authentication failed: %s", exc)
        return []

    if auth_token:
        session.headers["Authorization"] = f"Bearer {auth_token}"
    else:
        logger.warning(
            "[startup_nation] No auth configured — results may be capped. "
            "Set FINDER_TOKEN or FINDER_EMAIL + FINDER_PASSWORD in .env"
        )

    companies: list[dict] = []
    skip = 0

    for page_num in range(max_pages):
        try:
            resp = session.post(
                API_STARTUPS,
                json=_make_payload(skip, PAGE_SIZE),
                timeout=30,
            )
            if resp.status_code == 401:
                logger.error(
                    "[startup_nation] Unauthorized (401) — token expired or invalid. "
                    "Re-login or refresh FINDER_TOKEN."
                )
                break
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
