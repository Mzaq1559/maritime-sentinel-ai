from fastapi.testclient import TestClient

from app.api.main import app

client = TestClient(app)


def test_dashboard_is_served_from_root():
    response = client.get("/")
    assert response.status_code == 200
    assert "MARITIME SENTINEL" in response.text
    assert 'id="map"' in response.text


def test_dashboard_assets_are_served():
    response = client.get("/assets/styles.css")
    assert response.status_code == 200
    assert "--cyan" in response.text


def test_health_is_public_and_reports_prototype_mode():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "mode": "prototype"}
