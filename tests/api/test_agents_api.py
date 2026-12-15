"""Endpoints behind the redesigned agent pages: overview numbers and the stored PO list."""


def test_overview_uses_live_stock(client):
    body = client.get("/api/agents/overview").json()
    assert body["threshold"] == 20
    ids = [i["item_id"] for i in body["items"]]
    assert ids[0] == "ITM001" and len(ids) == 12
    first = body["items"][0]
    for key in ("stock_pct", "avg_daily", "days_of_cover", "flagged", "reasons", "sales"):
        assert key in first
    assert len(body["sales_history"]["ITM001"]) == 90
    assert body["suppliers_by_item"]["ITM001"]


def test_overview_reflects_stock_moves(client):
    before = client.get("/api/agents/overview").json()["items"][0]["current_stock"]
    t = client.post("/api/warehouse/tasks", json={"item_id": "ITM001", "qty": 5}).json()
    for status in ("queued", "assigned", "active", "completed"):
        r = client.post(f"/api/warehouse/tasks/{t['id']}/events", json={"status": status, "robot": "robot1"},
                        headers={"X-Bridge-Token": "test-token"})
        assert r.status_code == 200, r.text
    after = client.get("/api/agents/overview").json()["items"][0]["current_stock"]
    assert after == before - 5


def test_list_purchase_orders(client):
    assert client.get("/api/warehouse/purchase-orders").json() == {"purchase_orders": []}
    client.post("/api/warehouse/demo-pos")
    client.post("/api/agent3/decisions", json={"po_number": "PO-DEMO-002", "status": "approved"})
    pos = client.get("/api/warehouse/purchase-orders").json()["purchase_orders"]
    assert [p["po_number"] for p in pos] == ["PO-DEMO-001", "PO-DEMO-002", "PO-DEMO-003"]
    by_no = {p["po_number"]: p for p in pos}
    assert by_no["PO-DEMO-001"]["status"] == "pending" and by_no["PO-DEMO-001"]["task_ids"] == []
    assert by_no["PO-DEMO-002"]["status"] == "approved" and len(by_no["PO-DEMO-002"]["task_ids"]) == 1
    assert by_no["PO-DEMO-001"]["item_id"] == "ITM002" and by_no["PO-DEMO-001"]["order_qty"] == 120
