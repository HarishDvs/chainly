import pytest

from backend.store import stock, tasks
from backend.store.tasks import InsufficientStock, InvalidTransition


def _stock(conn, item_id):
    return conn.execute("SELECT current_stock FROM items WHERE item_id = ?", (item_id,)).fetchone()[0]


def _walk_to_completed(conn, task_id, robot="robot1"):
    for status in ("queued", "assigned", "active", "completed"):
        tasks.apply_event(conn, task_id, status, robot, None)


def test_putaway_completion_adds_stock(conn):
    t = tasks.create_putaway(conn, "ITM002", 120, "PO-X")
    assert (t["from_loc"], t["to_loc"], t["status"]) == ("dock", "slot:ITM002", "pending")
    _walk_to_completed(conn, t["id"])
    assert _stock(conn, "ITM002") == 18 + 120
    moves = conn.execute("SELECT delta, reason, task_id FROM stock_moves").fetchall()
    assert [tuple(m) for m in moves] == [(120, "putaway", t["id"])]


def test_double_completion_rejected_stock_once(conn):
    t = tasks.create_putaway(conn, "ITM002", 10, "PO-X")
    _walk_to_completed(conn, t["id"])
    with pytest.raises(InvalidTransition):
        tasks.apply_event(conn, t["id"], "completed", "robot1", None)
    assert _stock(conn, "ITM002") == 28


def test_illegal_transition(conn):
    t = tasks.create_putaway(conn, "ITM002", 10, "PO-X")
    with pytest.raises(InvalidTransition):
        tasks.apply_event(conn, t["id"], "completed", None, None)
    assert tasks.get_task(conn, t["id"])["status"] == "pending"


def test_pick_reserves_and_blocks_overpick(conn):
    t = tasks.create_pick(conn, "ITM002", 10, None)
    assert (t["from_loc"], t["to_loc"]) == ("slot:ITM002", "packing")
    with pytest.raises(InsufficientStock):
        tasks.create_pick(conn, "ITM002", 9, None)
    assert stock.available_stock(conn, "ITM002") == 8


def test_pick_shortfall_clamps_at_zero(conn):
    t = tasks.create_pick(conn, "ITM002", 10, None)
    conn.execute("UPDATE items SET current_stock = 4 WHERE item_id = ?", ("ITM002",))
    conn.commit()
    _walk_to_completed(conn, t["id"])
    assert _stock(conn, "ITM002") == 0
    move = conn.execute("SELECT delta, note FROM stock_moves").fetchone()
    assert move["delta"] == -4
    assert move["note"].startswith("shortfall")


def test_events_logged_per_transition(conn):
    t = tasks.create_putaway(conn, "ITM002", 10, "PO-X")
    _walk_to_completed(conn, t["id"])
    rows = conn.execute(
        "SELECT status FROM task_events WHERE task_id = ? ORDER BY id", (t["id"],)
    ).fetchall()
    assert [r[0] for r in rows] == ["pending", "queued", "assigned", "active", "completed"]


def test_unknown_item_pick_not_found(conn):
    with pytest.raises(tasks.NotFound):
        tasks.create_pick(conn, "ITM999", 1, None)
