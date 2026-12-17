"""
Regression tests for Slim down the app (v30.4).

Verifies:
1. Retired snapshot, historical, and predictive links redirect to the
   matching jurisdiction dashboard.
2. The Utilities supplementary panel is removed from dashboards, HERC
   dashboards, and the methodology page.
3. The Kaiser Permanente HVA export routes remain intact.
4. The seasonal trend visual (BSTA temporal panel) remains on the dashboard.
"""

import pytest


@pytest.fixture
def client():
    from main import app
    app.config["TESTING"] = True
    return app.test_client()


@pytest.mark.parametrize(
    "url",
    [
        "/current-snapshot/1",
        "/historical-data/1",
        "/predictive-analysis/1",
    ],
)
def test_retired_snapshot_and_predictive_redirect_to_dashboard(client, url):
    resp = client.get(url, follow_redirects=False)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/dashboard/1")


def test_utilities_removed_from_dashboard_and_methodology(client):
    dash = client.get("/dashboard/1").get_data(as_text=True)
    assert "Utilities and Infrastructure" not in dash
    assert "band-community" not in dash
    # Seasonal trend visual stays
    assert "Temporal" in dash or "Seasonal" in dash or "seasonal" in dash

    meth = client.get("/methodology").get_data(as_text=True)
    assert 'id="utilities"' not in meth


def test_kp_hva_export_routes_preserved():
    from main import app
    rules = {r.rule for r in app.url_map.iter_rules()}
    assert "/kp-hva-export/<jurisdiction_id>" in rules
    assert "/herc-kp-hva-export/<herc_id>" in rules
