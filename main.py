#!/usr/bin/env python3
"""
Israel Tech Company Scraper
============================
Collects Israeli IT/tech company data from multiple sources,
deduplicates, and exports to CSV + Excel.

Usage:
    python main.py                          # run all sources
    python main.py --sources techmap spynation startup_nation
    python main.py --sources ivc geektime
    python main.py --ocr-only               # OCR screenshots only
    python main.py --no-fuzzy               # skip fuzzy dedup pass
    python main.py --output my_output.csv

Cron example (daily at 3:00 AM):
    0 3 * * * cd /path/to/python_scrapper && python main.py >> logs/cron.log 2>&1
"""

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import colorlog
import pandas as pd
from dotenv import load_dotenv

load_dotenv()

# ─── Logging ──────────────────────────────────────────────────────────────── #

def _setup_logging(level: str = "INFO") -> logging.Logger:
    handler = colorlog.StreamHandler()
    handler.setFormatter(
        colorlog.ColoredFormatter(
            "%(log_color)s%(asctime)s [%(levelname)s] %(message)s%(reset)s",
            datefmt="%H:%M:%S",
            log_colors={
                "DEBUG": "cyan",
                "INFO": "green",
                "WARNING": "yellow",
                "ERROR": "red",
                "CRITICAL": "red,bg_white",
            },
        )
    )
    log = logging.getLogger()
    log.setLevel(getattr(logging, level.upper(), logging.INFO))
    log.addHandler(handler)

    # Also log to file
    logs_dir = Path("logs")
    logs_dir.mkdir(exist_ok=True)
    fh = logging.FileHandler(logs_dir / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    log.addHandler(fh)
    return log


logger = _setup_logging()

# ─── Source registry ──────────────────────────────────────────────────────── #

ALL_SOURCES = [
    "techmap", "spynation", "startup_nation", "ivc", "geektime", "tech_parks",
    "custom_example", "ocr",
]

SOURCE_MAP = {
    "techmap": ("sources.techmap_github", "scrape", {}),
    "spynation": ("sources.spynation_github", "scrape", {}),
    "startup_nation": (
        "sources.startup_nation",
        "scrape",
        {
            "token": os.getenv("FINDER_TOKEN", ""),
            "email": os.getenv("FINDER_EMAIL", ""),
            "password": os.getenv("FINDER_PASSWORD", ""),
        },
    ),
    "ivc": ("sources.ivc_online", "scrape", {}),
    "geektime": ("sources.geektime", "scrape", {}),
    "tech_parks": ("sources.tech_parks", "scrape", {}),
    "custom_example": (
        "sources.custom_example",
        "scrape",
        {"url": os.getenv("CUSTOM_SOURCE_JSON_URL", "")},
    ),
}

# ─── Helpers ──────────────────────────────────────────────────────────────── #

def _run_source(name: str, extra_kwargs: dict | None = None) -> list[dict]:
    """Dynamically import and run a scraper module."""
    if name not in SOURCE_MAP:
        logger.warning("Unknown source: %s", name)
        return []

    module_path, func_name, default_kwargs = SOURCE_MAP[name]
    kwargs = {k: v for k, v in {**default_kwargs, **(extra_kwargs or {})}.items() if v}

    try:
        import importlib
        mod = importlib.import_module(module_path)
        func = getattr(mod, func_name)
        results = func(**kwargs)
        logger.info("✓ %s → %d records", name, len(results))
        return results
    except Exception as exc:
        logger.error("✗ %s failed: %s", name, exc, exc_info=True)
        return []


def _save_raw(records: list[dict], source_name: str):
    """Save raw scraped data to data/raw/ as JSON."""
    raw_dir = Path("data") / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = raw_dir / f"{source_name}_{ts}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
    logger.info("Raw saved: %s (%d records)", path, len(records))


def _load_raw_cache(source_name: str) -> list[dict] | None:
    """Load the most recent raw JSON for a given source (if exists)."""
    raw_dir = Path("data") / "raw"
    pattern = f"{source_name}_*.json"
    files = sorted(raw_dir.glob(pattern))
    if not files:
        return None
    latest = files[-1]
    logger.info("Using cached raw data: %s", latest)
    with open(latest, encoding="utf-8") as f:
        return json.load(f)


def _export(records: list[dict], output_path: str):
    """Export deduplicated records to CSV and Excel."""
    df = pd.DataFrame(records)
    # Reorder columns for readability
    preferred_order = [
        "name", "website", "category", "city", "country",
        "tech_park",
        "founded_year", "funding_stage", "total_funding_usd", "employees",
        "description", "linkedin_id", "crunchbase_id", "ivc_id", "finder_id",
        "investors", "is_multinational", "is_active", "company_reg_id",
        "size", "open_jobs", "lat", "lon", "sources",
    ]
    cols = [c for c in preferred_order if c in df.columns] + [
        c for c in df.columns if c not in preferred_order
    ]
    df = df[cols]

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    # CSV
    csv_path = out.with_suffix(".csv")
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    logger.info("CSV exported: %s (%d rows)", csv_path, len(df))

    # Excel
    xlsx_path = out.with_suffix(".xlsx")
    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Companies")
        ws = writer.sheets["Companies"]
        # Auto-fit column widths
        for col in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 2, 60)
    logger.info("Excel exported: %s", xlsx_path)


# ─── Main ─────────────────────────────────────────────────────────────────── #

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scrape Israeli IT company data from multiple sources.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--sources",
        nargs="+",
        choices=ALL_SOURCES,
        default=None,
        help="Sources to run (default: all except ocr)",
    )
    parser.add_argument(
        "--ocr-only",
        action="store_true",
        help="Only process screenshots in screenshots/ with OCR, then deduplicate",
    )
    parser.add_argument(
        "--use-cache",
        action="store_true",
        help="Re-use most recent raw JSON instead of re-scraping",
    )
    parser.add_argument(
        "--no-fuzzy",
        action="store_true",
        help="Disable fuzzy name matching in deduplication",
    )
    parser.add_argument(
        "--output",
        default="data/output/israel_tech_companies",
        help="Output file path (without extension). Default: data/output/israel_tech_companies",
    )
    parser.add_argument(
        "--screenshots",
        nargs="*",
        metavar="URL",
        help="URLs to screenshot (saved to screenshots/) then OCR",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    return parser.parse_args()


def main():
    args = parse_args()

    # Re-configure logging with chosen level
    logging.getLogger().setLevel(getattr(logging, args.log_level.upper()))

    start_time = time.time()
    logger.info("=" * 60)
    logger.info("Israel Tech Scraper — %s", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    logger.info("=" * 60)

    all_records: list[dict] = []

    # ── Screenshot + OCR shortcut ──────────────────────────────────────── #
    if args.screenshots:
        from utils.screenshot import batch_screenshots
        logger.info("Taking %d screenshots…", len(args.screenshots))
        batch_screenshots(args.screenshots)

    if args.ocr_only or (args.sources and "ocr" in args.sources):
        from utils.ocr import process_screenshots_dir
        ocr_records = process_screenshots_dir()
        all_records.extend(ocr_records)
        _save_raw(ocr_records, "ocr")

    # ── Regular scraping ──────────────────────────────────────────────── #
    if not args.ocr_only:
        sources_to_run = args.sources or [s for s in ALL_SOURCES if s != "ocr"]

        for source_name in sources_to_run:
            if source_name == "ocr":
                continue
            if args.use_cache:
                cached = _load_raw_cache(source_name)
                if cached is not None:
                    all_records.extend(cached)
                    continue
            records = _run_source(source_name)
            if records:
                _save_raw(records, source_name)
                all_records.extend(records)

    if not all_records:
        logger.warning("No records collected — nothing to export.")
        sys.exit(0)

    logger.info("Total raw records: %d", len(all_records))

    # ── Deduplication ─────────────────────────────────────────────────── #
    from utils.dedup import deduplicate
    unique = deduplicate(all_records, fuzzy=not args.no_fuzzy)

    # ── Export ────────────────────────────────────────────────────────── #
    _export(unique, args.output)

    elapsed = time.time() - start_time
    logger.info("=" * 60)
    logger.info(
        "Done in %.1fs — %d unique companies → %s",
        elapsed,
        len(unique),
        args.output,
    )
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
