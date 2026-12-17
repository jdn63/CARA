"""
County-Specific Strategic Health Domain Module (v30.8)

Replaces the legacy statewide weekly NSSP respiratory signal (which compressed
all 72 counties into 0.32-0.38 and drifted with the viewing week) with a
strategic, county-specific, viewing-date-invariant health preparedness score
built from five county-level public health indicators:

  1. Chronic Disease Burden (30%):
     CDC PLACES (2023, age-adjusted prevalence, 72/72 WI counties) mean
     Wisconsin percentile across four severe-outcome conditions:
     COPD, Diabetes, Coronary Heart Disease (CHD), and Current Asthma.
  2. Childhood MMR Vaccination Gap (20%):
     WI DHS Wisconsin Immunization Registry (WIR, 72/72 WI counties).
     Lower MMR coverage = higher outbreak risk (inverted percentile).
  3. Primary Care Capacity Gap (20%):
     County Health Rankings 2025 (primary care physicians per 100,000,
     70/72 WI counties). Fewer providers = lower surge capacity (inverted).
  4. Seasonal Flu Vaccination Gap (15%):
     County Health Rankings 2025 / BRFSS (71/72 WI counties).
     Lower flu uptake = higher respiratory risk (inverted).
  5. Older Adult Population Share, Age 65+ (15%):
     US Census ACS 5-Year (`data/census/wisconsin_demographics.csv`,
     72/72 WI counties). Higher share 65+ = higher severe-illness burden.

Missing indicators for any county are cleanly excluded with remaining
indicator weights renormalized (no fabricated defaults). The resulting
county scores are placed on the 72-county Wisconsin midpoint percentile
scale (0-1). Weekly CDC NSSP/NNDSS/NHSN signals remain available on the
dashboard strictly as clearly labeled informational context and do NOT
move the domain score.

Cache-only invariant:
- Request paths NEVER make external HTTP calls. They read from the in-memory
  cache, shared persistent cache, or committed snapshot
  (`data/health/wisconsin_county_health_indicators.json`).
- External fetches run only via `refresh_county_health_indicators()`.
"""

from __future__ import annotations

import csv
import json
import logging
import os
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import requests

from utils.percentile_scale import (
    WI_72_COUNTIES,
    midpoint_percentiles,
    normalize_county_name,
)
from utils.persistent_cache import (
    get_from_persistent_cache,
    set_in_persistent_cache,
)

logger = logging.getLogger(__name__)

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAPSHOT_PATH = os.path.join(
    ROOT_DIR, "data", "health", "wisconsin_county_health_indicators.json"
)
DEMOGRAPHICS_CSV_PATH = os.path.join(
    ROOT_DIR, "data", "census", "wisconsin_demographics.csv"
)

CACHE_KEY = "county_health_indicators_statewide_v1"
CACHE_EXPIRY_DAYS = 30

CDC_PLACES_URL = (
    "https://data.cdc.gov/resource/swc5-untb.json"
    "?$where=stateabbr='WI' AND data_value_type='Age-adjusted prevalence' "
    "AND measureid in ('COPD','DIABETES','CHD','CASTHMA')"
    "&$limit=1000"
)

# Documented indicator weights within the Strategic Health domain
INDICATOR_WEIGHTS = {
    "chronic_disease_burden": 0.30,
    "mmr_vaccination_gap": 0.20,
    "primary_care_gap": 0.20,
    "flu_vaccination_gap": 0.15,
    "older_adult_share_65plus": 0.15,
}

_mem_lock = threading.Lock()
_mem_cache: Optional[Dict[str, Any]] = None


def invalidate_county_health_cache() -> None:
    global _mem_cache
    with _mem_lock:
        _mem_cache = None


def _load_snapshot_from_disk() -> Optional[Dict[str, Any]]:
    if not os.path.exists(SNAPSHOT_PATH):
        return None
    try:
        with open(SNAPSHOT_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and isinstance(data.get("counties"), dict):
            return data
    except Exception as exc:
        logger.warning("Failed to read county health snapshot %s: %s", SNAPSHOT_PATH, exc)
    return None


def _save_snapshot_to_disk(payload: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(SNAPSHOT_PATH), exist_ok=True)
    tmp_path = SNAPSHOT_PATH + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True)
    os.replace(tmp_path, SNAPSHOT_PATH)


def load_county_health_dataset() -> Optional[Dict[str, Any]]:
    """Load the statewide county health dataset with zero network I/O."""
    global _mem_cache
    with _mem_lock:
        if _mem_cache is not None:
            return _mem_cache

    cached = get_from_persistent_cache(CACHE_KEY)
    if isinstance(cached, dict) and isinstance(cached.get("counties"), dict):
        with _mem_lock:
            _mem_cache = cached
        return cached

    disk = _load_snapshot_from_disk()
    if disk is not None:
        with _mem_lock:
            _mem_cache = disk
        return disk

    return None


def _load_elderly_pct_from_csv() -> Dict[str, Optional[float]]:
    out: Dict[str, Optional[float]] = {}
    if not os.path.exists(DEMOGRAPHICS_CSV_PATH):
        return out
    try:
        with open(DEMOGRAPHICS_CSV_PATH, "r", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                cname = normalize_county_name(row.get("county_name") or "")
                if cname in WI_72_COUNTIES:
                    try:
                        out[cname] = float(row["elderly_percentage"])
                    except (TypeError, ValueError, KeyError):
                        out[cname] = None
    except Exception as exc:
        logger.warning("Failed reading demographics CSV: %s", exc)
    return out


def fetch_cdc_places_chronic_disease(timeout: int = 25) -> Dict[str, Dict[str, Any]]:
    """Fetch age-adjusted COPD, Diabetes, CHD, and Asthma prevalence for all 72 WI counties."""
    resp = requests.get(
        CDC_PLACES_URL,
        timeout=timeout,
        headers={"User-Agent": "CARA-PublicHealth-WI/3.8"},
    )
    resp.raise_for_status()
    rows = resp.json()
    out: Dict[str, Dict[str, Any]] = {}
    year_seen: Optional[str] = None
    for row in rows:
        cname = normalize_county_name(row.get("locationname") or "")
        if cname not in WI_72_COUNTIES:
            continue
        mid = str(row.get("measureid") or "").upper()
        try:
            val = float(row.get("data_value"))
        except (TypeError, ValueError):
            continue
        yr = str(row.get("year") or "")
        if yr and (year_seen is None or yr > year_seen):
            year_seen = yr
        rec = out.setdefault(cname, {"year": yr})
        rec[mid.lower()] = val
        if yr:
            rec["year"] = yr
    return out


def _collect_existing_cached_health_inputs() -> Dict[str, Dict[str, Optional[float]]]:
    """Read already-cached WI DHS MMR, CHR flu vaccination, and CHR primary care per 100k."""
    from utils.strategic_baseline import _get_county_vulnerability_inputs

    out: Dict[str, Dict[str, Optional[float]]] = {}
    for county in WI_72_COUNTIES:
        try:
            inp = _get_county_vulnerability_inputs(county) or {}
        except Exception:
            inp = {}
        out[county] = {
            "mmr_rate_pct": inp.get("mmr_rate_pct"),
            "flu_vax_pct": inp.get("flu_vax_pct"),
            "primary_care_per_100k": inp.get("primary_care_per_100k"),
        }
    return out


def build_county_health_payload(
    places_by_county: Dict[str, Dict[str, Any]],
    cached_inputs: Dict[str, Dict[str, Optional[float]]],
    elderly_pct_by_county: Dict[str, Optional[float]],
) -> Dict[str, Any]:
    """Compute Wisconsin midpoint percentiles for all 5 county health indicators."""
    copd_raw = {c: (places_by_county.get(c) or {}).get("copd") for c in WI_72_COUNTIES}
    diab_raw = {c: (places_by_county.get(c) or {}).get("diabetes") for c in WI_72_COUNTIES}
    chd_raw = {c: (places_by_county.get(c) or {}).get("chd") for c in WI_72_COUNTIES}
    asthma_raw = {c: (places_by_county.get(c) or {}).get("casthma") for c in WI_72_COUNTIES}

    copd_pct = midpoint_percentiles(copd_raw)
    diab_pct = midpoint_percentiles(diab_raw)
    chd_pct = midpoint_percentiles(chd_raw)
    asthma_pct = midpoint_percentiles(asthma_raw)

    chronic_raw: Dict[str, Optional[float]] = {}
    for c in WI_72_COUNTIES:
        vals = [v for v in (copd_pct[c], diab_pct[c], chd_pct[c], asthma_pct[c]) if v is not None]
        chronic_raw[c] = (sum(vals) / len(vals)) if vals else None
    chronic_pct = midpoint_percentiles(chronic_raw)

    # Protective indicators are negated before percentile ranking so lower
    # coverage / fewer providers -> higher risk percentile.
    mmr_gap_pct = midpoint_percentiles({
        c: (-float(v) if (v := (cached_inputs.get(c) or {}).get("mmr_rate_pct")) is not None else None)
        for c in WI_72_COUNTIES
    })
    flu_gap_pct = midpoint_percentiles({
        c: (-float(v) if (v := (cached_inputs.get(c) or {}).get("flu_vax_pct")) is not None else None)
        for c in WI_72_COUNTIES
    })
    pcp_gap_pct = midpoint_percentiles({
        c: (-float(v) if (v := (cached_inputs.get(c) or {}).get("primary_care_per_100k")) is not None else None)
        for c in WI_72_COUNTIES
    })
    elderly_pct = midpoint_percentiles({
        c: elderly_pct_by_county.get(c) for c in WI_72_COUNTIES
    })

    raw_composite: Dict[str, Optional[float]] = {}
    counties_out: Dict[str, Dict[str, Any]] = {}

    places_years = sorted({
        str((places_by_county.get(c) or {}).get("year"))
        for c in WI_72_COUNTIES
        if (places_by_county.get(c) or {}).get("year")
    })
    places_year_label = places_years[-1] if places_years else "2023"

    for c in WI_72_COUNTIES:
        comp_map = {
            "chronic_disease_burden": chronic_pct.get(c),
            "mmr_vaccination_gap": mmr_gap_pct.get(c),
            "primary_care_gap": pcp_gap_pct.get(c),
            "flu_vaccination_gap": flu_gap_pct.get(c),
            "older_adult_share_65plus": elderly_pct.get(c),
        }
        avail_w = sum(INDICATOR_WEIGHTS[k] for k, v in comp_map.items() if v is not None)
        if avail_w > 0:
            score = sum(
                (INDICATOR_WEIGHTS[k] / avail_w) * float(v)
                for k, v in comp_map.items()
                if v is not None
            )
        else:
            score = None
        raw_composite[c] = score

        ci = cached_inputs.get(c) or {}
        pl = places_by_county.get(c) or {}
        counties_out[c] = {
            "county": c,
            "raw_health_score": round(score, 4) if score is not None else None,
            "indicators_available": sum(1 for v in comp_map.values() if v is not None),
            "indicators_total": len(INDICATOR_WEIGHTS),
            "indicator_percentiles": {
                k: (round(v, 4) if v is not None else None) for k, v in comp_map.items()
            },
            "metrics": {
                "copd_pct": pl.get("copd"),
                "diabetes_pct": pl.get("diabetes"),
                "chd_pct": pl.get("chd"),
                "asthma_pct": pl.get("casthma"),
                "places_year": pl.get("year") or places_year_label,
                "mmr_rate_pct": ci.get("mmr_rate_pct"),
                "flu_vax_pct": ci.get("flu_vax_pct"),
                "primary_care_per_100k": ci.get("primary_care_per_100k"),
                "elderly_65plus_pct": elderly_pct_by_county.get(c),
            },
        }

    final_pct = midpoint_percentiles(raw_composite)
    for c in WI_72_COUNTIES:
        p = final_pct.get(c)
        counties_out[c]["health_percentile"] = round(p, 4) if p is not None else None

    return {
        "schema_version": "v30.8",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "indicator_weights": INDICATOR_WEIGHTS,
        "sources": {
            "cdc_places": {
                "name": "CDC PLACES County Chronic Disease Prevalence (COPD, Diabetes, CHD, Asthma)",
                "year": places_year_label,
                "coverage_counties": sum(1 for c in WI_72_COUNTIES if chronic_raw[c] is not None),
            },
            "wi_dhs_wir_mmr": {
                "name": "WI DHS Wisconsin Immunization Registry (WIR) Childhood MMR Coverage",
                "year": "2024-2025",
                "coverage_counties": sum(1 for c in WI_72_COUNTIES if (cached_inputs.get(c) or {}).get("mmr_rate_pct") is not None),
            },
            "chr_flu_and_pcp": {
                "name": "County Health Rankings 2025 (Flu Vaccination & Primary Care Physicians per 100k)",
                "year": "2025",
                "coverage_counties_flu": sum(1 for c in WI_72_COUNTIES if (cached_inputs.get(c) or {}).get("flu_vax_pct") is not None),
                "coverage_counties_pcp": sum(1 for c in WI_72_COUNTIES if (cached_inputs.get(c) or {}).get("primary_care_per_100k") is not None),
            },
            "census_acs_65plus": {
                "name": "US Census ACS 5-Year Share of Residents Age 65+",
                "year": "2023",
                "coverage_counties": sum(1 for c in WI_72_COUNTIES if elderly_pct_by_county.get(c) is not None),
            },
        },
        "counties": counties_out,
    }


def refresh_county_health_indicators(save_snapshot: bool = True) -> Dict[str, Any]:
    """Fetch fresh CDC PLACES + combine with cached WI DHS MMR, CHR, and Census 65+."""
    places = fetch_cdc_places_chronic_disease()
    cached_inputs = _collect_existing_cached_health_inputs()
    elderly = _load_elderly_pct_from_csv()
    payload = build_county_health_payload(places, cached_inputs, elderly)

    set_in_persistent_cache(CACHE_KEY, payload, expiry_days=CACHE_EXPIRY_DAYS)
    if save_snapshot:
        _save_snapshot_to_disk(payload)
    invalidate_county_health_cache()
    return payload


def get_county_strategic_health(county_name: str) -> Optional[Dict[str, Any]]:
    """Return strategic county health indicators and score (cache/snapshot only)."""
    canon = normalize_county_name(county_name)
    dataset = load_county_health_dataset()
    if not dataset:
        return None
    rec = dataset.get("counties", {}).get(canon)
    if not isinstance(rec, dict):
        return None
    out = dict(rec)
    out["sources"] = dataset.get("sources", {})
    out["indicator_weights"] = dataset.get("indicator_weights", INDICATOR_WEIGHTS)
    out["generated_at"] = dataset.get("generated_at")
    return out
