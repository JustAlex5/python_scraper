"""
Screenshot utility using Playwright.
Takes full-page or viewport screenshots of given URLs and saves them
to the screenshots/ directory.
"""
import logging
import os
import time
from pathlib import Path

logger = logging.getLogger(__name__)

SCREENSHOTS_DIR = Path(__file__).resolve().parent.parent / "screenshots"


def _slugify(url: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in url)[:80]


def take_screenshot(
    url: str,
    output_path: str | None = None,
    full_page: bool = True,
    wait_seconds: float = 3.0,
    headless: bool = True,
) -> str:
    """
    Open *url* in a headless Chromium browser and save a PNG screenshot.
    Returns the path to the saved file.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError("playwright not installed. Run: pip install playwright && playwright install chromium")

    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    if output_path is None:
        slug = _slugify(url)
        output_path = str(SCREENSHOTS_DIR / f"{slug}.png")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        ctx = browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        )
        page = ctx.new_page()
        page.goto(url, timeout=30000, wait_until="networkidle")
        time.sleep(wait_seconds)
        page.screenshot(path=output_path, full_page=full_page)
        browser.close()

    logger.info("[screenshot] Saved: %s", output_path)
    return output_path


def batch_screenshots(
    urls: list[str],
    output_dir: str | None = None,
    delay: float = 2.0,
    **kwargs,
) -> list[str]:
    """Take screenshots of a list of URLs sequentially."""
    out_dir = Path(output_dir) if output_dir else SCREENSHOTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    saved: list[str] = []
    for i, url in enumerate(urls):
        slug = _slugify(url)
        path = str(out_dir / f"{i:04d}_{slug}.png")
        try:
            take_screenshot(url, output_path=path, **kwargs)
            saved.append(path)
        except Exception as exc:
            logger.warning("[screenshot] Failed %s: %s", url, exc)
        time.sleep(delay)

    logger.info("[screenshot] Batch done — %d screenshots", len(saved))
    return saved
