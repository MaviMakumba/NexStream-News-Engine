"""/docs herkese açık (geliştirici portalı), ama /admin/* uçları şemada görünmemeli."""


def test_admin_paths_hidden_from_public_openapi_schema(app_client):
    """/admin/* uçları public OpenAPI şemasında (dolayısıyla /docs'ta) görünmemeli."""
    resp = app_client.get("/openapi.json")
    assert resp.status_code == 200
    paths = resp.json()["paths"]
    admin_paths = [p for p in paths if p.startswith("/admin")]
    assert admin_paths == [], f"Admin path'leri hâlâ public şemada görünüyor: {admin_paths}"


def test_normal_endpoints_still_visible_in_openapi_schema(app_client):
    """Sadece admin gizlendi — normal/public uçlar şemadan kaybolmamalı."""
    resp = app_client.get("/openapi.json")
    paths = resp.json()["paths"]
    assert "/news/search" in paths
    assert "/feed.xml" in paths
