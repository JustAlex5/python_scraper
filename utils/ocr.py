"""
OCR utility using pytesseract + Pillow.
Extracts text from PNG screenshots, then parses company names/URLs
using simple heuristics and regex patterns.

Requirements:
  - pip install pytesseract Pillow
  - Tesseract binary installed and in PATH
    Windows: https://github.com/UB-Mannheim/tesseract/wiki
    Set TESSERACT_CMD in .env if not in PATH.
"""
import logging
import os
import re
from pathlib import Path

logger = logging.getLogger(__name__)

# Override Tesseract binary path via env var (useful on Windows)
_TESSERACT_CMD = os.getenv("TESSERACT_CMD", "")


def _configure_tesseract():
    if _TESSERACT_CMD:
        import pytesseract
        pytesseract.pytesseract.tesseract_cmd = _TESSERACT_CMD


# --- Text extraction ---

def extract_text(image_path: str, lang: str = "eng+heb") -> str:
    """Run Tesseract OCR on an image and return raw text."""
    _configure_tesseract()
    try:
        import pytesseract
        from PIL import Image, ImageEnhance, ImageFilter

        img = Image.open(image_path)
        # Pre-process: greyscale → sharpen → increase contrast
        img = img.convert("L")
        img = img.filter(ImageFilter.SHARPEN)
        img = ImageEnhance.Contrast(img).enhance(2.0)

        text = pytesseract.image_to_string(img, lang=lang, config="--psm 6")
        return text
    except Exception as exc:
        logger.error("[ocr] Failed on %s: %s", image_path, exc)
        return ""


# --- Company name / URL parsing ---

URL_RE = re.compile(
    r"https?://[^\s/$.?#][^\s]*|www\.[a-zA-Z0-9-]{2,}\.[a-z]{2,}[^\s]*",
    re.IGNORECASE,
)

# Patterns for company names: capitalised words (2+ chars), possibly with Ltd/Inc etc.
COMPANY_NAME_RE = re.compile(
    r"\b([A-Z][a-zA-Z0-9&\-]{1,}(?:\s+[A-Z][a-zA-Z0-9&\-]{1,}){0,4})"
    r"(?:\s+(?:Ltd|Inc|Corp|LLC|GmbH|BV|SA|PLC|Technologies|Systems|Software|Solutions|Labs|Group)\.?)?\b"
)


def parse_companies_from_text(text: str) -> list[dict]:
    """
    Heuristically extract company records from OCR text.
    Returns a list of dicts with 'name', 'website' fields.
    """
    companies: list[dict] = []
    lines = [l.strip() for l in text.splitlines() if l.strip()]

    urls_found = URL_RE.findall(text)
    url_set = set(urls_found)

    for line in lines:
        urls_in_line = URL_RE.findall(line)
        clean_line = URL_RE.sub("", line).strip()

        names = COMPANY_NAME_RE.findall(clean_line)
        if names:
            company_name = max(names, key=len)  # longest match
            website = urls_in_line[0] if urls_in_line else ""
            companies.append(
                {
                    "name": company_name.strip(),
                    "website": website.strip(),
                    "source": "ocr",
                }
            )

    return companies


def process_screenshot(image_path: str, lang: str = "eng+heb") -> list[dict]:
    """Full pipeline: image → OCR text → parsed companies."""
    logger.info("[ocr] Processing: %s", image_path)
    text = extract_text(image_path, lang=lang)
    if not text:
        return []
    companies = parse_companies_from_text(text)
    logger.info("[ocr] Extracted %d potential companies from %s", len(companies), image_path)
    return companies


def process_screenshots_dir(
    screenshots_dir: str | None = None,
    lang: str = "eng+heb",
) -> list[dict]:
    """Process all PNG files in the screenshots directory."""
    dir_path = Path(screenshots_dir) if screenshots_dir else (
        Path(__file__).resolve().parent.parent / "screenshots"
    )
    png_files = sorted(dir_path.glob("*.png"))
    if not png_files:
        logger.info("[ocr] No PNG files found in %s", dir_path)
        return []

    all_companies: list[dict] = []
    for png in png_files:
        companies = process_screenshot(str(png), lang=lang)
        all_companies.extend(companies)

    logger.info("[ocr] Total from screenshots: %d entries", len(all_companies))
    return all_companies
