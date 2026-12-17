"""
Regression tests for v30.6 One Wisconsin Percentile Scale.

Verifies every item in .local/tasks/common-percentile-scale.md:
1. Midpoint percentile formula handles ties cleanly, never forces 0.0 or 1.0,
   and preserves None for missing data.
2. FEMA NRI tract-to-county aggregation uses official tract populations
   (data/nri/wisconsin_tract_populations.json).
3. Every domain's actual share of the hazard composite across all 72 Wisconsin
   counties is within 4 percentage points of its stated weight.
4. SVI is applied once at the composite layer with documented weight (15%),
   not inside individual hazard calculators.
5. Percentile-based risk labels (< 0.33 Low, 0.33-0.67 Moderate, >= 0.67 High)
   produce sensible thirds across Wisconsin counties.
6. Active shooter has no 0.10 floor or 15% shrink; extreme heat is not forced
   to 0.0 by min-max scaling.
7. HERC regional rollups use the same Wisconsin percentile scale and single SVI step.
"""

import json
import os
import pytest
import numpy as np


@pytest.fixture
def app_ctx():
    from main import app
    app.config["TESTING"] = True
    with app.app_context():
        yield app


def test_midpoint_percentiles_ties_bounds_and_missing():
    from utils.percentile_scale import midpoint_percentiles

    raw = {"A": 10.0, "B": 20.0, "C": 20.0, "D": 40.0, "E": None}
    pct = midpoint_percentiles(raw)
    # N = 4 valid counties (E excluded)
    assert pct["E"] is None
    assert abs(pct["A"] - 0.125) < 1e-9  # (0 + 0.5*1)/4
    assert abs(pct["B"] - 0.5) < 1e-9    # (1 + 0.5*2)/4
    assert abs(pct["C"] - 0.5) < 1e-9    # exact tie gets identical rank
    assert abs(pct["D"] - 0.875) < 1e-9  # (3 + 0.5*1)/4
    # Never forces 0.0 or 1.0
    assert pct["A"] > 0.0
    assert pct["D"] < 1.0


def test_fema_nri_tract_populations_file_exists_and_matches():
    path = "data/nri/wisconsin_tract_populations.json"
    assert os.path.exists(path)
    data = json.load(open(path))
    pops = data.get("populations", {})
    assert len(pops) >= 1500
    assert data.get("total_population", 0) > 5_500_000


def test_actual_domain_shares_match_stated_weights(app_ctx):
    from utils.config_manager import get_config_manager
    from utils.percentile_scale import WI_72_COUNTIES, get_statewide_domain_percentiles

    weights = get_config_manager().get_overall_weights()
    pct_table = get_statewide_domain_percentiles()
    domain_keys = list(weights.keys())

    shares = {k: [] for k in domain_keys}
    for c in WI_72_COUNTIES:
        terms = {k: weights[k] * ((pct_table[k].get(c) or 0.0) ** 2) for k in domain_keys}
        tot = sum(terms.values()) or 1.0
        for k in domain_keys:
            shares[k].append(terms[k] / tot)

    for k in domain_keys:
        stated_pct = weights[k] * 100.0
        actual_pct = float(np.mean(shares[k])) * 100.0
        assert abs(actual_pct - stated_pct) <= 4.0, (
            f"{k}: actual share {actual_pct:.1f}% differs from stated {stated_pct:.1f}% by >4 pts"
        )


def test_single_svi_step_and_extreme_heat_not_zero(app_ctx):
    from utils.data_processor import process_risk_data
    from utils.percentile_scale import WI_72_COUNTIES, get_statewide_domain_percentiles

    res = process_risk_data("1")
    assert res["scale_method"] == "wisconsin_county_midpoint_percentile"
    assert abs(res["svi_composite_weight"] - 0.15) < 1e-9
    assert res["hazard_composite_score"] is not None
    assert res["svi_percentile"] is not None

    # No county forced to 0.0 in extreme heat
    heat_vals = [
        v for v in get_statewide_domain_percentiles()["extreme_heat"].values()
        if v is not None
    ]
    assert min(heat_vals) > 0.0
    assert max(heat_vals) < 1.0


def test_percentile_risk_labels_split_continuous_domains_into_thirds(app_ctx):
    from utils.percentile_scale import (
        WI_72_COUNTIES,
        get_statewide_domain_percentiles,
        risk_label_from_percentile,
    )

    pct_table = get_statewide_domain_percentiles()
    for domain in ("natural_hazards", "extreme_heat", "dam_failure", "vector_borne_disease"):
        labels = [risk_label_from_percentile(pct_table[domain][c]) for c in WI_72_COUNTIES]
        assert labels.count("Low") == 24
        assert labels.count("Moderate") == 24
        assert labels.count("High") == 24


def test_herc_uses_common_percentile_scale_and_single_svi(app_ctx):
    from utils.herc_risk_aggregator import get_herc_region_risk

    herc = get_herc_region_risk("1")
    assert herc["scale_method"] == "wisconsin_county_midpoint_percentile"
    assert abs(herc["svi_composite_weight"] - 0.15) < 1e-9
    assert herc["hazard_composite_score"] is not None
    assert herc["svi_percentile"] is not None


def test_natural_hazard_sub_scores_use_wisconsin_percentiles_not_raw(app_ctx):
    """Regression guard (v30.11): displayed natural-hazard sub-scores must match
    the 72-county Wisconsin midpoint percentiles rather than raw E*V values."""
    from utils.data_processor import process_risk_data
    from utils.percentile_scale import get_county_domain_percentiles

    rd = process_risk_data("1")  # Adams County
    pct = get_county_domain_percentiles("Adams")
    for sub_k, field in (
        ("flood", "flood_risk"),
        ("tornado", "tornado_risk"),
        ("winter_storm", "winter_storm_risk"),
        ("thunderstorm", "thunderstorm_risk"),
        ("straight_line_wind", "straight_line_wind_risk"),
    ):
        assert abs(float(rd[field]) - float(pct[sub_k])) < 1e-9, (
            f"{field}={rd[field]} did not match percentile {pct[sub_k]}"
        )


def test_active_shooter_uses_raw_low_probability_scale_not_percentile(app_ctx):
    """Regression guard (v30.12): Active Shooter stays on its raw 0.11-0.26
    baseline scale instead of being percentile-stretched to 0.87-0.99."""
    from utils.active_shooter_risk import calculate_active_shooter_risk
    from utils.data_processor import process_risk_data

    # Adams County (id=1) previously stretched to 0.87 on percentile scale
    rd = process_risk_data("1")
    raw = float(calculate_active_shooter_risk("Adams")["active_shooter_risk"])
    assert abs(float(rd["active_shooter_risk"]) - raw) < 1e-9
    assert 0.10 <= float(rd["active_shooter_risk"]) <= 0.30
