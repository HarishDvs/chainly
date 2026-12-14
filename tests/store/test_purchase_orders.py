import pytest

from backend.store import purchase_orders as pos
from backend.store import tasks


def _po(po_number, item_id="ITM002", qty=10):
    return {"po_number": po_number, "item_id": item_id, "order_qty": qty, "unit_price": 1.0,
            "selected_supplier_id": "SUP001", "selected_supplier_name": "PackMaster",
            "urgency": "high", "total_cost": 10.0}


def test_save_pos_skips_unknown_item_and_bad_qty(conn):
    saved = pos.save_pos(conn, [_po("PO-1"), _po("PO-2", item_id="ITM999"),
                                _po("PO-3", qty=0), _po("PO-4", qty="lots")], source="llm")
    assert saved == ["PO-1"]
    assert conn.execute("SELECT COUNT(*) FROM po_lines").fetchone()[0] == 1


def test_save_pos_duplicate_ignored(conn):
    pos.save_pos(conn, [_po("PO-1")], source="llm")
    assert pos.save_pos(conn, [_po("PO-1", qty=99)], source="llm") == []
    assert conn.execute("SELECT qty FROM po_lines").fetchone()[0] == 10


def test_approve_creates_one_putaway_per_line(conn):
    pos.load_demo_pos(conn)
    result = pos.decide(conn, "PO-DEMO-001", "approved", create_tasks=True)
    assert result["status"] == "approved" and len(result["task_ids"]) == 1
    t = tasks.get_task(conn, result["task_ids"][0])
    assert (t["kind"], t["item_id"], t["qty"], t["from_loc"], t["to_loc"], t["source_ref"], t["status"]) == (
        "putaway", "ITM002", 120, "dock", "slot:ITM002", "PO-DEMO-001", "pending")


def test_repeat_approve_idempotent(conn):
    pos.load_demo_pos(conn)
    first = pos.decide(conn, "PO-DEMO-001", "approved", create_tasks=True)
    again = pos.decide(conn, "PO-DEMO-001", "approved", create_tasks=True)
    assert again["task_ids"] == first["task_ids"]
    assert len(tasks.list_tasks(conn)) == 1


def test_flip_decision_rejected(conn):
    pos.load_demo_pos(conn)
    pos.decide(conn, "PO-DEMO-001", "approved", create_tasks=True)
    with pytest.raises(tasks.InvalidTransition):
        pos.decide(conn, "PO-DEMO-001", "rejected", create_tasks=True)


def test_unknown_po(conn):
    with pytest.raises(tasks.NotFound):
        pos.decide(conn, "PO-NOPE", "approved", create_tasks=True)


def test_list_decisions_only_decided(conn):
    pos.load_demo_pos(conn)
    pos.decide(conn, "PO-DEMO-002", "rejected", create_tasks=True)
    assert pos.list_decisions(conn) == {"PO-DEMO-002": "rejected"}


def test_save_pos_accepts_whole_number_float_and_digit_string(conn):
    saved = pos.save_pos(conn, [_po("PO-F", qty=120.0), _po("PO-S", qty="60"), _po("PO-H", qty=12.5)], source="llm")
    assert saved == ["PO-F", "PO-S"]
    qtys = [r[0] for r in conn.execute("SELECT qty FROM po_lines ORDER BY id")]
    assert qtys == [120, 60]
