"""
Source: mluggy/techmap (GitHub)
~1000 Israeli tech companies registered in the Israeli Companies Registrar.
Each company has: name, description, website, LinkedIn, Crunchbase, IVC ID, address, category.

Strategy (in order):
  1. Download repo ZIP (github.com/.../archive/main.zip) — no API rate limit
  2. Git Trees API (needs GITHUB_TOKEN for reliable access)
"""
import io
import json
import logging
import os
import time
import zipfile

import requests

logger = logging.getLogger(__name__)

ZIP_URL = "https://github.com/mluggy/techmap/archive/refs/heads/main.zip"
TREE_URL = "https://api.github.com/repos/mluggy/techmap/git/trees/main?recursive=1"
RAW_BASE = "https://raw.githubusercontent.com/mluggy/techmap/main"

CATEGORY_MAP = {
    1: "Advertising & Marketing", 2: "AgriTech", 3: "AR/VR",
    4: "Automotive", 5: "BioTech & Life Sciences", 6: "Blockchain & Crypto",
    7: "CleanTech & Sustainability", 8: "Cloud & Infrastructure",
    9: "Construction Tech", 10: "Cybersecurity", 11: "Data & Analytics",
    12: "Defense & HLS", 13: "E-Commerce", 14: "EdTech",
    15: "Enterprise Software", 16: "FinTech", 17: "FoodTech & Retail",
    18: "Gaming", 19: "HealthTech & MedTech", 20: "HR Tech",
    21: "InsurTech", 22: "IoT & Hardware", 23: "Legal Tech",
    24: "Logistics & Supply Chain", 25: "Media & Entertainment",
    26: "Mobile", 27: "Real Estate Tech", 28: "Robotics & Automation",
    29: "SaaS", 30: "Semiconductors & Hardware", 31: "Travel & Hospitality",
    32: "Other",
}
SIZE_MAP = {"xs": "1-10", "s": "11-50", "m": "51-200", "l": "201-500", "xl": "500+"}


def _parse_company(data: dict, company_id: str) -> dict:
    addresses = data.get("addresses") or []
    city = addresses[0].get("city", "") if addresses else ""
    return {
        "name": data.get("name", ""),
        "description": data.get("description", ""),
        "website": data.get("websiteUrl", ""),
        "linkedin_id": data.get("linkedinId", ""),
        "crunchbase_id": data.get("crunchbaseId", ""),
        "ivc_id": data.get("ivcId", ""),
        "finder_id": data.get("finderId", ""),
        "category": CATEGORY_MAP.get(data.get("categoryId", 32), "Other"),
        "size": SIZE_MAP.get(data.get("size", ""), ""),
        "city": city,
        "lat": addresses[0].get("lat") if addresses else None,
        "lon": addresses[0].get("lon") if addresses else None,
        "is_multinational": data.get("isMultinational", False),
        "is_active": data.get("isActive", True),
        "company_reg_id": company_id,
        "source": "techmap_github",
    }


def _scrape_via_zip(session: requests.Session) -> list[dict]:
    """Download the repo ZIP and parse all company JSONs from it."""
    logger.info("[techmap_github] Downloading repo ZIP…")
    resp = session.get(ZIP_URL, timeout=120, stream=True)
    resp.raise_for_status()

    content = b""
    for chunk in resp.iter_content(chunk_size=65536):
        content += chunk
    logger.info("[techmap_github] ZIP downloaded (%d bytes)", len(content))

    companies = []
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        for name in zf.namelist():
            # files are at techmap-main/companies/XXXXXXXX.json
            if "/companies/" in name and name.endswith(".json"):
                company_id = name.split("/")[-1].replace(".json", "")
                try:
                    with zf.open(name) as f:
                        data = json.load(f)
                    companies.append(_parse_company(data, company_id))
                except Exception as exc:
                    logger.warning("[techmap_github] Parse error %s: %s", name, exc)

    logger.info("[techmap_github] ZIP extracted — %d companies", len(companies))
    return companies


def _scrape_via_api(session: requests.Session, token: str) -> list[dict]:
    """Fallback: use Git Trees API (requires GITHUB_TOKEN to avoid rate limit)."""
    headers = {"Accept": "application/vnd.github.v3+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    resp = session.get(TREE_URL, headers=headers, timeout=30)
    resp.raise_for_status()
    tree = resp.json().get("tree", [])
    paths = [
        item["path"] for item in tree
        if item["path"].startswith("companies/") and item["path"].endswith(".json")
    ]
    logger.info("[techmap_github] API tree: %d files", len(paths))

    companies = []
    for i, path in enumerate(paths):
        try:
            r = session.get(f"{RAW_BASE}/{path}", headers=headers, timeout=20)
            r.raise_for_status()
            company_id = path.split("/")[-1].replace(".json", "")
            companies.append(_parse_company(r.json(), company_id))
        except Exception as exc:
            logger.warning("[techmap_github] Fetch %s: %s", path, exc)
        if i % 100 == 0 and i > 0:
            logger.info("[techmap_github] API: fetched %d / %d", i, len(paths))
        time.sleep(0.12)

    return companies


def scrape(token: str | None = None) -> list[dict]:
    """Download all companies from mluggy/techmap."""
    logger.info("[techmap_github] Starting…")
    token = token or os.getenv("GITHUB_TOKEN", "")
    session = requests.Session()
    session.headers.update({"User-Agent": "israel-tech-scraper/1.0"})

    # Primary: ZIP download (no rate limit, always works)
    try:
        companies = _scrape_via_zip(session)
        if companies:
            logger.info("[techmap_github] Done — %d companies (ZIP)", len(companies))
            return companies
    except Exception as exc:
        logger.warning("[techmap_github] ZIP failed: %s", exc)

    # Fallback: Git Trees API
    try:
        companies = _scrape_via_api(session, token)
        logger.info("[techmap_github] Done — %d companies (API)", len(companies))
        return companies
    except Exception as exc:
        logger.error("[techmap_github] API also failed: %s", exc)
        return []
