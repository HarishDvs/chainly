from tests.conftest import BRIDGE_TOKEN

AUTH = {"X-Bridge-Token": BRIDGE_TOKEN}


def _stock_of(client, item_id):
    items = client.get("/api/warehouse/stock").json()["items"]
    return next(i for i in items if i["item_id"] == item_id)


def test_stock_lists_12(client):
    r = client.get("/api/warehouse/stock")
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 12
    assert {"item_id", "current_stock", "reserved", "available"} <= set(items[0])


def test_dispatch_creates_pick_201(client):
    r = client.post("/api/warehouse/tasks", json={"item_id": "ITM001", "qty": 5})
    assert r.status_code == 201
    body = r.json()
    assert (body["kind"], body["status"], body["to_loc"]) == ("pick", "pending", "packing")
    assert _stock_of(client, "ITM001")["available"] == 445


def test_dispatch_overpick_409(client):
    r = client.post("/api/warehouse/tasks", json={"item_id": "ITM002", "qty": 19})
    assert r.status_code == 409
    assert r.json()["detail"] == "Only 18 available"


def test_dispatch_unknown_item_404(client):
    r = client.post("/api/warehouse/tasks", json={"item_id": "ITM999", "qty": 1})
    assert r.status_code == 404


def test_dispatch_bad_qty_422(client):
    for qty in (0, 10001):
        r = client.post("/api/warehouse/tasks", json={"item_id": "ITM001", "qty": qty})
        assert r.status_code == 422


def test_dispatch_forbidden_when_not_local(client, monkeypatch):
    monkeypatch.setenv("WAREHOUSE_MODE", "eb")
    r = client.post("/api/warehouse/tasks", json={"item_id": "ITM001", "qty": 1})
    assert r.status_code == 403
    assert "WAREHOUSE_MODE" in r.json()["detail"]


def test_event_requires_token(client):
    t = client.post("/api/warehouse/tasks", json={"item_id": "ITM001", "qty": 1}).json()
    url = f"/api/warehouse/tasks/{t['id']}/events"
    assert client.post(url, json={"status": "queued"}).status_code == 401
    assert client.post(url, json={"status": "queued"}, headers={"X-Bridge-Token": "nope"}).status_code == 401


def test_event_token_unconfigured_503(client, monkeypatch):
    t = client.post("/api/warehouse/tasks", json={"item_id": "ITM001", "qty": 1}).json()
    monkeypatch.delenv("WAREHOUSE_BRIDGE_TOKEN")
    r = client.post(f"/api/warehouse/tasks/{t['id']}/events", json={"status": "queued"}, headers=AUTH)
    assert r.status_code == 503


def test_event_flow_completes_and_updates_stock(client):
    t = client.post("/api/warehouse/tasks", json={"item_id": "ITM001", "qty": 5}).json()
    url = f"/api/warehouse/tasks/{t['id']}/events"
    for status in ("queued", "assigned", "active", "completed"):
        r = client.post(url, json={"status": status, "robot": "robot1"}, headers=AUTH)
        assert r.status_code == 200, r.text
    assert r.json()["status"] == "completed"
    assert _stock_of(client, "ITM001")["current_stock"] == 445


def test_event_illegal_409(client):
    t = client.post("/api/warehouse/tasks", json={"item_id": "ITM001", "qty": 1}).json()
    r = client.post(f"/api/warehouse/tasks/{t['id']}/events", json={"status": "completed"}, headers=AUTH)
    assert r.status_code == 409


def test_event_unknown_task_404(client):
    r = client.post("/api/warehouse/tasks/9999/events", json={"status": "queued"}, headers=AUTH)
    assert r.status_code == 404


def test_event_bad_robot_name_422(client):
    t = client.post("/api/warehouse/tasks", json={"item_id": "ITM001", "qty": 1}).json()
    r = client.post(
        f"/api/warehouse/tasks/{t['id']}/events",
        json={"status": "queued", "robot": "robot1; DROP TABLE"},
        headers=AUTH,
    )
    assert r.status_code == 422


def test_tasks_filter_by_status(client):
    a = client.post("/api/warehouse/tasks", json={"item_id": "ITM001", "qty": 1}).json()
    client.post("/api/warehouse/tasks", json={"item_id": "ITM001", "qty": 1})
    client.post(f"/api/warehouse/tasks/{a['id']}/events", json={"status": "queued"}, headers=AUTH)
    pending = client.get("/api/warehouse/tasks?status=pending").json()["tasks"]
    queued = client.get("/api/warehouse/tasks?status=queued").json()["tasks"]
    assert len(pending) == 1 and len(queued) == 1
    assert client.get("/api/warehouse/tasks").json()["tasks"][0]["id"] > a["id"]  # newest first
    assert client.get("/api/warehouse/tasks?status=bogus").status_code == 422
