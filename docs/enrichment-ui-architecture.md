# Enrichment UI Architecture Proposal

## Goal

Turn the current Israel Tech Company Scraper from a CLI/export tool into a reusable enrichment source with a small UI for managing sources, running scraping jobs, reviewing results, and exposing company enrichment data through an API.

Current state:

- `main.py` is the CLI entry point.
- `SOURCE_MAP` in `main.py` defines available scraper modules.
- Each scraper returns a `list[dict]` company records.
- `utils/dedup.py` merges records using IDs, domain, normalized name, and optional fuzzy matching.
- Final output is exported to CSV and Excel.

Target state:

```text
UI
  -> FastAPI Backend
      -> Job API
      -> Company API
      -> Enrichment API
      -> Scraper Runner
          -> Source Modules
          -> Normalize
          -> Deduplicate
          -> Persist to DB
```

---

## Why This Refactor Is Needed

The current project is good as a CLI data collection script, but an enrichment source needs additional capabilities:

1. Persist results in a database, not only CSV/XLSX.
2. Track scraper jobs and their status.
3. Expose API endpoints for UI and other services.
4. Keep raw evidence per source.
5. Support confidence scoring for enrichment matches.
6. Allow source configuration from UI.
7. Make failures visible per source.

---

## Recommended Project Structure

```text
python_scraper/
├── app/
│   ├── main.py                      # FastAPI entry point
│   ├── routes/
│   │   ├── jobs.py                  # Run/status scraper jobs
│   │   ├── companies.py             # Query stored companies
│   │   └── enrichment.py            # Company enrichment search endpoint
│   └── schemas/
│       ├── jobs.py
│       ├── companies.py
│       └── enrichment.py
├── core/
│   ├── source_registry.py           # Source definitions, moved from main.py
│   ├── runner.py                    # Runs selected sources
│   ├── normalizer.py                # Normalizes raw records
│   ├── dedup_service.py             # Wrapper around utils.dedup
│   ├── enrichment_matcher.py        # Match by domain/name/IDs + confidence
│   └── models.py                    # Internal dataclasses
├── db/
│   ├── models.py                    # SQLAlchemy models
│   ├── repository.py                # DB access
│   ├── session.py
│   └── migrations/
├── worker/
│   └── job_worker.py                # Background execution logic
├── sources/
├── utils/
├── main.py                          # Existing CLI, refactored to call core.runner
└── docs/
    └── enrichment-ui-architecture.md
```

---

## Core Concepts

### Source Definition

Move source config from `main.py` into `core/source_registry.py`.

```python
from dataclasses import dataclass, field

@dataclass
class SourceDefinition:
    name: str
    module: str
    function: str = "scrape"
    requires_auth: bool = False
    source_type: str = "api"
    default_kwargs: dict = field(default_factory=dict)
    enabled_by_default: bool = True

SOURCE_MAP = {
    "techmap": SourceDefinition(
        name="techmap",
        module="sources.techmap_github",
        source_type="github_json",
        requires_auth=False,
    ),
    "spynation": SourceDefinition(
        name="spynation",
        module="sources.spynation_github",
        source_type="github_json",
        requires_auth=False,
    ),
    "tech_parks": SourceDefinition(
        name="tech_parks",
        module="sources.tech_parks",
        source_type="html",
        requires_auth=False,
    ),
    "startup_nation": SourceDefinition(
        name="startup_nation",
        module="sources.startup_nation",
        source_type="internal_api",
        requires_auth=True,
        enabled_by_default=False,
    ),
    "ivc": SourceDefinition(
        name="ivc",
        module="sources.ivc_online",
        source_type="playwright",
        requires_auth=False,
        enabled_by_default=False,
    ),
    "geektime": SourceDefinition(
        name="geektime",
        module="sources.geektime",
        source_type="xhr",
        requires_auth=False,
    ),
}
```

---

### Source Run Result

Current `_run_source()` returns only `list[dict]`. For UI and job tracking, return metadata too.

```python
from dataclasses import dataclass
from datetime import datetime

@dataclass
class SourceRunResult:
    source: str
    status: str
    records_count: int
    started_at: datetime
    finished_at: datetime | None = None
    error: str | None = None
    records: list[dict] | None = None
```

Statuses:

```text
pending
running
success
failed
skipped
```

---

### Scraper Job

A scraper job is one execution request from UI/API.

```text
Job
- id
- selected sources
- status
- use_cache
- fuzzy_dedup
- started_at
- finished_at
- raw_records_count
- unique_records_count
- error
```

Statuses:

```text
Pending
Running
Completed
CompletedWithErrors
Failed
Cancelled
```

---

## Database Model

Recommended PostgreSQL tables:

```sql
CREATE TABLE scraper_sources (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    source_type TEXT NOT NULL,
    requires_auth BOOLEAN NOT NULL DEFAULT FALSE,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE scraper_jobs (
    id UUID PRIMARY KEY,
    status TEXT NOT NULL,
    selected_sources TEXT[] NOT NULL,
    use_cache BOOLEAN NOT NULL DEFAULT FALSE,
    fuzzy_dedup BOOLEAN NOT NULL DEFAULT TRUE,
    raw_records_count INTEGER NOT NULL DEFAULT 0,
    unique_records_count INTEGER NOT NULL DEFAULT 0,
    error TEXT NULL,
    started_at TIMESTAMP NULL,
    finished_at TIMESTAMP NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE scraper_job_source_runs (
    id UUID PRIMARY KEY,
    job_id UUID NOT NULL REFERENCES scraper_jobs(id),
    source_name TEXT NOT NULL,
    status TEXT NOT NULL,
    records_count INTEGER NOT NULL DEFAULT 0,
    error TEXT NULL,
    started_at TIMESTAMP NULL,
    finished_at TIMESTAMP NULL
);

CREATE TABLE companies (
    id UUID PRIMARY KEY,
    name TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    website TEXT NULL,
    normalized_domain TEXT NULL,
    category TEXT NULL,
    city TEXT NULL,
    country TEXT NULL,
    description TEXT NULL,
    linkedin_id TEXT NULL,
    crunchbase_id TEXT NULL,
    ivc_id TEXT NULL,
    finder_id TEXT NULL,
    company_reg_id TEXT NULL,
    founded_year INTEGER NULL,
    employees TEXT NULL,
    total_funding_usd NUMERIC NULL,
    funding_stage TEXT NULL,
    sources TEXT[] NOT NULL DEFAULT '{}',
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE company_source_records (
    id UUID PRIMARY KEY,
    company_id UUID NULL REFERENCES companies(id),
    job_id UUID NULL REFERENCES scraper_jobs(id),
    source_name TEXT NOT NULL,
    raw_payload JSONB NOT NULL,
    normalized_payload JSONB NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
```

Indexes:

```sql
CREATE INDEX idx_companies_normalized_name ON companies(normalized_name);
CREATE INDEX idx_companies_normalized_domain ON companies(normalized_domain);
CREATE INDEX idx_companies_linkedin_id ON companies(linkedin_id);
CREATE INDEX idx_companies_crunchbase_id ON companies(crunchbase_id);
CREATE INDEX idx_companies_ivc_id ON companies(ivc_id);
CREATE INDEX idx_companies_finder_id ON companies(finder_id);
CREATE INDEX idx_company_source_records_source ON company_source_records(source_name);
CREATE INDEX idx_company_source_records_payload_gin ON company_source_records USING GIN(raw_payload);
```

---

## API Design

### Sources

```http
GET /api/sources
PATCH /api/sources/{sourceName}
```

Example response:

```json
[
  {
    "name": "techmap",
    "type": "github_json",
    "enabled": true,
    "requiresAuth": false,
    "lastRunStatus": "success",
    "lastRunRecords": 7700
  }
]
```

---

### Jobs

Create job:

```http
POST /api/jobs
```

Request:

```json
{
  "sources": ["techmap", "spynation", "tech_parks"],
  "useCache": false,
  "fuzzyDedup": false
}
```

Response:

```json
{
  "jobId": "9e92c7dc-6b4a-49ec-b8fa-0d0d2ed7724f",
  "status": "Pending"
}
```

Get status:

```http
GET /api/jobs/{jobId}
```

Response:

```json
{
  "jobId": "9e92c7dc-6b4a-49ec-b8fa-0d0d2ed7724f",
  "status": "Completed",
  "rawRecordsCount": 9459,
  "uniqueRecordsCount": 8903,
  "sourceRuns": [
    {
      "source": "techmap",
      "status": "success",
      "recordsCount": 7700
    },
    {
      "source": "spynation",
      "status": "success",
      "recordsCount": 1759
    }
  ]
}
```

---

### Companies

```http
GET /api/companies?search=wix&source=techmap&city=Tel Aviv&page=1&pageSize=50
GET /api/companies/{companyId}
```

Company response:

```json
{
  "id": "...",
  "name": "Wix",
  "website": "https://www.wix.com",
  "category": "Software",
  "city": "Tel Aviv",
  "country": "Israel",
  "sources": ["techmap", "startup_nation", "ivc"],
  "sourceRecords": [
    {
      "source": "techmap",
      "rawPayload": {}
    }
  ]
}
```

---

### Enrichment

Main endpoint for other services:

```http
POST /api/enrichment/company/search
```

Request:

```json
{
  "name": "Wix",
  "website": "wix.com",
  "linkedinId": null,
  "country": "Israel"
}
```

Response:

```json
{
  "matched": true,
  "confidence": 0.98,
  "matchType": "domain",
  "company": {
    "name": "Wix",
    "website": "https://www.wix.com",
    "category": "Software",
    "city": "Tel Aviv",
    "country": "Israel",
    "sources": ["techmap", "startup_nation"]
  },
  "evidence": [
    {
      "source": "techmap",
      "reason": "domain_exact_match"
    },
    {
      "source": "startup_nation",
      "reason": "same_company_name"
    }
  ]
}
```

---

## Confidence Scoring

Recommended initial scoring:

```text
LinkedIn ID exact match:       0.98
Crunchbase ID exact match:    0.98
IVC/Finder ID exact match:    0.97
Website domain exact match:   0.96
Exact normalized name:        0.90
Fuzzy name >= 95:             0.85
Fuzzy name 90-94:             0.78
Fuzzy name 85-89:             0.68
Name + same city:             +0.05
Name + multiple sources:      +0.05
```

Rules:

- Auto-accept matches >= 0.90.
- Return review-needed for 0.75-0.89.
- Treat below 0.75 as weak/no match.

Example response for weak match:

```json
{
  "matched": false,
  "reviewNeeded": true,
  "confidence": 0.78,
  "candidates": [
    {
      "name": "Wix.com Ltd",
      "confidence": 0.78,
      "reason": "fuzzy_name_match"
    }
  ]
}
```

---

## UI Screens

### 1. Dashboard

Cards:

```text
Total Companies
Sources Enabled
Last Successful Run
New Companies This Week
Failed Sources
Duplicates Merged
```

---

### 2. Sources Management

Table:

```text
Source | Enabled | Type | Requires Auth | Last Run | Status | Records | Actions
```

Actions:

```text
Run source
Enable/disable
View last logs
View raw records
```

---

### 3. Run Scraper Job

Form:

```text
Sources: multi-select
Use cache: checkbox
Fuzzy dedup: checkbox
Run mode: DB only / DB + CSV / DB + CSV + Excel
```

---

### 4. Jobs

Table:

```text
Job ID | Status | Sources | Started | Finished | Raw | Unique | Error
```

Clicking a job opens source-level details.

---

### 5. Companies

Searchable grid:

```text
Name | Website | Category | City | Country | Sources | Updated At
```

Filters:

```text
Source
City
Country
Category
Has website
Has LinkedIn
```

---

### 6. Company Details

Sections:

```text
Merged profile
Source evidence
Raw source records
Match history
Manual corrections
```

---

## Implementation Phases

### Phase 1 — Refactor without changing behavior

- Move `SOURCE_MAP` and `ALL_SOURCES` to `core/source_registry.py`.
- Move `_run_source()` to `core/runner.py`.
- Keep CLI behavior exactly the same.
- Add `SourceRunResult`.

### Phase 2 — Add FastAPI

- Add `app/main.py`.
- Add `/api/sources`.
- Add `/api/jobs`.
- Initially run jobs synchronously for simplicity.

### Phase 3 — Add database

- Add PostgreSQL support with SQLAlchemy.
- Store jobs, source runs, raw records, and companies.
- Keep CSV/XLSX export as optional.

### Phase 4 — Add enrichment endpoint

- Implement `core/enrichment_matcher.py`.
- Match by IDs, domain, exact name, fuzzy name.
- Return confidence and evidence.

### Phase 5 — Add UI

Recommended frontend:

- React + Vite for proper UI.
- Or simple FastAPI Jinja templates for very fast MVP.

For MVP, Jinja is enough. For a real product-like UI, use React.

### Phase 6 — Background jobs

Options:

- Simple: FastAPI `BackgroundTasks`.
- Better: Celery + Redis.
- If aligned with your .NET architecture: RabbitMQ worker pattern.

---

## MVP Recommendation

Start with this minimal version:

```text
FastAPI backend
PostgreSQL database
Simple HTML/Jinja UI
Synchronous or background task scraper execution
One enrichment search endpoint
```

MVP endpoints:

```http
GET  /api/sources
POST /api/jobs
GET  /api/jobs/{jobId}
GET  /api/companies
GET  /api/companies/{companyId}
POST /api/enrichment/company/search
```

MVP UI pages:

```text
/dashboard
/sources
/jobs
/companies
/companies/{id}
```

---

## Notes for Production Use

- Respect robots.txt and source terms of service.
- Add rate limiting per source.
- Add user-agent configuration.
- Keep raw records for auditability.
- Never auto-apply low-confidence enrichment data.
- Add manual review for fuzzy matches.
- Track source freshness.
- Track when a company disappeared from a source.
- Add retry policy for temporary source failures.
- Add DLQ-like handling for broken source records.

---

## Suggested Next Step

Create these files first:

```text
core/source_registry.py
core/models.py
core/runner.py
app/main.py
app/routes/sources.py
app/routes/jobs.py
app/routes/enrichment.py
```

Then refactor `main.py` to call `core.runner` instead of owning the orchestration logic directly.
