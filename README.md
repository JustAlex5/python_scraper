# Israel Tech Company Scraper

Collects a database of IT companies operating in Israel or founded in Israel (~5,000+ companies)
from several public sources, deduplicates the results, and exports them to CSV + Excel.

---

## Data Sources

| # | Source | Unique companies | Access | Method |
|---|--------|-----------------|--------|--------|
| 1 | **[mluggy/techmap](https://github.com/mluggy/techmap)** (GitHub) | **~7,700** | Open source, no auth | Repo ZIP download → JSON |
| 2 | **[mybr/spynation](https://github.com/mybr/spynation)** (GitHub) | **1,759** | Open source, no auth | Direct JSON download |
| 3 | **Israeli Tech Parks** (11 parks) | **~630** | Free | requests + BS4 / Playwright |
| 4 | **[StartupNationCentral Finder](https://finder.startupnationcentral.org)** | 7,000+ | Free (free signup for all results) | Internal REST API |
| 5 | **[IVC Online](https://www.ivc-online.com)** | ~9,000 | Free (basic search) | Playwright + HTML table |
| 6 | **[Geektime Insider](https://insider.geektime.co.il/companies/)** | ~500 | Free | XHR intercept / Playwright |
| 7 | **OCR from screenshots** | varies | — | Playwright + Tesseract |

> **Sources 1–3 combined (no login required): 8,903 unique companies — already exceeds the 5,000 target.**
> Adding sources 4–5 can push the total past 15,000.

### Tech Parks covered (`--sources tech_parks`)

| Park | City | Website |
|------|------|---------|
| **Matam Haifa** | Haifa | [matam.co.il](https://www.matam.co.il/en/companies/) |
| **Matam Careers Portal** | Haifa | [careers.matam.co.il](https://careers.matam.co.il/portal/companies) |
| **Caesarea Business Park** | Caesarea | [caesarea.com](https://caesarea.com/business-park-category/park-index/) |
| **Ofer Carmel TechPark** | Tirat Hacarmel | [melisron.co.il](https://www.melisron.co.il/en/offices/hi-tech-parks-hi-tech-parks/ofer-carmel-techpark/) |
| **Ofer Yokneam** | Yokneam | [melisron.co.il](https://www.melisron.co.il/en/offices/hi-tech-parks-hi-tech-parks/ofer-yakneam-park/) |
| **Ofer Petah Tikva West** | Petah Tikva | [melisron.co.il](https://www.melisron.co.il/en/offices/hi-tech-parks-hi-tech-parks/ofer-petah-tikva-west/) |
| **Ofer Herzliya** | Herzliya | [melisron.co.il](https://www.melisron.co.il) |
| **Airport City** | Lod (near BGU) | [melisron.co.il](https://www.melisron.co.il) |
| **Kiryat Atidim** | Tel Aviv | [atidim.co.il](https://www.atidim.co.il) |
| **Har Hotzvim** | Jerusalem | har-hotzvim.co.il |
| **CyberSpark / Beer Sheva ATP** | Beer Sheva | [cyberspark.org.il](https://cyberspark.org.il) |

### Sources requiring API keys (not enabled by default)
- **Crunchbase** — paid API, set `CRUNCHBASE_API_KEY` in `.env`
- **IVC API** — commercial subscription
- **LinkedIn** — requires dedicated scraping tools

---

## Project Structure

```
python_scrapper/
├── main.py                    # main script / CLI entry point
├── requirements.txt
├── .env.example               # environment variable template
├── sources/
│   ├── techmap_github.py      # mluggy/techmap
│   ├── spynation_github.py    # mybr/spynation
│   ├── startup_nation.py      # StartupNationCentral Finder
│   ├── ivc_online.py          # IVC Online (Playwright)
│   └── geektime.py            # Geektime Insider
├── utils/
│   ├── screenshot.py          # Playwright screenshots
│   ├── ocr.py                 # Tesseract OCR → company name parsing
│   └── dedup.py               # deduplication (IDs + domain + fuzzy match)
├── data/
│   ├── raw/                   # raw JSON per source per run
│   └── output/                # final CSV + XLSX
├── screenshots/               # PNG files for OCR
└── logs/                      # run log files
```

---

## Installation

### 1. Python dependencies
```bash
pip install -r requirements.txt
playwright install chromium
```

### 2. Tesseract OCR (only needed for the OCR module)
- **Windows:** download the installer from [UB-Mannheim/tesseract](https://github.com/UB-Mannheim/tesseract/wiki)
- **Linux:** `sudo apt install tesseract-ocr tesseract-ocr-heb`
- **macOS:** `brew install tesseract tesseract-lang`

If Tesseract is not in your `PATH`, set the path in `.env`:
```
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
```

### 3. Environment variables (optional)
```bash
cp .env.example .env
# edit .env with your tokens
```

**StartupNationCentral Finder login** (for full ~7,000 results):

```bash
# In .env — email/password (recommended; no manual token copy)
FINDER_EMAIL=you@company.com
FINDER_PASSWORD=your-password

# Or paste a Bearer token from browser DevTools
# FINDER_TOKEN=1|...

# If Cloudflare blocks API login, use browser login:
# FINDER_USE_PLAYWRIGHT_LOGIN=1
```

Then run: `python main.py --sources startup_nation`

---

## Quick Start (no login required — ~9,000 companies)

```bash
pip install -r requirements.txt
playwright install chromium

# Fast run: ZIP + JSON sources only (~75 seconds)
python main.py --sources techmap spynation tech_parks --no-fuzzy
# → data/output/israel_tech_companies.csv   (8,903 rows)
# → data/output/israel_tech_companies.xlsx
```

## Usage

### Run all sources
```bash
python main.py
```

### Recommended fast run (no login, ~75 sec, 8,900+ companies)
```bash
python main.py --sources techmap spynation tech_parks --no-fuzzy
```

### Add StartupNationCentral + IVC (20–40 min, ~15,000+ companies)
```bash
# Run the extra sources and merge with already-cached data
python main.py --sources startup_nation ivc --use-cache
```

### Run only fast sources (no Playwright required)
```bash
python main.py --sources techmap spynation
```

### Run specific sources
```bash
python main.py --sources techmap spynation startup_nation
```

### Take screenshots and run OCR
```bash
# Screenshot specific pages
python main.py --screenshots https://finder.startupnationcentral.org/startups/search

# OCR all PNGs already in screenshots/
python main.py --ocr-only
```

### Use cached raw data (skip re-scraping)
```bash
python main.py --use-cache
```

### Disable fuzzy name matching (faster)
```bash
python main.py --no-fuzzy
```

### Custom output filename
```bash
python main.py --output data/output/israel_it_2026
# creates israel_it_2026.csv and israel_it_2026.xlsx
```

---

## Scheduling (Cron / Task Scheduler)

### Linux / macOS crontab
```
# Every Sunday at 04:00 AM
0 4 * * 0 cd /path/to/python_scrapper && python main.py >> logs/cron.log 2>&1
```

### Windows Task Scheduler (PowerShell)
```powershell
$action = New-ScheduledTaskAction `
    -Execute "python" `
    -Argument "main.py" `
    -WorkingDirectory "C:\Alex\python_scrapper"
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At 04:00
Register-ScheduledTask -TaskName "IsraelTechScraper" -Action $action -Trigger $trigger
```

---

## Output Fields

| Field | Description |
|-------|-------------|
| `name` | Company name |
| `website` | Website URL |
| `category` | Industry / category |
| `city` | City (Hebrew or English) |
| `country` | Country |
| `tech_park` | Tech park / campus name (if applicable) |
| `founded_year` | Year founded |
| `funding_stage` | Latest funding stage |
| `total_funding_usd` | Total funding raised (USD) |
| `employees` | Employee count |
| `description` | Company description |
| `linkedin_id` | LinkedIn slug |
| `crunchbase_id` | Crunchbase slug |
| `ivc_id` | IVC Online ID |
| `finder_id` | StartupNationCentral Finder ID |
| `company_reg_id` | Israeli Companies Registrar ID (ח.פ) |
| `investors` | Investor list |
| `sources` | Which scrapers contributed this record |

---

## How Deduplication Works

1. **ID matching** — if `linkedin_id`, `crunchbase_id`, `ivc_id`, or `finder_id` match, records are merged.
2. **Domain matching** — normalised website domain (without `www.`).
3. **Fuzzy name matching** — Levenshtein similarity threshold 88/100 for remaining records.

When merging, non-empty fields are preferred; the `sources` field lists all contributing scrapers.

---

## Adding a New Source

1. Copy `sources/custom_example.py` → `sources/my_source.py`.
2. Edit `_parse_item()` to map your API/JSON fields.
3. Set `CUSTOM_SOURCE_JSON_URL` in `.env` (or pass `url=` from `SOURCE_MAP`).
4. Register in `main.py`:

```python
# ALL_SOURCES — add "my_source"
SOURCE_MAP["my_source"] = ("sources.my_source", "scrape", {})
```

5. Add a test under `tests/` that mocks HTTP (see `tests/test_custom_example.py`).

Run only your source:

```bash
python main.py --sources my_source --no-fuzzy
```

---

## Docker

```bash
docker build -t israel-tech-scraper .
docker run --rm -v "%cd%\data:/app/data" israel-tech-scraper

# With compose (mounts data/ and optional .env)
docker compose run --rm scraper
docker compose run --rm scraper --sources custom_example --no-fuzzy
```

---

## Tests & CI

Tests never call the real internet: `pytest.ini` sets `--disable-socket`, and HTTP is mocked with `responses` / `unittest.mock`.

```bash
pip install -r requirements-dev.txt
pytest
```

GitHub Actions (`.github/workflows/ci.yml`) runs `pytest` on every push/PR to `main` or `master`, then builds the Docker image.

---

## Push to GitHub

```bash
git init
git add .
git commit -m "Initial commit: scraper, Docker, CI tests"
git branch -M main
git remote add origin https://github.com/YOUR_USER/python_scrapper.git
git push -u origin main
```

---


## Requirements

- Python 3.11+
- `beautifulsoup4` — HTML parsing
- `playwright` — headless browser (Chromium) for JS-rendered pages
- `pytesseract` + `Pillow` — OCR from screenshots
- `pandas` + `openpyxl` — CSV / Excel export
- `thefuzz` + `python-Levenshtein` — fuzzy company name matching
- `colorlog` — coloured terminal logging
- `python-dotenv` — `.env` file support
