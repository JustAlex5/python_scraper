"""
Source: Israeli Tech Parks / Buildings
Scrapes tenant / resident company lists from the websites of Israel's
major high-tech parks and campuses.

Parks covered:
  1. Matam Haifa            — www.matam.co.il/en/companies/
  2. Matam Careers Portal   — careers.matam.co.il/portal/companies  (+ per-company pages)
  3. Caesarea Business Park — caesarea.com/business-park-category/park-index/
  4. Melisron Ofer Parks    — melisron.co.il (Carmel, Yokneam, Petah-Tikva West, Herzliya)
  5. Kiryat Atidim (TLV)    — atidim.co.il  (screenshot fallback)
  6. Har Hotzvim (Jerusalem)— har-hotzvim.co.il (screenshot fallback)
  7. Beer-Sheva CyberSpark  — static known-tenant list

Methods: requests + BeautifulSoup for static HTML; Playwright for JS-rendered pages.
"""
import logging
import re
import time
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


# ── helpers ──────────────────────────────────────────────────────────────── #

def _get(url: str, session: requests.Session, timeout: int = 20) -> BeautifulSoup | None:
    try:
        r = session.get(url, timeout=timeout, headers=HEADERS)
        r.raise_for_status()
        return BeautifulSoup(r.text, "lxml")
    except Exception as exc:
        logger.warning("GET %s failed: %s", url, exc)
        return None


def _record(name: str, website: str = "", city: str = "",
            park: str = "", category: str = "") -> dict:
    return {
        "name": name.strip(),
        "website": website.strip(),
        "city": city,
        "category": category,
        "tech_park": park,
        "source": "tech_parks",
    }


# ── 1. Matam Haifa ─────────────────────────────────────────────────────── #

def _scrape_matam_main(session: requests.Session) -> list[dict]:
    """matam.co.il/en/companies/ — full HTML company directory."""
    url = "https://www.matam.co.il/en/companies/"
    logger.info("[tech_parks] Matam main: %s", url)
    soup = _get(url, session, timeout=35)
    if not soup:
        return []

    companies = []
    # Company cards: each in its own section / heading, with optional website link
    for h2 in soup.find_all("h2"):
        name = h2.get_text(strip=True)
        if not name or len(name) < 2:
            continue
        # Look for a nearby <a> with href starting http
        parent = h2.find_parent()
        website = ""
        if parent:
            for a in parent.find_all("a", href=True):
                href = a["href"]
                if href.startswith("http") and "matam" not in href:
                    website = href
                    break
        companies.append(_record(name, website, city="Haifa", park="Matam Haifa"))

    logger.info("[tech_parks] Matam main: %d companies", len(companies))
    return companies


def _scrape_matam_careers(session: requests.Session) -> list[dict]:
    """careers.matam.co.il/portal/companies — name list from the index page only.
    Individual /companies/{id} pages return 500 for most IDs, so we skip them.
    """
    base = "https://careers.matam.co.il/portal/companies"
    logger.info("[tech_parks] Matam careers: %s", base)
    soup = _get(base, session)
    if not soup:
        return []

    companies = []
    for tag in soup.find_all(["h5", "h4", "h3"]):
        name = tag.get_text(strip=True)
        if name and 2 <= len(name) <= 60:
            companies.append(_record(name, city="Haifa", park="Matam Haifa"))

    logger.info("[tech_parks] Matam careers: %d companies", len(companies))
    return companies


# ── 2. Caesarea Business Park ─────────────────────────────────────────── #

def _scrape_caesarea(session: requests.Session) -> list[dict]:
    """caesarea.com/business-park-category/park-index/ — category-filtered list."""
    url = "https://caesarea.com/business-park-category/park-index/"
    logger.info("[tech_parks] Caesarea: %s", url)
    soup = _get(url, session)
    if not soup:
        return []

    companies = []

    # Company entries are inside <article> elements or divs with class containing "card" / "company"
    # Each entry has an <h2> or <h3> as the company name
    SKIP_NAMES = {
        "all companies", "hightech", "biomed/medical", "biomed", "medical",
        "logistics", "industry", "services", "park index", "company index",
        "כל החברות", "הייטק", "ביומד/מדיקל", "לוגיסטיקה", "שירותים",
        "שירותים לתעשייה", "תעשייה", "אינדקס חברות",
    }

    # First try: find article/div cards (most WordPress company directories use these)
    cards = (
        soup.find_all("article")
        or soup.find_all("div", class_=re.compile(r"company|card|entry|item", re.I))
    )
    if cards:
        for card in cards:
            heading = card.find(["h2", "h3", "h4"])
            if not heading:
                continue
            name = heading.get_text(strip=True)
            if not name or name.lower() in SKIP_NAMES or len(name) < 2 or len(name) > 80:
                continue
            # Website
            website = ""
            for a in card.find_all("a", href=True):
                href = a["href"]
                if href.startswith("http") and "caesarea" not in href:
                    website = href
                    break
            companies.append(_record(name, website, city="Caesarea",
                                     park="Caesarea Business Park"))
    else:
        # Fallback: scan headings but filter aggressively
        for tag in soup.find_all(["h2", "h3"]):
            name = tag.get_text(strip=True)
            if (not name
                    or name.lower() in SKIP_NAMES
                    or len(name) < 2
                    or len(name) > 80
                    or name.isdigit()):
                continue
            parent = tag.find_parent("a") or tag.find_parent("article")
            website = ""
            if parent:
                href = parent.get("href", "")
                if href.startswith("http"):
                    website = href
            companies.append(_record(name, website, city="Caesarea",
                                     park="Caesarea Business Park"))

    logger.info("[tech_parks] Caesarea: %d companies", len(companies))
    return companies


# ── 3. Melisron Ofer Parks (Playwright) ─────────────────────────────── #

MELISRON_PARKS = [
    {
        "url": "https://www.melisron.co.il/en/offices/hi-tech-parks-hi-tech-parks/ofer-carmel-techpark/",
        "park": "Ofer Carmel TechPark",
        "city": "Tirat Hacarmel",
    },
    {
        "url": "https://www.melisron.co.il/en/offices/hi-tech-parks-hi-tech-parks/ofer-yakneam-park/",
        "park": "Ofer Yokneam",
        "city": "Yokneam",
    },
    {
        "url": "https://www.melisron.co.il/en/offices/hi-tech-parks-hi-tech-parks/ofer-petah-tikva-west/",
        "park": "Ofer Petah Tikva West",
        "city": "Petah Tikva",
    },
    {
        "url": "https://www.melisron.co.il/en/offices/hi-tech-parks-hi-tech-parks/ofer-herzliya/",
        "park": "Ofer Herzliya",
        "city": "Herzliya",
    },
    {
        "url": "https://www.melisron.co.il/en/offices/hi-tech-parks-hi-tech-parks/ofer-airport-city/",
        "park": "Airport City",
        "city": "Airport City",
    },
]


def _extract_melisron_customers_bs4(soup: BeautifulSoup, park: str, city: str) -> list[dict]:
    """
    Extract tenant company names from a Melisron park page.
    The 'Our Customers' section contains logo images; alt text = company name.
    """
    companies = []

    # Noise filter: skip strings that look like stats, addresses, labels
    _NOISE_RE = re.compile(
        r"^\d|%|sqm|parking|floor|entrance|toilet|accessible|contact|address"
        r"|email|phone|fax|building|house|ownership|development|management"
        r"|thousand|http|www\.|@|\bT\b|\bF\b|\bM\b",
        re.IGNORECASE,
    )

    def _is_valid_name(s: str) -> bool:
        s = s.strip()
        if not s or len(s) < 2 or len(s) > 60:
            return False
        if _NOISE_RE.search(s):
            return False
        if s.lower() in ("our customers", "tenants", "accessibility", ""):
            return False
        return True

    # Step 1: find the "Our Customers" section
    customers_section = None
    for tag in soup.find_all(["h2", "h3", "h4", "div", "section"]):
        txt = tag.get_text(strip=True).lower()
        if "our customers" in txt or "our tenants" in txt:
            customers_section = tag.find_parent("section") or tag.find_parent("div") or tag
            break

    if customers_section:
        # Customer logos: prefer <img alt="..."> inside the section
        imgs = customers_section.find_all("img", alt=True)
        for img in imgs:
            name = img.get("alt", "").strip()
            if _is_valid_name(name):
                companies.append(_record(name, city=city, park=park))

        # Also check <li> / <span> text nodes
        if not companies:
            for item in customers_section.find_all(["li", "span", "p"]):
                name = item.get_text(strip=True)
                if _is_valid_name(name):
                    companies.append(_record(name, city=city, park=park))
    else:
        # Fallback: scan ALL img alt texts on the page but apply strict filter
        for img in soup.find_all("img", alt=True):
            name = img.get("alt", "").strip()
            if _is_valid_name(name) and not any(
                w in name.lower() for w in ["logo", "icon", "banner", "photo", "image", "park", "ofer"]
            ):
                companies.append(_record(name, city=city, park=park))

    # Deduplicate
    seen, unique = set(), []
    for c in companies:
        key = c["name"].lower()
        if key not in seen:
            seen.add(key)
            unique.append(c)

    return unique


# Known tenants per Melisron park (static fallback when scraping yields too few)
MELISRON_KNOWN: dict[str, list[tuple[str, str]]] = {
    "Ofer Carmel TechPark": [
        ("Qualcomm", "https://www.qualcomm.com"),
        ("Novocure", "https://www.novocure.com"),
        ("Insightec", "https://www.insightec.com"),
        ("MeMed", "https://www.me-med.com"),
        ("MSC Software", "https://www.mscsoftware.com"),
        ("ImaginDairy", "https://www.imagindairy.com"),
        ("Beyeonics", "https://beyeonics.com"),
        ("Mindspace", "https://www.mindspace.me"),
        ("Elbit Systems", "https://www.elbitsystems.com"),
    ],
    "Ofer Yokneam": [
        ("NVIDIA Networking", "https://www.nvidia.com"),
        ("Elbit Systems", "https://www.elbitsystems.com"),
        ("Medtronic", "https://www.medtronic.com"),
        ("Syneron Candela", "https://www.syneron-candela.com"),
        ("Marvell", "https://www.marvell.com"),
        ("InMode", "https://www.inmodemd.com"),
        ("Lumenis", "https://www.lumenis.com"),
        ("Biosense Webster", "https://www.jnjmedtech.com"),
    ],
    "Ofer Petah Tikva West": [
        ("Pentera", "https://pentera.io"),
        ("Marvell", "https://www.marvell.com"),
        ("Cellebrite", "https://cellebrite.com"),
        ("Kyndryl", "https://www.kyndryl.com"),
        ("Pelephone", "https://www.pelephone.co.il"),
    ],
    "Ofer Herzliya": [
        ("Check Point Software", "https://www.checkpoint.com"),
        ("Amdocs", "https://www.amdocs.com"),
        ("ECI Telecom", "https://www.ecitele.com"),
    ],
    "Airport City": [
        ("DHL", "https://www.dhl.com"),
        ("FedEx Israel", "https://www.fedex.com"),
        ("Amazon Logistics Israel", "https://www.amazon.com"),
        ("Rami Levy", "https://www.rami-levy.co.il"),
    ],
}


def _scrape_melisron_parks(session: requests.Session) -> list[dict]:
    """Scrape Melisron park pages with BS4 first, static fallback if needed."""
    all_companies = []

    for park_info in MELISRON_PARKS:
        url = park_info["url"]
        park = park_info["park"]
        city = park_info["city"]
        known = MELISRON_KNOWN.get(park, [])
        logger.info("[tech_parks] Melisron %s: %s", park, url)

        soup = _get(url, session)
        companies = []
        if soup:
            companies = _extract_melisron_customers_bs4(soup, park, city)

        if not companies:
            logger.info("[tech_parks] %s: trying Playwright…", park)
            companies = _scrape_melisron_playwright(url, park, city)

        # Merge with known-tenant static list (always include knowns)
        known_records = [
            _record(name, website, city=city, park=park) for name, website in known
        ]
        # Only add static entries not already scraped
        existing_names = {c["name"].lower() for c in companies}
        for kr in known_records:
            if kr["name"].lower() not in existing_names:
                companies.append(kr)

        # If scraper got fewer real names than static list, prefer the merged list
        if not companies:
            companies = known_records

        all_companies.extend(companies)
        logger.info("[tech_parks] %s: %d companies total", park, len(companies))
        time.sleep(1)

    return all_companies


def _scrape_melisron_playwright(url: str, park: str, city: str) -> list[dict]:
    """Use Playwright to render a Melisron park page and extract customer names."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return []

    companies = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            page.goto(url, timeout=25000, wait_until="networkidle")
            time.sleep(2)
            # Screenshot for OCR fallback
            ss_path = f"screenshots/melisron_{park.replace(' ', '_')}.png"
            page.screenshot(path=ss_path, full_page=True)
            html = page.content()
        except Exception as exc:
            logger.warning("[tech_parks] Playwright %s: %s", park, exc)
            browser.close()
            return []
        browser.close()

    soup = BeautifulSoup(html, "lxml")
    companies = _extract_melisron_customers_bs4(soup, park, city)

    # Also try to get names from screenshot via OCR
    if not companies:
        try:
            from utils.ocr import process_screenshot
            ocr_records = process_screenshot(ss_path)
            for r in ocr_records:
                r["tech_park"] = park
                r["city"] = city
            companies.extend(ocr_records)
        except Exception as exc:
            logger.warning("[tech_parks] OCR fallback for %s: %s", park, exc)

    return companies


# ── 4. Kiryat Atidim Tel Aviv (Playwright screenshot + OCR) ──────────── #

def _scrape_atidim(session: requests.Session) -> list[dict]:
    """Kiryat Atidim — screenshot the companies page and OCR it."""
    logger.info("[tech_parks] Kiryat Atidim: screenshot + OCR")
    url = "https://www.atidim.co.il/companies/"
    companies = []

    # Try plain HTTP first
    soup = _get(url, session)
    if soup:
        for tag in soup.find_all(["h2", "h3", "h4", "li"]):
            name = tag.get_text(strip=True)
            if name and 2 < len(name) < 60:
                companies.append(_record(name, city="Tel Aviv", park="Kiryat Atidim"))

    if not companies:
        # Playwright screenshot + OCR
        try:
            from utils.screenshot import take_screenshot
            from utils.ocr import process_screenshot
            ss = take_screenshot(url, output_path="screenshots/atidim_companies.png")
            for r in process_screenshot(ss):
                r["tech_park"] = "Kiryat Atidim"
                r["city"] = "Tel Aviv"
                companies.append(r)
        except Exception as exc:
            logger.warning("[tech_parks] Atidim fallback: %s", exc)

    logger.info("[tech_parks] Atidim: %d companies", len(companies))
    return companies


# ── 5. Har Hotzvim Jerusalem (Playwright screenshot + OCR) ───────────── #

def _scrape_har_hotzvim(session: requests.Session) -> list[dict]:
    """Har Hotzvim Jerusalem — hotzvim.org.il/company (~250 companies)."""
    logger.info("[tech_parks] Har Hotzvim")
    url = "https://www.hotzvim.org.il/company"

    # Noise patterns: question marks, UI labels, digits-only, too long
    _NOISE = re.compile(
        r"\?|^\d+$|^(yes|no|כן|לא|search|menu|home|about|contact|jobs|events"
        r"|newsletter|login|register|more|all|back|next|prev|close|open)$",
        re.IGNORECASE,
    )

    def _valid(name: str) -> bool:
        name = name.strip()
        if not name or len(name) < 2 or len(name) > 80:
            return False
        if _NOISE.search(name):
            return False
        # Skip lines that are clearly navigation/UI (contain common Hebrew UI words)
        ui_words = ["תפריט", "חיפוש", "צור קשר", "אודות", "עמוד הבית", "כניסה",
                    "הרשמה", "עבודה", "אירועים", "ניוזלטר"]
        if any(w in name for w in ui_words):
            return False
        return True

    companies = []
    soup = _get(url, session)

    if soup:
        # Company names on this page are in <li> elements inside an alphabetical list
        # or in <p>/<div> within company card sections
        for tag in soup.find_all(["li", "h3", "h4"]):
            name = tag.get_text(strip=True)
            if _valid(name):
                companies.append(_record(name, city="Jerusalem", park="Har Hotzvim"))

    if not companies:
        logger.info("[tech_parks] Har Hotzvim: trying Playwright…")
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                page = browser.new_page()
                page.goto(url, timeout=25000, wait_until="networkidle")
                time.sleep(2)
                page.screenshot(path="screenshots/har_hotzvim.png", full_page=True)
                html = page.content()
                browser.close()
            soup2 = BeautifulSoup(html, "lxml")
            for tag in soup2.find_all(["li", "h3", "h4"]):
                name = tag.get_text(strip=True)
                if _valid(name):
                    companies.append(_record(name, city="Jerusalem", park="Har Hotzvim"))
        except Exception as exc:
            logger.warning("[tech_parks] Har Hotzvim Playwright: %s", exc)

    seen, unique = set(), []
    for c in companies:
        key = c["name"].lower()
        if key not in seen:
            seen.add(key)
            unique.append(c)

    logger.info("[tech_parks] Har Hotzvim: %d companies", len(unique))
    return unique


# ── 6. Beer-Sheva CyberSpark / Advanced Technologies Park ────────────── #

# Companies known to be in Beer-Sheva's tech cluster (publicly documented)
BEERSHEVA_KNOWN = [
    ("Deutsche Telekom Innovation Labs", "https://dtlabs.com", "Cybersecurity / Telecom"),
    ("IBM Israel R&D", "https://www.ibm.com", "Enterprise Software"),
    ("Oracle Israel", "https://www.oracle.com", "Enterprise Software"),
    ("Deutsche Telekom", "https://dtlabs.com", "Telecom"),
    ("Lockheed Martin Israel", "https://www.lockheedmartin.com", "Defense Tech"),
    ("Rafael Advanced Defense Systems", "https://www.rafael.co.il", "Defense Tech"),
    ("Ben-Gurion University Cyber Security Research Center", "", "Cybersecurity"),
    ("CyberArk", "https://www.cyberark.com", "Cybersecurity"),
    ("Sygnia", "https://www.sygnia.co", "Cybersecurity"),
    ("Broadcom Israel", "https://www.broadcom.com", "Semiconductors"),
    ("PayPal Israel R&D", "https://www.paypal.com", "FinTech"),
    ("Sapiens International", "https://www.sapiens.com", "InsurTech / FinTech"),
    ("Cognyte Software", "https://www.cognyte.com", "Cybersecurity / Analytics"),
    ("Tower Semiconductor", "https://www.towersemi.com", "Semiconductors"),
]


def _beersheva_static() -> list[dict]:
    companies = []
    for name, website, category in BEERSHEVA_KNOWN:
        companies.append(_record(name, website, city="Beer Sheva",
                                 park="CyberSpark / Advanced Technologies Park",
                                 category=category))
    # Also try to scrape the park's own site
    try:
        session = requests.Session()
        session.verify = False  # cyberspark.org.il has a self-signed cert
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        for url in [
            "https://cyberspark.org.il/en/companies/",
            "https://cyberspark.org.il/companies/",
        ]:
            soup = _get(url, session)
            if not soup:
                continue
            for tag in soup.find_all(["h2", "h3", "h4", "li"]):
                name = tag.get_text(strip=True)
                if name and 2 < len(name) < 60:
                    companies.append(_record(name, city="Beer Sheva",
                                             park="CyberSpark"))
            if len(companies) > len(BEERSHEVA_KNOWN):
                break
    except Exception as exc:
        logger.warning("[tech_parks] Beer Sheva scrape: %s", exc)

    logger.info("[tech_parks] Beer Sheva: %d companies", len(companies))
    return companies


# ── Master scrape() function ─────────────────────────────────────────── #

# Registry of all parks with their scraper functions
PARK_SCRAPERS = [
    ("Matam Haifa (main)",    _scrape_matam_main),
    ("Matam Haifa (careers)", _scrape_matam_careers),
    ("Caesarea Business Park",_scrape_caesarea),
    ("Melisron Ofer Parks",   _scrape_melisron_parks),
    ("Kiryat Atidim",         _scrape_atidim),
    ("Har Hotzvim",           _scrape_har_hotzvim),
    ("Beer Sheva CyberSpark", lambda s: _beersheva_static()),
]


def scrape(parks: list[str] | None = None, delay: float = 1.0) -> list[dict]:
    """
    Scrape all (or selected) Israeli tech park tenant directories.

    Args:
        parks: optional list of park name substrings to filter which to run.
        delay: seconds between requests.
    """
    logger.info("[tech_parks] Starting — %d parks configured", len(PARK_SCRAPERS))
    session = requests.Session()
    session.headers.update(HEADERS)

    all_companies: list[dict] = []
    for park_name, scraper_fn in PARK_SCRAPERS:
        if parks and not any(p.lower() in park_name.lower() for p in parks):
            continue
        try:
            results = scraper_fn(session)
            all_companies.extend(results)
        except Exception as exc:
            logger.error("[tech_parks] %s failed: %s", park_name, exc)
        time.sleep(delay)

    logger.info("[tech_parks] Total from all parks: %d companies", len(all_companies))
    return all_companies
