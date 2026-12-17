"""
Regression tests for v30.8 County-Specific Strategic Health Domain.

Verifies every item in .local/tasks/county-health-domain.md:
1. All 72 Wisconsin counties have real county-specific health indicators
   (CDC PLACES 2023 chronic disease, WI DHS WIR MMR, CHR 2025 flu & primary
   care, US Census ACS 65+ share).
2. Counties show meaningful spread across the full Wisconsin midpoint
   percentile scale (exact 24 Low / 24 Moderate / 24 High split).
3. Weekly statewide surveillance signals (CDC NSSP/NNDSS) do NOT move the
   county health score.
4. User request paths make ZERO external HTTP calls (cache/snapshot only).
5. Biological dashboard tile renders the 5 county indicators and labels
   weekly surveillance as informational context only.
"""

from unittest.mock import patch
import pytest


@pytest.fixture
def app_ctx():
    from main import app
    app.config["TESTING"] = True
    with app.app_context():
        yield app


def test_county_health_dataset_covers_all_72_counties(app_ctx):
    from utils.county_health_domain import load_county_health_dataset
    from utils.percentile_scale import WI_72_COUNTIES

    ds = load_county_health_dataset()
    assert ds is not None
    counties = ds["counties"]
    assert len(counties) == 72
    for c in WI_72_COUNTIES:
        rec = counties[c]
        assert rec["raw_health_score"] is not None
        assert rec["health_percentile"] is not None
        assert rec["indicators_available"] >= 3


def test_county_health_splits_into_exact_thirds(app_ctx):
    from utils.percentile_scale import (
        WI_72_COUNTIES,
        clear_percentile_cache,
        get_statewide_domain_percentiles,
        risk_label_from_percentile,
    )

    clear_percentile_cache()
    pct = get_statewide_domain_percentiles()["health_metrics"]
    labels = [risk_label_from_percentile(pct[c]) for c in WI_72_COUNTIES]
    assert labels.count("Low") == 24
    assert labels.count("Moderate") == 24
    assert labels.count("High") == 24
    # Meaningful spread across counties (not compressed to 0.32-0.38)
    vals = [pct[c] for c in WI_72_COUNTIES]
    assert max(vals) - min(vals) > 0.90


def test_weekly_surveillance_does_not_move_health_score(app_ctx):
    from utils.data_processor import process_risk_data

    # Run with normal surveillance, then mock calculate_infectious_disease_risk
    # to return an extreme acute spike (0.99); health_risk must not budge.
    base = process_risk_data("1")
    with patch(
        "utils.disease_surveillance.calculate_infectious_disease_risk",
        return_value={"risk_score": 0.99, "metrics": {}},
    ):
        spiked = process_risk_data("1")
    assert base["health_risk"] == spiked["health_risk"]
    assert base["total_risk_score"] == spiked["total_risk_score"]


def test_request_path_makes_no_external_http_calls(app_ctx):
    from utils.data_processor import process_risk_data

    with patch("requests.get", side_effect=AssertionError("External HTTP call forbidden")):
        res = process_risk_data("1")
        assert res["health_risk"] is not None
        assert res["county_health_indicators"] is not None


def test_biological_tile_displays_county_indicators_and_context_label(app_ctx):
    client = app_ctx.test_client()
    r = client.get("/dashboard/1")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "County Strategic Health Indicators (Score Drivers)" in html
    assert "Current Statewide Surveillance Context (Informational Only)" in html
    assert "Chronic Disease (CDC PLACES" in html
    assert "Primary Care Capacity (CHR 2025)" in html
