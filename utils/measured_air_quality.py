"""
Measured Air Quality Data Module (v30.7)

Replaces the legacy hand-typed 9-county baselines and seasonal viewing-date
multipliers with real, measured county-level data for all 72 Wisconsin counties:

1. NOAA NESDIS Hazard Mapping System (HMS) Wildfire Smoke Polygons (2016-2025+):
   Daily satellite-verified Light, Medium, and Heavy wildfire smoke plumes
   spatially intersected with all 72 Wisconsin county boundaries. Provides
   recent 5-year smoke burden and 5-year vs prior 5-year climate trend for
   every Wisconsin county (100% statewide coverage, including rural counties).

2. EPA AirData Pre-Generated Annual AQI by County (2016-2025+):
   Official ground-monitored annual AQI summaries (Unhealthy for Sensitive
   Groups + Unhealthy days, 90th percentile AQI, Max AQI, Days PM2.5,
   Days Ozone) for all monitored Wisconsin counties (~29 of 72 counties).
   Unmonitored counties are explicitly marked as having no EPA ground monitor
   rather than receiving fabricated fallback values.

Cache-only invariant:
- User-facing request paths NEVER make external HTTP calls. They read from
  the shared persistent cache or the committed snapshot file
  (data/air_quality/wisconsin_measured_air_quality.json).
- If neither cache nor snapshot has data for a county, functions return None
  so the UI renders "Data unavailable" instead of a made-up number.
- External fetches run only via refresh_measured_air_quality() (scheduler or
  explicit CLI refresh).
"""

from __future__ import annotations

import csv
import io
import json
import logging
import os
import re
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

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

SNAPSHOT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data",
    "air_quality",
    "wisconsin_measured_air_quality.json",
)
COUNTIES_GEOJSON_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data",
    "tribal",
    "wisconsin_counties.geojson",
)

CACHE_KEY = "measured_air_quality_statewide_v1"
CACHE_TTL_SECONDS = 86400 * 30  # 30 days

EPA_AIRDATA_URL = "https://aqs.epa.gov/aqsweb/airdata/annual_aqi_by_county_{year}.zip"
NOAA_HMS_BASE_URL = "https://satepsanone.nesdis.noaa.gov/pub/FIRE/web/HMS/Smoke_Polygons/Shapefile"

# Default 10-year window for strategic baseline + 5-year climate trend
DEFAULT_START_YEAR = 2016
DEFAULT_END_YEAR = 2025

# Severity weights for HMS smoke plumes (heavy surface-impacting plumes count most)
HMS_WEIGHT_HEAVY = 1.0
HMS_WEIGHT_MEDIUM = 0.5
HMS_WEIGHT_LIGHT = 0.15

_mem_lock = threading.Lock()
_mem_cache: Optional[Dict[str, Any]] = None


def _load_snapshot_from_disk() -> Optional[Dict[str, Any]]:
    if not os.path.exists(SNAPSHOT_PATH):
        return None
    try:
        with open(SNAPSHOT_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and isinstance(data.get("counties"), dict):
            return data
    except Exception as exc:
        logger.warning("Failed to read measured air quality snapshot %s: %s", SNAPSHOT_PATH, exc)
    return None


def _save_snapshot_to_disk(payload: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(SNAPSHOT_PATH), exist_ok=True)
    tmp_path = SNAPSHOT_PATH + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True)
    os.replace(tmp_path, SNAPSHOT_PATH)


def invalidate_measured_air_quality_cache() -> None:
    """Clear the in-memory measured air quality cache (used after refresh or in tests)."""
    global _mem_cache
    with _mem_lock:
        _mem_cache = None


def load_measured_air_quality_dataset() -> Optional[Dict[str, Any]]:
    """Load the statewide measured air quality dataset without any network I/O.

    Lookup order:
      1. Process in-memory cache
      2. Shared persistent cache (Postgres/file)
      3. Committed snapshot file (data/air_quality/wisconsin_measured_air_quality.json)
    Returns None if unavailable (no fabricated fallback).
    """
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


def _safe_int(val: Any) -> int:
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return 0


def fetch_epa_airdata_years(
    years: List[int],
    timeout: int = 20,
) -> Dict[str, Dict[str, Dict[str, int]]]:
    """Fetch EPA AirData annual_aqi_by_county_YYYY.zip for Wisconsin across years.

    Returns {county_name: {str(year): {days_with_aqi, usg_days, unhealthy_days,
             very_unhealthy_days, hazardous_days, usg_plus_days, max_aqi,
             p90_aqi, median_aqi, days_pm25, days_ozone}}}.
    """
    result: Dict[str, Dict[str, Dict[str, int]]] = {}
    session = requests.Session()
    session.headers.update({"User-Agent": "CARA-PublicHealth-WI/3.7"})

    for year in years:
        url = EPA_AIRDATA_URL.format(year=year)
        try:
            resp = session.get(url, timeout=timeout)
            if resp.status_code != 200:
                logger.warning("EPA AirData %s returned HTTP %s", year, resp.status_code)
                continue
            with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
                csv_name = zf.namelist()[0]
                reader = csv.DictReader(io.TextIOWrapper(zf.open(csv_name), encoding="utf-8-sig"))
                for row in reader:
                    if (row.get("State") or "").strip() != "Wisconsin":
                        continue
                    county = normalize_county_name(row.get("County") or "")
                    if county not in WI_72_COUNTIES:
                        continue
                    usg = _safe_int(row.get("Unhealthy for Sensitive Groups Days"))
                    unh = _safe_int(row.get("Unhealthy Days"))
                    vunh = _safe_int(row.get("Very Unhealthy Days"))
                    haz = _safe_int(row.get("Hazardous Days"))
                    result.setdefault(county, {})[str(year)] = {
                        "days_with_aqi": _safe_int(row.get("Days with AQI")),
                        "good_days": _safe_int(row.get("Good Days")),
                        "moderate_days": _safe_int(row.get("Moderate Days")),
                        "usg_days": usg,
                        "unhealthy_days": unh,
                        "very_unhealthy_days": vunh,
                        "hazardous_days": haz,
                        "usg_plus_days": usg + unh + vunh + haz,
                        "max_aqi": _safe_int(row.get("Max AQI")),
                        "p90_aqi": _safe_int(row.get("90th Percentile AQI")),
                        "median_aqi": _safe_int(row.get("Median AQI")),
                        "days_pm25": _safe_int(row.get("Days PM2.5")),
                        "days_ozone": _safe_int(row.get("Days Ozone")),
                    }
        except Exception as exc:
            logger.warning("Failed fetching EPA AirData for %s: %s", year, exc)

    return result


def _list_hms_month_files(session: requests.Session, year: int, month: int) -> List[str]:
    url = f"{NOAA_HMS_BASE_URL}/{year}/{month:02d}/"
    try:
        r = session.get(url, timeout=15)
        if r.status_code != 200:
            return []
        files = sorted(set(re.findall(r'href="(hms_smoke\d{8}\.zip)"', r.text)))
        return [url + f for f in files]
    except Exception:
        return []


def fetch_noaa_hms_smoke_years(
    years: List[int],
    max_workers: int = 20,
) -> Tuple[Dict[str, Dict[str, Dict[str, Any]]], Dict[str, int]]:
    """Fetch NOAA HMS daily wildfire smoke polygons and count WI county smoke days.

    For each day and county, records the highest smoke density intersecting that
    county on that day (Heavy > Medium > Light) so overlapping satellite passes
    never double-count a single day.

    Returns:
      - {county_name: {str(year): {light_days, medium_days, heavy_days,
         any_smoke_days, weighted_smoke_days}}}
      - {str(year): days_processed_count}
    """
    import geopandas as gpd

    counties_gdf = gpd.read_file(COUNTIES_GEOJSON_PATH).to_crs("EPSG:4326")
    counties_gdf["canon_name"] = counties_gdf["NAME"].apply(normalize_county_name)
    counties_gdf = counties_gdf[counties_gdf["canon_name"].isin(WI_72_COUNTIES)].copy()
    counties_gdf = counties_gdf[["canon_name", "geometry"]].reset_index(drop=True)
    # Build spatial index once on WI counties
    _ = counties_gdf.sindex
    wi_bounds = tuple(counties_gdf.total_bounds)  # (minx, miny, maxx, maxy)

    # Pre-initialize zero counts for all 72 counties x all years
    counts: Dict[str, Dict[str, Dict[str, int]]] = {
        c: {
            str(y): {"light_days": 0, "medium_days": 0, "heavy_days": 0}
            for y in years
        }
        for c in WI_72_COUNTIES
    }
    days_processed: Dict[str, int] = {str(y): 0 for y in years}

    density_rank = {"Light": 1, "Medium": 2, "Heavy": 3}

    session = requests.Session()
    session.headers.update({"User-Agent": "CARA-PublicHealth-WI/3.7"})

    # List all daily zip URLs across requested years
    all_urls: List[Tuple[int, str]] = []
    month_jobs = [(y, m) for y in years for m in range(1, 13)]
    with ThreadPoolExecutor(max_workers=16) as pool:
        futs = {pool.submit(_list_hms_month_files, session, y, m): (y, m) for y, m in month_jobs}
        for fut in as_completed(futs):
            y, _m = futs[fut]
            for u in fut.result():
                all_urls.append((y, u))

    logger.info("NOAA HMS: found %d daily smoke archives across %d years", len(all_urls), len(years))

    def _process_one_day(year_url: Tuple[int, str]) -> Tuple[int, Dict[str, int]]:
        yr, url = year_url
        try:
            r = session.get(url, timeout=20)
            if r.status_code != 200 or not r.content:
                return yr, {}
            smoke = gpd.read_file(io.BytesIO(r.content), bbox=wi_bounds)
            if smoke.empty or "Density" not in smoke.columns:
                return yr, {}
            if smoke.crs is None:
                smoke = smoke.set_crs("EPSG:4326")
            elif str(smoke.crs) != "EPSG:4326":
                smoke = smoke.to_crs("EPSG:4326")
            joined = gpd.sjoin(counties_gdf, smoke[["Density", "geometry"]], how="inner", predicate="intersects")
            if joined.empty:
                return yr, {}
            day_max: Dict[str, int] = {}
            for cname, dens in zip(joined["canon_name"], joined["Density"]):
                rk = density_rank.get(str(dens).strip(), 0)
                if rk > day_max.get(cname, 0):
                    day_max[cname] = rk
            return yr, day_max
        except Exception:
            return yr, {}

    rank_to_key = {1: "light_days", 2: "medium_days", 3: "heavy_days"}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for yr, day_max in pool.map(_process_one_day, all_urls):
            ys = str(yr)
            days_processed[ys] += 1
            for cname, rk in day_max.items():
                counts[cname][ys][rank_to_key[rk]] += 1

    # Compute summary fields per county-year
    for cname in WI_72_COUNTIES:
        for ys, rec in counts[cname].items():
            l_d = rec["light_days"]
            m_d = rec["medium_days"]
            h_d = rec["heavy_days"]
            rec["any_smoke_days"] = l_d + m_d + h_d
            rec["med_heavy_days"] = m_d + h_d
            rec["weighted_smoke_days"] = round(
                HMS_WEIGHT_HEAVY * h_d + HMS_WEIGHT_MEDIUM * m_d + HMS_WEIGHT_LIGHT * l_d,
                2,
            )

    return counts, days_processed


def build_measured_air_quality_payload(
    epa_by_county: Dict[str, Dict[str, Dict[str, int]]],
    hms_by_county: Dict[str, Dict[str, Dict[str, Any]]],
    years: List[int],
    hms_days_processed: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    """Assemble county summaries and deterministic raw air quality scores (0-1).

    Scoring rules (no viewing-date drift, no hand-typed baselines):
    - Recent 5-year window = last 5 years in `years` (e.g. 2021-2025).
    - Prior 5-year window  = preceding 5 years (e.g. 2016-2020).
    - NOAA HMS Smoke Score (all 72 counties):
        70% Wisconsin midpoint percentile of recent 5-yr avg weighted smoke days
      + 30% Wisconsin midpoint percentile of 5-yr vs prior 5-yr weighted smoke-day change.
    - EPA AirData Monitor Score (monitored counties only, ~29 counties):
        60% midpoint percentile of recent 5-yr avg (USG + Unhealthy + Very Unhealthy + Hazardous days)
      + 40% midpoint percentile of recent 5-yr avg 90th-percentile AQI.
    - Combined County Raw Score (subsequently converted to 72-county Wisconsin
      midpoint percentile by utils/percentile_scale.py):
      - Monitored counties:   0.55 * epa_monitor_score + 0.45 * noaa_smoke_score
      - Unmonitored counties: 1.00 * noaa_smoke_score (clean renormalization)
    """
    years_sorted = sorted(years)
    recent_years = years_sorted[-5:]
    prior_years = years_sorted[-10:-5] if len(years_sorted) >= 10 else years_sorted[:-5]

    smoke_recent_avg: Dict[str, Optional[float]] = {}
    smoke_trend_delta: Dict[str, Optional[float]] = {}
    epa_usg_avg: Dict[str, Optional[float]] = {}
    epa_p90_avg: Dict[str, Optional[float]] = {}

    county_metrics: Dict[str, Dict[str, Any]] = {}

    for county in WI_72_COUNTIES:
        hms_yrs = hms_by_county.get(county, {})
        rec_vals = [
            float(hms_yrs[str(y)]["weighted_smoke_days"])
            for y in recent_years
            if str(y) in hms_yrs
        ]
        pri_vals = [
            float(hms_yrs[str(y)]["weighted_smoke_days"])
            for y in prior_years
            if str(y) in hms_yrs
        ]
        rec_med_heavy = [
            int(hms_yrs[str(y)]["med_heavy_days"])
            for y in recent_years
            if str(y) in hms_yrs
        ]
        pri_med_heavy = [
            int(hms_yrs[str(y)]["med_heavy_days"])
            for y in prior_years
            if str(y) in hms_yrs
        ]
        rec_heavy = [
            int(hms_yrs[str(y)]["heavy_days"])
            for y in recent_years
            if str(y) in hms_yrs
        ]

        s_rec = sum(rec_vals) / len(rec_vals) if rec_vals else None
        s_pri = sum(pri_vals) / len(pri_vals) if pri_vals else None
        s_delta = (s_rec - s_pri) if (s_rec is not None and s_pri is not None) else None
        s_pct_chg = (
            ((s_rec - s_pri) / s_pri) * 100.0
            if (s_rec is not None and s_pri is not None and s_pri > 0)
            else None
        )

        smoke_recent_avg[county] = s_rec
        smoke_trend_delta[county] = s_delta

        # EPA AirData recent 5-year averages (only if county has >= 2 monitored years in recent window)
        epa_yrs = epa_by_county.get(county, {})
        epa_rec = [epa_yrs[str(y)] for y in recent_years if str(y) in epa_yrs and epa_yrs[str(y)].get("days_with_aqi", 0) >= 100]
        has_epa = len(epa_rec) >= 2
        if has_epa:
            usg_avg = sum(r["usg_plus_days"] for r in epa_rec) / len(epa_rec)
            p90_avg = sum(r["p90_aqi"] for r in epa_rec) / len(epa_rec)
            max_aqi_5yr = max(r["max_aqi"] for r in epa_rec)
            pm25_days_avg = sum(r["days_pm25"] for r in epa_rec) / len(epa_rec)
            ozone_days_avg = sum(r["days_ozone"] for r in epa_rec) / len(epa_rec)
            epa_usg_avg[county] = usg_avg
            epa_p90_avg[county] = p90_avg
        else:
            usg_avg = None
            p90_avg = None
            max_aqi_5yr = None
            pm25_days_avg = None
            ozone_days_avg = None
            epa_usg_avg[county] = None
            epa_p90_avg[county] = None

        county_metrics[county] = {
            "county": county,
            "has_epa_monitor": has_epa,
            "epa_years_used": sorted([int(y) for y in recent_years if str(y) in epa_yrs and epa_yrs[str(y)].get("days_with_aqi", 0) >= 100]),
            "epa_usg_plus_days_5yr_avg": round(usg_avg, 2) if usg_avg is not None else None,
            "epa_p90_aqi_5yr_avg": round(p90_avg, 1) if p90_avg is not None else None,
            "epa_max_aqi_5yr": max_aqi_5yr,
            "epa_pm25_dominant_days_avg": round(pm25_days_avg, 1) if pm25_days_avg is not None else None,
            "epa_ozone_dominant_days_avg": round(ozone_days_avg, 1) if ozone_days_avg is not None else None,
            "epa_annual": epa_yrs,
            "hms_years_used": sorted([int(y) for y in years_sorted if str(y) in hms_yrs]),
            "hms_weighted_days_recent_5yr_avg": round(s_rec, 2) if s_rec is not None else None,
            "hms_weighted_days_prior_5yr_avg": round(s_pri, 2) if s_pri is not None else None,
            "hms_weighted_days_change": round(s_delta, 2) if s_delta is not None else None,
            "hms_weighted_days_pct_change": round(s_pct_chg, 1) if s_pct_chg is not None else None,
            "hms_med_heavy_days_recent_5yr_avg": round(sum(rec_med_heavy) / len(rec_med_heavy), 1) if rec_med_heavy else None,
            "hms_med_heavy_days_prior_5yr_avg": round(sum(pri_med_heavy) / len(pri_med_heavy), 1) if pri_med_heavy else None,
            "hms_heavy_days_recent_5yr_avg": round(sum(rec_heavy) / len(rec_heavy), 1) if rec_heavy else None,
            "hms_annual": hms_yrs,
        }

    # Component percentiles
    smoke_burden_pct = midpoint_percentiles(smoke_recent_avg)
    smoke_trend_pct = midpoint_percentiles(smoke_trend_delta)
    epa_usg_pct = midpoint_percentiles(epa_usg_avg)
    epa_p90_pct = midpoint_percentiles(epa_p90_avg)

    raw_combined: Dict[str, Optional[float]] = {}
    for county in WI_72_COUNTIES:
        sb = smoke_burden_pct.get(county)
        st = smoke_trend_pct.get(county)
        if sb is not None and st is not None:
            noaa_smoke_score = 0.70 * sb + 0.30 * st
        elif sb is not None:
            noaa_smoke_score = sb
        else:
            noaa_smoke_score = None

        eu = epa_usg_pct.get(county)
        ep = epa_p90_pct.get(county)
        if eu is not None and ep is not None:
            epa_monitor_score = 0.60 * eu + 0.40 * ep
        else:
            epa_monitor_score = None

        if epa_monitor_score is not None and noaa_smoke_score is not None:
            combined = (0.55 * (epa_monitor_score ** 2) + 0.45 * (noaa_smoke_score ** 2)) ** 0.5
            scoring_basis = "epa_airdata_and_noaa_hms"
        elif noaa_smoke_score is not None:
            combined = noaa_smoke_score
            scoring_basis = "noaa_hms_only_no_epa_monitor"
        elif epa_monitor_score is not None:
            combined = epa_monitor_score
            scoring_basis = "epa_airdata_only"
        else:
            combined = None
            scoring_basis = "unavailable"

        raw_combined[county] = combined
        county_metrics[county]["noaa_smoke_score"] = round(noaa_smoke_score, 4) if noaa_smoke_score is not None else None
        county_metrics[county]["epa_monitor_score"] = round(epa_monitor_score, 4) if epa_monitor_score is not None else None
        county_metrics[county]["raw_air_quality_score"] = round(combined, 4) if combined is not None else None
        county_metrics[county]["scoring_basis"] = scoring_basis

    final_pct = midpoint_percentiles(raw_combined)
    for county in WI_72_COUNTIES:
        p = final_pct.get(county)
        county_metrics[county]["air_quality_percentile"] = round(p, 4) if p is not None else None

    monitored_count = sum(1 for c in county_metrics.values() if c["has_epa_monitor"])
    return {
        "schema_version": "v30.7",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "years": years_sorted,
        "recent_window": [recent_years[0], recent_years[-1]],
        "prior_window": [prior_years[0], prior_years[-1]] if prior_years else [],
        "sources": {
            "noaa_hms": {
                "name": "NOAA NESDIS Hazard Mapping System (HMS) Wildfire Smoke Polygons",
                "url": NOAA_HMS_BASE_URL,
                "coverage_counties": sum(1 for c in county_metrics.values() if c["hms_weighted_days_recent_5yr_avg"] is not None),
                "years": f"{years_sorted[0]}-{years_sorted[-1]}",
                "days_processed_by_year": hms_days_processed or {},
            },
            "epa_airdata": {
                "name": "US EPA AirData Annual AQI by County",
                "url": "https://aqs.epa.gov/aqsweb/airdata/download_files.html",
                "coverage_counties": monitored_count,
                "years": f"{recent_years[0]}-{recent_years[-1]}",
            },
        },
        "counties": county_metrics,
    }


def refresh_measured_air_quality(
    start_year: int = DEFAULT_START_YEAR,
    end_year: int = DEFAULT_END_YEAR,
    save_snapshot: bool = True,
) -> Dict[str, Any]:
    """Fetch fresh NOAA HMS + EPA AirData measurements, cache, and optionally save snapshot."""
    years = list(range(start_year, end_year + 1))
    logger.info("Refreshing measured air quality data for years %d-%d", start_year, end_year)
    epa_data = fetch_epa_airdata_years(years)
    hms_data, hms_days = fetch_noaa_hms_smoke_years(years)
    payload = build_measured_air_quality_payload(epa_data, hms_data, years, hms_days)

    set_in_persistent_cache(CACHE_KEY, payload, expiry_days=30)
    if save_snapshot:
        _save_snapshot_to_disk(payload)
    invalidate_measured_air_quality_cache()
    return payload


def get_county_measured_air_quality(county_name: str) -> Optional[Dict[str, Any]]:
    """Return measured air quality metrics for one Wisconsin county (cache/snapshot only).

    Returns None if data is unavailable (never makes network calls, never fabricates).
    """
    canon = normalize_county_name(county_name)
    dataset = load_measured_air_quality_dataset()
    if not dataset:
        return None
    rec = dataset.get("counties", {}).get(canon)
    if not isinstance(rec, dict):
        return None
    out = dict(rec)
    out["recent_window"] = dataset.get("recent_window", [])
    out["prior_window"] = dataset.get("prior_window", [])
    out["generated_at"] = dataset.get("generated_at")
    return out
