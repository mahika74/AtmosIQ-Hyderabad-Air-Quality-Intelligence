from __future__ import annotations

from fastapi.testclient import TestClient

from app import main


def test_security_headers_are_present_on_api_responses():
    response = TestClient(main.app).get("/api/v1/health")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "geolocation=()" in response.headers["permissions-policy"]


def test_root_falls_back_to_api_info_when_frontend_is_not_built(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "FRONTEND_DIST", tmp_path / "dist")
    response = TestClient(main.app).get("/")
    assert response.status_code == 200
    assert response.json()["name"] == "AtmosIQ API"
    assert response.json()["frontend"] == "not_built"


def test_root_serves_production_frontend_index(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><div id='root'>AtmosIQ</div>", encoding="utf-8")
    monkeypatch.setattr(main, "FRONTEND_DIST", dist)

    monkeypatch.setattr(main, "IS_PRODUCTION", True)
    response = TestClient(main.app).get("/")
    assert response.status_code == 200
    assert "AtmosIQ" in response.text
    assert "text/html" in response.headers["content-type"]


def test_production_spa_route_falls_back_to_index(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><div id='root'>SPA</div>", encoding="utf-8")
    monkeypatch.setattr(main, "FRONTEND_DIST", dist)
    monkeypatch.setattr(main, "IS_PRODUCTION", True)

    response = TestClient(main.app).get("/stations")
    assert response.status_code == 200
    assert "SPA" in response.text


def test_static_assets_are_served_and_missing_assets_404(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text("<div id='root'></div>", encoding="utf-8")
    (assets / "app.js").write_text("console.log('AtmosIQ')", encoding="utf-8")
    monkeypatch.setattr(main, "FRONTEND_DIST", dist)
    monkeypatch.setattr(main, "IS_PRODUCTION", True)

    client = TestClient(main.app)
    asset = client.get("/assets/app.js")
    missing = client.get("/assets/missing.js")
    assert asset.status_code == 200
    assert "AtmosIQ" in asset.text
    assert missing.status_code == 404


def test_unknown_api_route_does_not_return_frontend_index(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<div id='root'>SPA</div>", encoding="utf-8")
    monkeypatch.setattr(main, "FRONTEND_DIST", dist)
    monkeypatch.setattr(main, "IS_PRODUCTION", True)

    response = TestClient(main.app).get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert "SPA" not in response.text


def test_frontend_path_traversal_is_rejected(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    dist.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("not for the browser", encoding="utf-8")
    monkeypatch.setattr(main, "FRONTEND_DIST", dist)
    monkeypatch.setattr(main, "IS_PRODUCTION", True)

    response = TestClient(main.app).get("/%2e%2e/secret.txt")
    assert response.status_code in (404, 400)
    assert "not for the browser" not in response.text


def test_api_is_read_only_and_rejects_write_methods():
    client = TestClient(main.app)
    response = client.post("/api/v1/overview", json={"pollutant_observations": 0})
    assert response.status_code == 405
