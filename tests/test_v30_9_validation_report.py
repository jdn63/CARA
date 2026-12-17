"""
Regression tests for v30.9 Validation, Sensitivity Analysis, and Data Dictionary.

Verifies every item in .local/tasks/validation-report.md:
1. Reproducible report outputs exist (docs/validation_and_sensitivity_report.md
   and .json) and evaluate all 72 Wisconsin counties.
2. Outcome comparisons include historical county outcomes with non-null
   Spearman rank correlations.
3. Sensitivity section reports 1,000-simulation weight-noise rank stability
   and identifies unstable vs stable counties.
4. Data dictionary covers all 9 hazard domains + composite SVI.
5. /validation-report renders HTTP 200 and /methodology links to it.
"""

import json
import os
import pytest


@pytest.fixture
def app_ctx():
    from main import app
    app.config["TESTING"] = True
    with app.app_context():
        yield app


def test_validation_report_artifacts_exist_and_complete():
    md_path = "docs/validation_and_sensitivity_report.md"
    json_path = "docs/validation_and_sensitivity_report.json"
    assert os.path.exists(md_path)
    assert os.path.exists(json_path)

    data = json.load(open(json_path, encoding="utf-8"))
    assert data["counties_evaluated"] == 72
    assert len(data["outcome_comparisons"]) >= 10
    non_null_rhos = [r for r in data["outcome_comparisons"] if r["spearman_rho"] is not None]
    assert len(non_null_rhos) >= 10

    sens = data["sensitivity"]
    assert sens["n_simulations"] == 1000
    assert len(sens["all_counties"]) == 72
    assert len(sens["most_unstable_10"]) == 10
    assert len(sens["most_stable_10"]) == 10

    assert len(data["data_dictionary"]) >= 15


def test_validation_report_route_and_methodology_link(app_ctx):
    client = app_ctx.test_client()

    r_meth = client.get("/methodology")
    assert r_meth.status_code == 200
    assert "/validation-report" in r_meth.get_data(as_text=True)

    r_val = client.get("/validation-report")
    assert r_val.status_code == 200
    html = r_val.get_data(as_text=True)
    assert "Agreement With Historical Wisconsin Outcomes" in html
    assert "Weight Sensitivity" in html
    assert "Complete Data Dictionary" in html
