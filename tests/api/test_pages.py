def test_existing_pages_serve_html(client):
    for path in ("/", "/agent1", "/agent2", "/agent3"):
        r = client.get(path)
        assert r.status_code == 200, path
        assert "text/html" in r.headers["content-type"]


def test_fleet_page_404_until_built(client):
    from backend.routes.pages import FRONTEND

    expected = 200 if (FRONTEND / "fleet.html").exists() else 404
    assert client.get("/fleet").status_code == expected
