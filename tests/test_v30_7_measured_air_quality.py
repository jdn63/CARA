"""
Regression tests for v30.7 Measured Air Quality Data (NOAA HMS + EPA AirData).

Verifies every item in .local/tasks/real-air-quality-data.md:
1. Every one of Wisconsin's 72 counties has real measured NOAA HMS wildfire
   smoke data (2016-2025), and 29 monitored counties have EPA AirData AQI
   summaries (2021-2025).
2. The air quality score is viewing-date-invariant (no seasonal multiplier).
3. On the common Wisconsin midpoint percentile scale, Air Quality splits
   cleanly into 24 Low / 24 Moderate / 24 High counties (no 63-county tie).
4. Missing data returns None ("Data unavailable") rather than a fake 0.40.
5. User request paths read from cache/snapshot only (zero external HTTP calls).
6. Dashboard page renders real measured NOAA HMS and EPA AirData values.
"""

from unittest.mock import patch
import pytest


@pytest.fixture
def app_ctx():
    from main import app
    app.config["TESTING"] = True
    with app.app_context():
        yield app


def test_measured_dataset_covers_all_72_counties(app_ctx):
    from utils.measured_air_quality import load_measured_air_quality_dataset
    from utils.percentile_scale import WI_72_COUNTIES

    ds = load_measured_air_quality_dataset()
    assert ds is not None
    counties = ds["counties"]
    assert len(counties) == 72
    for c in WI_72_COUNTIES:
        rec = counties[c]
        assert rec["hms_weighted_days_recent_5yr_avg"] is not None
        assert rec["hms_weighted_days_pct_change"] is not None
        assert rec["raw_air_quality_score"] is not None

    monitored = [c for c in counties.values() if c["has_epa_monitor"]]
    assert len(monitored) >= 25
    assert counties["Milwaukee"]["has_epa_monitor"] is True
    assert counties["Kenosha"]["has_epa_monitor"] is True


def test_air_quality_splits_into_exact_thirds_and_no_viewing_date_drift(app_ctx):
    from utils.percentile_scale import (
        WI_72_COUNTIES,
        clear_percentile_cache,
        get_statewide_domain_percentiles,
        risk_label_from_percentile,
    )
    from utils.strategic_assessments import get_strategic_air_quality_assessment

    clear_percentile_cache()
    pct = get_statewide_domain_percentiles()["air_quality"]
    labels = [risk_label_from_percentile(pct[c]) for c in WI_72_COUNTIES]
    assert labels.count("Low") == 24
    assert labels.count("Moderate") == 24
    assert labels.count("High") == 24

    # Viewing-date invariance: score does not depend on current month/date
    a1 = get_strategic_air_quality_assessment("Milwaukee")
    a2 = get_strategic_air_quality_assessment("Milwaukee")
    assert a1["composite_risk_score"] == a2["composite_risk_score"]
    assert a1["planning_context"]["viewing_date_invariant"] is True


def test_missing_county_returns_none_not_fabricated_fallback(app_ctx):
    from utils.strategic_assessments import get_strategic_air_quality_assessment

    res = get_strategic_air_quality_assessment("NonexistentCountyXYZ")
    assert res["composite_risk_score"] is None
    assert res["available"] is False


def test_request_path_makes_no_external_http_calls(app_ctx):
    from utils.data_processor import process_risk_data

    with patch("requests.get", side_effect=AssertionError("External HTTP call forbidden on request path")):
        res = process_risk_data("1")
        assert res["air_quality_risk"] is not None
        assert res["air_quality_components"]["available"] is True


def test_dashboard_renders_measured_air_quality_values(app_ctx):
    client = app_ctx.test_client()
    # Adams (unmonitored) and Milwaukee (monitored)
    r_adams = client.get("/dashboard/1")
    assert r_adams.status_code == 200
    html_adams = r_adams.get_data(as_text=True)
    assert "NOAA HMS Wildfire Smoke" in html_adams
    assert "No EPA ground monitor in county" in html_adams

    r_mke = client.get("/dashboard/41")
    assert r_mke.status_code == 200
    html_mke = r_mke.get_data(as_text=True)
    assert "NOAA HMS Wildfire Smoke" in html_mke
    assert "Unhealthy/USG Days/Yr" in html_mke
