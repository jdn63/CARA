"""
Regression tests for v30.5 scoring bug fixes and two-county health departments.

Covers:
1. Two-county health departments (Washington-Ozaukee #61, Shawano-Menominee #45)
   are scored from BOTH counties using Census population weights.
2. Missing extreme-heat data stays None (excluded from PHRAT composite and
   weights renormalized) instead of silently coercing to 0.0.
3. Flood exposure uses measured federal inputs only (no hardcoded county lists).
4. Population density uses real people-per-square-mile (population / CENSUSAREA),
   so compact dense counties (e.g. Ozaukee) rank denser than sprawling rural
   counties (e.g. Marathon).
5. Natural hazards calculators run once per process_risk_data() call, not twice.
6. HERC regional scores are population-weighted across counties and include both
   hazmat_industrial and hazmat_agricultural domains.
7. The dashboard score overview labels the sensitivity band honestly as a fixed
   range (not a statistical confidence interval).
"""

from unittest.mock import patch
import pytest


@pytest.fixture
def app_ctx():
    from main import app
    app.config["TESTING"] = True
    with app.app_context():
        yield app


def test_two_county_departments_are_population_weighted(app_ctx):
    from utils.data_processor import process_risk_data

    for jid, expected_counties in [
        ("61", ["Washington", "Ozaukee"]),
        ("45", ["Shawano", "Menominee"]),
    ]:
        res = process_risk_data(jid)
        assert res.get("served_counties") == expected_counties
        weights = res.get("county_population_weights")
        assert set(weights.keys()) == set(expected_counties)
        assert abs(sum(weights.values()) - 1.0) < 0.01
        assert all(w > 0 for w in weights.values())


def test_missing_heat_excluded_not_zero(app_ctx):
    from utils.data_processor import process_risk_data

    unavail = {
        "county_name": "Adams",
        "overall_risk": None,
        "risk_level": "Unavailable",
        "exposure": {"final_exposure": None},
        "vulnerability": {"final_vulnerability": None},
        "resilience": {"final_resilience": None},
        "wet_bulb_risk": {"final_wet_bulb_risk": None},
        "climate_trend_factor": {"final_trend_factor": None},
        "metrics": {},
        "data_quality": {"available": False},
    }
    with patch(
        "utils.climate_adjusted_risk.calculate_enhanced_extreme_heat_risk",
        return_value=unavail,
    ):
        res = process_risk_data("1")

    assert res["extreme_heat_risk"] is None
    assert "extreme_heat" in res["data_quality"]["excluded_domains"]
    assert "extreme_heat" not in res["data_quality"]["included_domains"]


def test_flood_exposure_has_no_hardcoded_county_lists():
    import inspect
    from utils.natural_hazards_risk import calculate_enhanced_flood_risk

    src = inspect.getsource(calculate_enhanced_flood_risk)
    for forbidden in (
        "river_counties",
        "lake_counties",
        "flat_terrain_counties",
        "high_precip_counties",
        "urban_stormwater_counties",
    ):
        assert forbidden not in src


def test_population_density_uses_real_area():
    from utils.census_data_loader import wisconsin_census

    oz_dens, oz_fac = wisconsin_census.get_county_population_density("Ozaukee")
    ma_dens, ma_fac = wisconsin_census.get_county_population_density("Marathon")
    # Ozaukee (~391/sq mi) is far denser than Marathon (~89/sq mi) even though
    # Marathon has a larger total population.
    assert oz_dens > ma_dens
    assert oz_fac > ma_fac


def test_natural_hazards_computed_once_per_request(app_ctx):
    import threading
    from utils.data_processor import process_risk_data
    from utils.percentile_scale import get_statewide_domain_percentiles
    import utils.natural_hazards_risk as nh

    # Warm the one-time 72-county percentile table before spying on one request.
    get_statewide_domain_percentiles()

    test_tid = threading.get_ident()
    calls_on_test_thread = []
    orig = nh.calculate_enhanced_flood_risk

    def _counting_flood(*args, **kwargs):
        if threading.get_ident() == test_tid:
            calls_on_test_thread.append(args)
        return orig(*args, **kwargs)

    with patch.object(nh, "calculate_enhanced_flood_risk", side_effect=_counting_flood):
        process_risk_data("1")

    assert len(calls_on_test_thread) == 1, (
        f"Expected 1 flood call on test thread, got {len(calls_on_test_thread)}"
    )


def test_herc_includes_hazmat_and_is_population_weighted(app_ctx):
    from utils.herc_risk_aggregator import get_herc_region_risk

    herc = get_herc_region_risk("1")
    assert herc["aggregation_method"] == "population_weighted_county_mean"
    assert herc.get("hazmat_industrial_risk") is not None
    assert herc.get("hazmat_agricultural_risk") is not None
    prov_names = [d["name"] for d in herc["score_provenance"]["domains"]]
    assert any("Industrial" in n for n in prov_names)
    assert any("Agricultural" in n for n in prov_names)


def test_dashboard_labels_sensitivity_range_honestly(app_ctx):
    client = app_ctx.test_client()
    body = client.get("/dashboard/1").get_data(as_text=True)
    assert "Fixed sensitivity range (not statistical)" in body
    assert "Confidence interval:" not in body
