"""
Deduplication engine.
Merges company records from multiple sources using:
1. Exact-match on known IDs (linkedin_id, crunchbase_id, ivc_id, finder_id)
2. Exact-match on normalised website domain
3. Fuzzy-match on company name (threshold configurable)

The result is a single dict per unique company with a 'sources' list
showing which scrapers contributed data.
"""
import logging
import re
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

try:
    from thefuzz import fuzz
    _FUZZ_AVAILABLE = True
except ImportError:
    _FUZZ_AVAILABLE = False
    logger.warning("[dedup] thefuzz not installed — fuzzy name matching disabled.")

FUZZY_THRESHOLD = 88  # 0-100; lower = more aggressive merging


# --------------------------------------------------------------------------- #
# Normalisation helpers                                                         #
# --------------------------------------------------------------------------- #

def _norm_name(name: str) -> str:
    """Lower-case, strip punctuation/suffixes used to normalise company names."""
    if not name:
        return ""
    name = name.lower().strip()
    # Remove common suffixes
    for suffix in (
        " ltd", " limited", " inc", " incorporated", " corp", " corporation",
        " llc", " gmbh", " bv", " sa", " plc", " ag", " co.", " co",
        " technologies", " technology", " tech", " systems", " software",
        " solutions", " services", " group", " labs", " lab",
    ):
        if name.endswith(suffix):
            name = name[: -len(suffix)]
    name = re.sub(r"[^a-z0-9]", "", name)  # keep only alphanumeric
    return name


def _norm_domain(url: str) -> str:
    """Extract root domain from a URL string."""
    if not url:
        return ""
    url = url.strip().lower()
    if not url.startswith("http"):
        url = "https://" + url
    try:
        host = urlparse(url).netloc or urlparse(url).path
        # Strip www.
        host = re.sub(r"^www\.", "", host)
        # Keep only domain+TLD
        return host.split("/")[0]
    except Exception:
        return ""


def _norm_id(val: str | None) -> str:
    return (val or "").strip().lower()


# --------------------------------------------------------------------------- #
# Merging logic                                                                 #
# --------------------------------------------------------------------------- #

def _merge(base: dict, other: dict) -> dict:
    """Merge *other* into *base*, preferring non-empty values."""
    merged = dict(base)
    for key, val in other.items():
        if key == "source":
            continue
        if key == "sources":
            continue
        existing = merged.get(key)
        if not existing and val:
            merged[key] = val
    # Merge sources list
    sources = set(merged.get("sources") or [])
    sources.add(other.get("source", "unknown"))
    sources.add(base.get("source", "unknown"))
    sources.discard("unknown")
    merged["sources"] = sorted(sources)
    return merged


def deduplicate(records: list[dict], fuzzy: bool = True) -> list[dict]:
    """
    Deduplicate a flat list of company dicts.
    Returns a deduplicated list sorted by company name.
    """
    logger.info("[dedup] Input records: %d", len(records))

    # Normalise each record
    for r in records:
        r["_norm_name"] = _norm_name(r.get("name", ""))
        r["_norm_domain"] = _norm_domain(r.get("website", ""))
        r["_li"] = _norm_id(r.get("linkedin_id"))
        r["_cb"] = _norm_id(r.get("crunchbase_id"))
        r["_ivc"] = _norm_id(r.get("ivc_id"))
        r["_finder"] = _norm_id(r.get("finder_id"))
        r["sources"] = [r.get("source", "unknown")]

    # Index by IDs for O(1) lookup
    idx_li: dict[str, int] = {}
    idx_cb: dict[str, int] = {}
    idx_ivc: dict[str, int] = {}
    idx_finder: dict[str, int] = {}
    idx_domain: dict[str, int] = {}
    idx_name: dict[str, int] = {}

    deduped: list[dict] = []

    def _find_existing(r: dict) -> int | None:
        """Return index of matching record in deduped, or None."""
        if r["_li"] and r["_li"] in idx_li:
            return idx_li[r["_li"]]
        if r["_cb"] and r["_cb"] in idx_cb:
            return idx_cb[r["_cb"]]
        if r["_ivc"] and r["_ivc"] in idx_ivc:
            return idx_ivc[r["_ivc"]]
        if r["_finder"] and r["_finder"] in idx_finder:
            return idx_finder[r["_finder"]]
        if r["_norm_domain"] and r["_norm_domain"] in idx_domain:
            return idx_domain[r["_norm_domain"]]
        if r["_norm_name"] and r["_norm_name"] in idx_name:
            return idx_name[r["_norm_name"]]
        return None

    def _register(r: dict, idx: int):
        if r["_li"]:
            idx_li[r["_li"]] = idx
        if r["_cb"]:
            idx_cb[r["_cb"]] = idx
        if r["_ivc"]:
            idx_ivc[r["_ivc"]] = idx
        if r["_finder"]:
            idx_finder[r["_finder"]] = idx
        if r["_norm_domain"]:
            idx_domain[r["_norm_domain"]] = idx
        if r["_norm_name"]:
            idx_name[r["_norm_name"]] = idx

    for r in records:
        existing_idx = _find_existing(r)
        if existing_idx is not None:
            deduped[existing_idx] = _merge(deduped[existing_idx], r)
            _register(deduped[existing_idx], existing_idx)
        else:
            new_idx = len(deduped)
            deduped.append(r)
            _register(r, new_idx)

    # Optional second pass: fuzzy name matching for stragglers
    if fuzzy and _FUZZ_AVAILABLE:
        logger.info("[dedup] Running fuzzy pass on %d records…", len(deduped))
        names = [r["_norm_name"] for r in deduped]
        merged_flags = [False] * len(deduped)

        final: list[dict] = []
        for i, r in enumerate(deduped):
            if merged_flags[i]:
                continue
            base = r
            for j in range(i + 1, len(deduped)):
                if merged_flags[j]:
                    continue
                if not names[i] or not names[j]:
                    continue
                score = fuzz.ratio(names[i], names[j])
                if score >= FUZZY_THRESHOLD:
                    base = _merge(base, deduped[j])
                    merged_flags[j] = True
            final.append(base)
        deduped = final
        logger.info("[dedup] After fuzzy pass: %d records", len(deduped))

    # Clean up internal fields
    output_fields = (
        "name", "description", "website", "linkedin_id", "crunchbase_id",
        "ivc_id", "finder_id", "category", "city", "country", "founded_year",
        "funding_stage", "total_funding_usd", "employees", "investors",
        "is_multinational", "is_active", "company_reg_id", "size",
        "open_jobs", "lat", "lon", "tech_park", "sources",
    )
    result = []
    for r in deduped:
        clean = {k: r.get(k, "") for k in output_fields}
        if isinstance(clean["sources"], list):
            clean["sources"] = "; ".join(clean["sources"])
        if clean["name"]:  # skip empty names
            result.append(clean)

    result.sort(key=lambda x: (x.get("name") or "").lower())
    logger.info("[dedup] Final unique companies: %d", len(result))
    return result
