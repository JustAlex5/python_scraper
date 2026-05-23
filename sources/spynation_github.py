"""
Source: mybr/spynation (GitHub)
~1759 Israeli tech companies with investor/funding connections.
Data is a pre-built CSV/JSON dataset — single download, no auth required.
"""
import logging
import requests

logger = logging.getLogger(__name__)

COMPANIES_CSV_URL = (
    "https://raw.githubusercontent.com/mybr/spynation/main/dataset/companies.csv"
)
COMPANIES_JSON_URL = (
    "https://raw.githubusercontent.com/mybr/spynation/main/dataset/companies.json"
)


def scrape() -> list[dict]:
    """Download companies dataset from mybr/spynation."""
    logger.info("[spynation_github] Starting…")
    session = requests.Session()

    # Prefer JSON; fall back to CSV
    try:
        resp = session.get(COMPANIES_JSON_URL, timeout=60)
        resp.raise_for_status()
        raw = resp.json()

        companies: list[dict] = []
        for item in raw:
            companies.append(
                {
                    "name": item.get("name", "") or item.get("company", ""),
                    "description": item.get("description", ""),
                    "website": item.get("website", "") or item.get("url", ""),
                    "linkedin_id": item.get("linkedin", "") or item.get("linkedinId", ""),
                    "crunchbase_id": item.get("crunchbase", "") or item.get("crunchbaseId", ""),
                    "category": item.get("sector", "") or item.get("category", ""),
                    "funding_stage": item.get("stage", ""),
                    "source": "spynation_github",
                }
            )
        logger.info("[spynation_github] Done — %d companies (JSON)", len(companies))
        return companies

    except Exception as exc:
        logger.warning("[spynation_github] JSON failed (%s), trying CSV…", exc)

    # CSV fallback
    import io
    import csv

    resp = session.get(COMPANIES_CSV_URL, timeout=60)
    resp.raise_for_status()
    reader = csv.DictReader(io.StringIO(resp.text))
    companies = []
    for row in reader:
        companies.append(
            {
                "name": row.get("name", "") or row.get("company", ""),
                "description": row.get("description", ""),
                "website": row.get("website", "") or row.get("url", ""),
                "linkedin_id": row.get("linkedin", ""),
                "crunchbase_id": row.get("crunchbase", ""),
                "category": row.get("sector", "") or row.get("category", ""),
                "funding_stage": row.get("stage", ""),
                "source": "spynation_github",
            }
        )
    logger.info("[spynation_github] Done — %d companies (CSV)", len(companies))
    return companies
