def test_existing_pages_serve_html(client):
    for path in ("/", "/agent1", "/agent2", "/agent3"):
        r = client.get(path)
        assert r.status_code == 200, path
        assert "text/html" in r.headers["content-type"]


def test_fleet_page_404_until_built(client):
    from backend.routes.pages import FRONTEND

    expected = 200 if (FRONTEND / "fleet.html").exists() else 404
    assert client.get("/fleet").status_code == expected


def test_fleet_page_and_its_modules_are_served(client):
    page = client.get("/fleet")
    assert page.status_code == 200
    for module in ("/static/js/rosbridge.js", "/static/js/fleetview.js"):
        r = client.get(module)
        assert r.status_code == 200, module
        assert "javascript" in r.headers["content-type"], module


def test_fleet_page_loads_no_third_party_script_and_stores_no_tokens(client):
    html = client.get("/fleet").text
    import re
    srcs = re.findall(r'<script[^>]*src="([^"]+)"', html)
    assert all(s.startswith("/static/") for s in srcs), srcs
    assert "localStorage" not in html
    assert 'from "/static/js/rosbridge.js"' in html
