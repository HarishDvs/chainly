import csv
import io

import backend.main as main
from backend.store.stock import stock_as_csv


def test_stock_as_csv_round_trips(conn):
    text = stock_as_csv(conn)
    assert text.splitlines()[0] == "item_id,item_name,category,current_stock,reorder_point,max_stock,unit"
    rows = list(csv.DictReader(io.StringIO(text)))
    assert len(rows) == 12
    assert next(r for r in rows if r["item_id"] == "ITM002")["current_stock"] == "18"


def test_analyze_stock_uses_db_numbers(client, conn, monkeypatch):
    conn.execute("UPDATE items SET current_stock = 7 WHERE item_id = ?", ("ITM001",))
    conn.commit()
    seen = {}

    def fake_invoke(state):
        seen["csv"] = state["inventory_csv"]
        return {}

    monkeypatch.setattr(main, "GROQ_KEY", "fake-key")
    monkeypatch.setattr(main.logistics_graph, "invoke", fake_invoke)
    r = client.post("/api/agent1/analyze-stock")
    assert r.status_code == 200
    assert "ITM001,Cardboard Boxes (Large),Packaging,7," in seen["csv"]
    assert {"agent1", "agent2", "agent3"} <= set(r.json())


def test_analyze_stock_no_groq_key_500(client, monkeypatch):
    monkeypatch.setattr(main, "GROQ_KEY", "")
    assert client.post("/api/agent1/analyze-stock").status_code == 500
