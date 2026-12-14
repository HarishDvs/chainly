def test_layout_endpoint(client):
    r = client.get("/api/warehouse/layout")
    assert r.status_code == 200
    data = r.json()
    slots = [k for k in data["locations"] if k.startswith("slot:")]
    assert len(slots) == 12
    assert data["locations"]["slot:ITM001"]["aisle"] == "aisle1"
    assert {"dock", "packing", "charger1"} <= set(data["locations"])
