"""
Dated data snapshots for inputs that change about once a year.

Why this exists
---------------
Many CARA inputs (CDC SVI, CDC PLACES, County Health Rankings, WI DHS
MMR and HVI, EPA SDWIS, Census CBP and ACS, NOAA storm-event summaries,
the dam inventory) are published once a year or less. They used to be
re-fetched on a schedule into the shared Postgres cache, which meant
nobody could re-run the scores later and get the same answer. They are
now stored as dated JSON files committed to the project:

    data/snapshots/<source_id>/<YYYY-MM-DD>.json

Each file has this shape:

    {
      "meta": {
        "source_id": "...",           # canonical id (utils.source_registry)
        "display_name": "...",
        "publisher": "...",
        "dataset_version": "...",     # e.g. "SVI 2022", "CHR 2025"
        "source_url": "...",
        "downloaded": "YYYY-MM-DD",   # date the data was pulled
        "exported_from": "...",       # how the file was produced
        "record_count": N
      },
      "kind": "kv" | "per_county",
      "records": { ... }
    }

kind = "kv": records are keyed by the persistent-cache key the app
    already uses (for example "acs_broadband_dane"). The app's
    get_from_persistent_cache() returns the snapshot value for any key
    that a snapshot owns.
kind = "per_county": records are keyed by lower-case county name and
    hold the payload that get_cached_data(source, county_name=...)
    used to return from the data_source_cache table.

The newest file (by date in the file name) wins. Snapshots never
expire inside the app; their age is shown by the freshness badges
against a yearly window, so an out-of-date snapshot is visible but
never silently replaced.

How to refresh a snapshot: see docs/DATA_SNAPSHOTS.md and
scripts/refresh_snapshot.py.

Setting the environment variable CARA_DISABLE_SNAPSHOTS=1 turns the
snapshot layer off (reads fall back to the database cache). This is
only meant for debugging.
"""

import copy
import json
import logging
import os
import re
import threading
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger(__name__)

SNAPSHOT_ROOT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data", "snapshots",
)

# Freshness window used for snapshot-backed sources. They are refreshed
# by hand once a year, so the badge only turns yellow after ~13 months.
SNAPSHOT_FRESHNESS_DAYS = 400

_DATE_FILE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.json$")


# Registry of snapshot-managed sources. Keys are canonical source ids
# from utils.source_registry. For "kv" sources, `prefixes` lists the
# persistent-cache keys (exact or prefix) the snapshot owns. For
# "per_county" sources, the canonical id is also the data_source_cache
# source_type.
SNAPSHOT_SOURCES: Dict[str, Dict[str, Any]] = {
    "svi": {
        "kind": "per_county",
        "publisher": "CDC / ATSDR",
        "dataset_version": "CDC/ATSDR SVI 2022, county level",
        "source_url": "https://onemap.cdc.gov/OneMapServices/rest/services/SVI/CDC_ATSDR_Social_Vulnerability_Index_2022_USA/FeatureServer/1",
        "release_cadence": "Every two years",
    },
    "storm_events": {
        "kind": "per_county",
        "publisher": "NOAA NCEI",
        "dataset_version": "Storm Events Database bulk CSV details files, Wisconsin county summaries",
        "source_url": "https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/",
        "release_cadence": "Monthly upstream; CARA freezes once a year",
    },
    "dam_inventory": {
        "kind": "per_county",
        "publisher": "USACE National Inventory of Dams, with WI DNR dam layer",
        "dataset_version": "NID public feature service, Wisconsin county summaries",
        "source_url": "https://geospatial.sec.usace.army.mil/dls/rest/services/NID/National_Inventory_of_Dams_Public_Service/FeatureServer/0",
        "release_cadence": "About once a year",
    },
    "places_copd": {
        "kind": "kv",
        "prefixes": ["health_metrics_places_copd_wi"],
        "publisher": "CDC PLACES",
        "dataset_version": "CDC PLACES county data (Socrata swc5-untb), COPD",
        "source_url": "https://data.cdc.gov/resource/swc5-untb.json",
        "release_cadence": "Yearly",
    },
    "places_mhlth": {
        "kind": "kv",
        "prefixes": ["health_metrics_places_mhlth_wi"],
        "publisher": "CDC PLACES",
        "dataset_version": "CDC PLACES county data (Socrata swc5-untb), frequent mental distress",
        "source_url": "https://data.cdc.gov/resource/swc5-untb.json",
        "release_cadence": "Yearly",
    },
    "chr": {
        "kind": "kv",
        "prefixes": ["health_metrics_chr_wi_"],
        "publisher": "County Health Rankings and Roadmaps (UW PHI)",
        "dataset_version": "CHR 2025 analytic data (analytic_data2025_v3.csv), Wisconsin",
        "source_url": "https://www.countyhealthrankings.org/",
        "release_cadence": "Yearly (March)",
    },
    "mmr": {
        "kind": "kv",
        "prefixes": ["dhs_data_mmr_county_all", "dhs_data_vaccination_"],
        "publisher": "WI DHS Wisconsin Immunization Registry",
        "dataset_version": "County MMR (1) coverage, children 24 months",
        "source_url": "https://www.dhs.wisconsin.gov/immunization/county-immunization-data.csv",
        "release_cadence": "Yearly",
    },
    "hvi": {
        "kind": "kv",
        "prefixes": ["wi_dhs_hvi_"],
        "publisher": "WI DHS Heat Vulnerability Index",
        "dataset_version": "Block-group HVI aggregated to county",
        "source_url": "https://dhsgis.wi.gov/server/rest/services/DHS_HVI/Heat_Vulnerability_Index/MapServer/0",
        "release_cadence": "Irregular (a few years apart)",
    },
    "epa_sdwis": {
        "kind": "kv",
        "prefixes": ["epa_sdwis_"],
        "publisher": "US EPA SDWIS",
        "dataset_version": "Public water systems by county",
        "source_url": "https://data.epa.gov/efservice",
        "release_cadence": "Quarterly upstream; CARA freezes once a year",
    },
    "census_cbp_fuel": {
        "kind": "kv",
        "prefixes": ["census_cbp_fuel_"],
        "publisher": "US Census Bureau County Business Patterns",
        "dataset_version": "CBP 2023, NAICS 447 gasoline stations",
        "source_url": "https://api.census.gov/data/2023/cbp",
        "release_cadence": "Yearly",
    },
    "acs_broadband": {
        "kind": "kv",
        "prefixes": ["acs_broadband_"],
        "publisher": "US Census Bureau ACS 5-year",
        "dataset_version": "ACS 2023 5-year, table B28002",
        "source_url": "https://api.census.gov/data/2023/acs/acs5",
        "release_cadence": "Yearly (December)",
    },
}

_lock = threading.Lock()
_loaded: Dict[str, Optional[Dict[str, Any]]] = {}


def snapshots_enabled() -> bool:
    return os.environ.get("CARA_DISABLE_SNAPSHOTS", "").strip() not in ("1", "true", "yes")


def is_snapshot_source(source_id: str) -> bool:
    return source_id in SNAPSHOT_SOURCES


def source_dir(source_id: str) -> str:
    return os.path.join(SNAPSHOT_ROOT, source_id)


def latest_snapshot_path(source_id: str) -> Optional[str]:
    """Path of the newest dated snapshot file for a source, or None."""
    d = source_dir(source_id)
    if not os.path.isdir(d):
        return None
    dated = sorted(f for f in os.listdir(d) if _DATE_FILE.match(f))
    if not dated:
        return None
    return os.path.join(d, dated[-1])


def load_snapshot(source_id: str) -> Optional[Dict[str, Any]]:
    """Load (and memoize) the newest snapshot for a source."""
    if source_id in _loaded:
        return _loaded[source_id]
    with _lock:
        if source_id in _loaded:
            return _loaded[source_id]
        path = latest_snapshot_path(source_id)
        snap = None
        if path:
            try:
                with open(path, "r") as f:
                    snap = json.load(f)
            except Exception as exc:
                # A broken snapshot file is a real error: log loudly and
                # fall back to the database cache rather than inventing data.
                logger.error("Snapshot %s could not be read: %s", path, exc)
                snap = None
        _loaded[source_id] = snap
        return snap


def clear_memo() -> None:
    """Forget loaded snapshots (used by tests and the refresh script)."""
    with _lock:
        _loaded.clear()


def snapshot_downloaded(source_id: str) -> Optional[datetime]:
    snap = load_snapshot(source_id)
    if not snap:
        return None
    try:
        return datetime.strptime(snap["meta"]["downloaded"], "%Y-%m-%d")
    except Exception:
        return None


def _kv_owner(key: str) -> Optional[str]:
    for sid, spec in SNAPSHOT_SOURCES.items():
        if spec["kind"] != "kv":
            continue
        for p in spec["prefixes"]:
            if key == p or key.startswith(p):
                return sid
    return None


def lookup_kv(key: str) -> Tuple[bool, Any]:
    """Snapshot value for a persistent-cache key.

    Returns (found, value). found is False when no snapshot owns the
    key or the snapshot has no record for it; the caller then uses the
    database cache as before.
    """
    if not snapshots_enabled() or not key:
        return False, None
    sid = _kv_owner(key)
    if sid is None:
        return False, None
    snap = load_snapshot(sid)
    if not snap:
        return False, None
    records = snap.get("records") or {}
    if key in records:
        return True, copy.deepcopy(records[key])
    return False, None


def lookup_county(source_id: str, county_name: Optional[str]) -> Optional[Dict[str, Any]]:
    """Snapshot payload for a per-county source, shaped like get_cached_data()."""
    if not snapshots_enabled() or not county_name:
        return None
    spec = SNAPSHOT_SOURCES.get(source_id)
    if not spec or spec["kind"] != "per_county":
        return None
    snap = load_snapshot(source_id)
    if not snap:
        return None
    payload = (snap.get("records") or {}).get(county_name.strip().lower())
    if payload is None:
        return None
    downloaded = snapshot_downloaded(source_id)
    age_hours = None
    if downloaded is not None:
        age_hours = (datetime.utcnow() - downloaded).total_seconds() / 3600.0
    # Copy so callers that tag the dict (e.g. '_from_cache') never mutate
    # the shared in-memory snapshot.
    return {
        "data": copy.deepcopy(payload),
        "fetched_at": downloaded,
        "is_fresh": True,
        "freshness_status": "snapshot",
        "age_hours": age_hours,
        "used_fallback": False,
        "fallback_reason": None,
        "snapshot": snap.get("meta", {}),
    }


def inventory() -> Dict[str, Dict[str, Any]]:
    """Metadata of the newest snapshot for every snapshot-managed source."""
    out = {}
    for sid in SNAPSHOT_SOURCES:
        snap = load_snapshot(sid)
        out[sid] = dict(snap.get("meta", {})) if snap else {"missing": True}
        out[sid]["file"] = latest_snapshot_path(sid)
    return out
