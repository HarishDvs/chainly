import backend.main as main


def _load_demo(client):
    r = client.post("/api/warehouse/demo-pos")
    assert r.status_code == 200
    return r.json()["purchase_orders"]


def test_demo_pos_endpoint(client):
    pos = _load_demo(client)
    assert [p["po_number"] for p in pos] == ["PO-DEMO-001", "PO-DEMO-002", "PO-DEMO-003"]


def test_demo_pos_forbidden_when_not_local(client, monkeypatch):
    monkeypatch.setenv("WAREHOUSE_MODE", "eb")
    assert client.post("/api/warehouse/demo-pos").status_code == 403


def test_approve_returns_task_ids(client):
    _load_demo(client)
    r = client.post("/api/agent3/decisions", json={"po_number": "PO-DEMO-001", "status": "approved"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["status"] == "approved" and len(body["task_ids"]) == 1
    pending = client.get("/api/warehouse/tasks?status=pending").json()["tasks"]
    assert pending[0]["source_ref"] == "PO-DEMO-001"


def test_flip_decision_409(client):
    _load_demo(client)
    client.post("/api/agent3/decisions", json={"po_number": "PO-DEMO-001", "status": "approved"})
    r = client.post("/api/agent3/decisions", json={"po_number": "PO-DEMO-001", "status": "rejected"})
    assert r.status_code == 409


def test_unknown_po_404(client):
    r = client.post("/api/agent3/decisions", json={"po_number": "PO-NOPE", "status": "approved"})
    assert r.status_code == 404


def test_bad_status_400(client):
    _load_demo(client)
    r = client.post("/api/agent3/decisions", json={"po_number": "PO-DEMO-001", "status": "maybe"})
    assert r.status_code == 400


def test_approve_not_local_records_no_tasks(client, monkeypatch):
    _load_demo(client)
    monkeypatch.setenv("WAREHOUSE_MODE", "eb")
    r = client.post("/api/agent3/decisions", json={"po_number": "PO-DEMO-001", "status": "approved"})
    assert r.status_code == 200 and r.json()["task_ids"] == []
    assert client.get("/api/agent3/decisions").json() == {"decisions": {"PO-DEMO-001": "approved"}}


def test_get_decisions_shape(client):
    assert client.get("/api/agent3/decisions").json() == {"decisions": {}}


def test_analyze_persists_llm_pos(client, monkeypatch):
    po = {"po_number": "PO-20261214-001", "item_id": "ITM002", "order_qty": 50, "unit_price": 12.5,
          "selected_supplier_id": "SUP001", "selected_supplier_name": "PackMaster",
          "urgency": "critical", "total_cost": 625.0}
    monkeypatch.setattr(main, "GROQ_KEY", "fake-key")
    monkeypatch.setattr(main.logistics_graph, "invoke", lambda state: {"purchase_orders": [po]})
    csv_bytes = open("backend/data/sample/inventory.csv", "rb").read()
    r = client.post("/api/agent1/analyze", files={"file": ("inv.csv", csv_bytes, "text/csv")})
    assert r.status_code == 200
    r = client.post("/api/agent3/decisions", json={"po_number": "PO-20261214-001", "status": "approved"})
    assert r.status_code == 200 and len(r.json()["task_ids"]) == 1
