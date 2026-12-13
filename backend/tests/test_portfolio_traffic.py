"""HTTP checks for the traffic dashboard shell."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_traffic_page_is_available_without_exposing_device_data():
    response = client.get("/portfolio/traffic")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert response.headers["cache-control"] == "no-store"
    assert "Sign in to NetPulse" in response.text
    assert 'id="traffic-panel" hidden' in response.text


def test_traffic_page_is_hidden_from_openapi():
    assert "/portfolio/traffic" not in app.openapi()["paths"]


def test_overview_links_to_interface_traffic():
    response = client.get("/portfolio")

    assert response.status_code == 200
    assert 'href="/portfolio/traffic"' in response.text
