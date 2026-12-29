from fastapi.testclient import TestClient
from homepilot.core.config import Settings
from homepilot.main import create_app


def test_runtime_spa_serving_does_not_shadow_api_and_sets_production_headers(
    tmp_path, monkeypatch
) -> None:
    app_root = tmp_path / "backend" / "homepilot"
    app_root.mkdir(parents=True)
    (app_root / "main.py").write_text("", encoding="utf-8")
    static_root = tmp_path / "frontend-dist"
    assets = static_root / "assets"
    assets.mkdir(parents=True)
    (static_root / "index.html").write_text("<html>HomePilot fixture</html>", encoding="utf-8")
    (assets / "app.js").write_text("console.log('fixture')", encoding="utf-8")
    monkeypatch.setattr("homepilot.main.__file__", str(app_root / "main.py"))

    settings = Settings(
        _env_file=None,
        environment="production",
        session_cookie_secure=True,
        database_url=f"sqlite:///{tmp_path / 'frontend.db'}",
    )
    app = create_app(settings, initialize_schema=True)

    with TestClient(app, base_url="http://localhost") as client:
        page = client.get("/host")
        asset = client.get("/assets/app.js")
        api_unknown = client.get("/api/v1/unknown")
        auth_required = client.get("/api/v1/system/status")

    assert page.status_code == 200
    assert "HomePilot fixture" in page.text
    assert asset.status_code == 200
    assert "console.log" in asset.text
    assert api_unknown.status_code == 404
    assert auth_required.status_code == 401
    assert "Content-Security-Policy" in auth_required.headers
    assert auth_required.headers["X-Frame-Options"] == "DENY"
