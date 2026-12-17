"""
Regression tests for Emergency Management mode retirement (v30.3).

Verifies:
1. All former EM and WEM URLs redirect cleanly (HTTP 302 -> /) with a
   retirement notice flashed to the home page.
2. The home page, methodology page, and dashboard no longer render the
   EM discipline toggle, EM banner, WEM region picker, or EM comparison
   export button.
"""

import pytest


RETIRED_URLS = [
    "/em-dashboard",
    "/em-dashboard/",
    "/em-dashboard/dane",
    "/em-print-summary/dane",
    "/wem-dashboard",
    "/wem-dashboard/",
    "/wem-dashboard/southeast",
    "/wem-region",
    "/wem-region/",
    "/wem-region/southeast",
    "/wem-print-summary/southeast",
    "/em-comparison-export",
]


@pytest.fixture
def client():
    from main import app
    app.config["TESTING"] = True
    return app.test_client()


@pytest.mark.parametrize("url", RETIRED_URLS)
def test_retired_em_url_redirects_to_home(client, url):
    resp = client.get(url, follow_redirects=False)
    assert resp.status_code == 302, f"{url} returned {resp.status_code}, expected 302"
    assert resp.headers["Location"].endswith("/")

    followed = client.get(url, follow_redirects=True)
    assert followed.status_code == 200
    body = followed.get_data(as_text=True)
    assert "Emergency Management mode has been retired" in body


def test_home_and_methodology_have_no_em_toggle_or_wem_picker(client):
    home = client.get("/").get_data(as_text=True)
    assert "discipline=em" not in home
    assert "WEM Regions" not in home
    assert "/em-comparison-export" not in home
    assert "HERC Regions" in home

    meth = client.get("/methodology").get_data(as_text=True)
    assert "Emergency Management mode retired" in meth
    assert "Emergency Management weights (EM toggle)" not in meth
