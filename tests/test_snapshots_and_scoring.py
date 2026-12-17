"""
Tests for dated yearly data snapshots and the standalone scoring script.

Verifies:
1. Every snapshot-managed yearly source has a dated JSON file with
   required provenance metadata (publisher, version, URL, download date)
   and non-empty records.
2. Snapshot lookups return defensive copies and respect
   CARA_DISABLE_SNAPSHOTS=1.
3. Yearly snapshot sources are excluded from the background scheduler.
4. scripts/score_from_snapshots.py recomputes every Wisconsin
   jurisdiction's domain and overall scores and matches
   process_risk_data() exactly.
"""

import json
import os
import re

import pytest


DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REQUIRED_META_KEYS = {
    "source_id",
    "display_name",
    "publisher",
    "dataset_version",
    "source_url",
    "downloaded",
    "record_count",
}


def test_all_snapshot_sources_have_valid_dated_files():
    from utils.snapshots import SNAPSHOT_SOURCES, latest_snapshot_path, load_snapshot, clear_memo

    clear_memo()
    for sid, spec in SNAPSHOT_SOURCES.items():
        path = latest_snapshot_path(sid)
        assert path is not None, f"Missing snapshot file for source '{sid}'"
        assert os.path.isfile(path)

        with open(path, "r") as f:
            raw = json.load(f)

        assert raw.get("kind") == spec["kind"], f"Wrong kind for '{sid}'"
        meta = raw.get("meta") or {}
        missing = REQUIRED_META_KEYS - set(meta.keys())
        assert not missing, f"Snapshot '{sid}' missing metadata keys: {missing}"
        assert meta["source_id"] == sid
        assert DATE_RE.match(meta["downloaded"]), f"Bad downloaded date for '{sid}': {meta['downloaded']}"
        assert meta["source_url"].startswith("https://"), f"Bad source_url for '{sid}'"

        records = raw.get("records") or {}
        assert len(records) > 0, f"Snapshot '{sid}' has no records"
        assert meta["record_count"] == len(records)

        loaded = load_snapshot(sid)
        assert loaded is not None


def test_snapshot_lookups_are_defensive_and_disableable(monkeypatch):
    from utils.snapshots import lookup_county, lookup_kv

    svi = lookup_county("svi", "Dane")
    assert svi is not None
    assert svi["freshness_status"] == "snapshot"
    svi["data"]["_mutated_marker"] = True
    svi_again = lookup_county("svi", "Dane")
    assert "_mutated_marker" not in svi_again["data"]

    found, broadband = lookup_kv("acs_broadband_dane")
    assert found is True
    assert isinstance(broadband, dict)
    broadband["_mutated_marker"] = True
    found2, broadband2 = lookup_kv("acs_broadband_dane")
    assert found2 is True
    assert "_mutated_marker" not in broadband2

    monkeypatch.setenv("CARA_DISABLE_SNAPSHOTS", "1")
    assert lookup_county("svi", "Dane") is None
    assert lookup_kv("acs_broadband_dane") == (False, None)


def test_snapshot_sources_are_excluded_from_scheduler():
    from utils.data_refresh_scheduler import load_scheduler_config
    from utils.snapshots import SNAPSHOT_SOURCES

    cfg = load_scheduler_config()
    scheduled = set((cfg.get("data_sources") or {}).keys())
    overlap = scheduled & set(SNAPSHOT_SOURCES.keys())
    assert not overlap, f"Snapshot sources should not be scheduled: {sorted(overlap)}"
    # Live feeds must remain scheduled.
    for live_id in ("airnow", "nssp", "nndss", "nhsn", "vbd", "nws_heat"):
        assert live_id in scheduled, f"Expected live feed '{live_id}' in scheduler"


def test_data_snapshots_page_renders():
    from main import app

    client = app.test_client()
    resp = client.get("/data-snapshots")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "Data Snapshots and Yearly Refresh Guide" in body
    assert "scripts/refresh_snapshot.py" in body
    assert "svi" in body


def test_scoring_script_matches_app_for_all_jurisdictions():
    import os
    from main import app
    from scripts.score_from_snapshots import verify_against_app
    from utils.data_processor import get_wi_jurisdictions

    with app.app_context():
        if os.environ.get("CARA_VERIFY_ALL_JURISDICTIONS") == "1":
            jurisdictions = None
            min_expected = 72
        else:
            # Representative stratified sample covering both two-county health
            # departments (45 Shawano-Menominee, 61 Washington-Ozaukee), urban
            # centers (40 Milwaukee, 13 Dane), rural/northern/western counties,
            # and municipal health departments. Keeps CI fast under --cov.
            sample_ids = {"1", "2", "13", "27", "39", "40", "45", "46", "51", "55", "61", "68"}
            jurisdictions = [j for j in get_wi_jurisdictions() if j["id"] in sample_ids]
            min_expected = len(sample_ids)

        rows, mismatches = verify_against_app(tolerance=1e-9, jurisdictions=jurisdictions)
        assert len(rows) >= min_expected
        assert not mismatches, "Notebook/app score mismatches:\n" + "\n".join(mismatches[:10])
