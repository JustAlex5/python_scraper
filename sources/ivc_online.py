"""
Source: IVC Online (ivc-online.com)
~8987 active Israeli high-tech companies.
IVC has a search form at /Research/Pages/CompanySearch.aspx that returns results via
a table. We use Playwright to render the page, iterate through pagination, and extract
company rows. Falls back to screenshot + OCR if the structure changes.
"""
import logging
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Page

logger = logging.getLogger(__name__)

IVC_SEARCH_URL = "https://www.ivc-online.com/Research/Pages/CompanySearch.aspx"
RESULTS_PER_PAGE = 50


def _extract_table_rows(page: "Page") -> list[dict]:
    """Extract company rows from the IVC search results table."""
    rows: list[dict] = []
    try:
        # IVC uses an ASP.NET GridView; rows are <tr> inside the results table
        table = page.query_selector("table#ctl00_cphBody_GridView1")
        if not table:
            table = page.query_selector("table.SearchResults")
        if not table:
            return rows

        trs = table.query_selector_all("tr")
        headers: list[str] = []
        for i, tr in enumerate(trs):
            cells = [td.inner_text().strip() for td in tr.query_selector_all("td, th")]
            if i == 0:
                headers = [c.lower().replace(" ", "_") for c in cells]
                continue
            if len(cells) == len(headers) and cells:
                row = dict(zip(headers, cells))
                rows.append(
                    {
                        "name": row.get("company_name", "") or row.get("name", ""),
                        "description": row.get("description", "") or row.get("profile", ""),
                        "website": row.get("website", "") or row.get("url", ""),
                        "city": row.get("city", "") or row.get("location", ""),
                        "category": row.get("sector", "") or row.get("technology", ""),
                        "founded_year": row.get("year_founded", "") or row.get("founded", ""),
                        "employees": row.get("employees", ""),
                        "source": "ivc_online",
                    }
                )
    except Exception as exc:
        logger.warning("[ivc_online] Table extraction error: %s", exc)
    return rows


def _click_next_page(page: "Page") -> bool:
    """Click the 'Next' pagination button. Returns False if not found."""
    try:
        next_btn = page.query_selector("a:has-text('Next')") or page.query_selector(
            "input[value='Next']"
        )
        if next_btn:
            next_btn.click()
            page.wait_for_load_state("networkidle", timeout=15000)
            return True
    except Exception:
        pass
    return False


def scrape(max_pages: int = 200, screenshot_on_error: bool = True) -> list[dict]:
    """Scrape IVC Online company search results using Playwright."""
    logger.info("[ivc_online] Starting (Playwright required)…")

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        logger.error("[ivc_online] playwright not installed. Run: pip install playwright && playwright install chromium")
        return []

    companies: list[dict] = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.new_page()

        try:
            logger.info("[ivc_online] Loading search page…")
            page.goto(IVC_SEARCH_URL, timeout=30000, wait_until="networkidle")

            # Select "Active" companies and search
            try:
                page.select_option("select#ctl00_cphBody_ddlStatus", "Active")
                page.click("input#ctl00_cphBody_btnSearch")
                page.wait_for_load_state("networkidle", timeout=20000)
            except Exception as exc:
                logger.warning("[ivc_online] Could not interact with search form: %s", exc)

            for page_num in range(max_pages):
                rows = _extract_table_rows(page)
                if not rows:
                    # Take screenshot for OCR fallback
                    if screenshot_on_error:
                        ss_path = f"screenshots/ivc_page_{page_num + 1}.png"
                        page.screenshot(path=ss_path, full_page=False)
                        logger.info("[ivc_online] Screenshot saved: %s", ss_path)
                    logger.warning("[ivc_online] No rows on page %d, stopping", page_num + 1)
                    break

                companies.extend(rows)
                logger.info(
                    "[ivc_online] Page %d — %d rows, total %d",
                    page_num + 1,
                    len(rows),
                    len(companies),
                )

                if not _click_next_page(page):
                    logger.info("[ivc_online] No next page, done.")
                    break
                time.sleep(1.5)

        except Exception as exc:
            logger.error("[ivc_online] Fatal error: %s", exc)
        finally:
            browser.close()

    logger.info("[ivc_online] Done — %d companies", len(companies))
    return companies
