"""
Two requests racing on the same task / item / PO, each with its own connection
(as FastAPI's threadpool does). A sleep injected right after the 'read' step
widens the check-then-write window so the race is reproducible.
"""
import threading
import time

from backend.store import purchase_orders as pos
from backend.store import stock, tasks
from backend.store.db import connect


def _race(db_file, fn):
    results, barrier = [], threading.Barrier(2)

    def worker():
        c = connect(db_file)
        barrier.wait()
        try:
            fn(c)
            results.append("ok")
        except Exception as e:  # noqa: BLE001 - the test inspects which error
            results.append(type(e).__name__)
        finally:
            c.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    return sorted(results)


def _slow(monkeypatch, module, name):
    original = getattr(module, name)

    def slowed(*args, **kwargs):
        value = original(*args, **kwargs)
        time.sleep(0.3)
        return value

    monkeypatch.setattr(module, name, slowed)


def test_concurrent_completion_applies_stock_once(conn, db_file, monkeypatch):
    t = tasks.create_putaway(conn, "ITM001", 5, "PO-X")
    for status in ("queued", "assigned", "active"):
        tasks.apply_event(conn, t["id"], status, "robot1", None)
    _slow(monkeypatch, tasks, "get_task")
    results = _race(db_file, lambda c: tasks.apply_event(c, t["id"], "completed", "robot1", None))
    assert results == ["InvalidTransition", "ok"]
    assert conn.execute("SELECT current_stock FROM items WHERE item_id='ITM001'").fetchone()[0] == 455
    assert conn.execute("SELECT COUNT(*) FROM stock_moves").fetchone()[0] == 1


def test_concurrent_picks_cannot_oversell(conn, db_file, monkeypatch):
    _slow(monkeypatch, stock, "available_stock")
    results = _race(db_file, lambda c: tasks.create_pick(c, "ITM002", 18, None))
    assert results == ["InsufficientStock", "ok"]
    assert stock.available_stock(conn, "ITM002") == 0


def test_concurrent_approvals_create_tasks_once(conn, db_file, monkeypatch):
    pos.load_demo_pos(conn)
    _slow(monkeypatch, pos, "_status")
    results = _race(db_file, lambda c: pos.decide(c, "PO-DEMO-001", "approved", create_tasks=True))
    assert results == ["ok", "ok"]  # the loser sees it already approved (idempotent)
    assert len(tasks.list_tasks(conn)) == 1


def test_concurrent_approve_and_reject_one_wins(conn, db_file, monkeypatch):
    pos.load_demo_pos(conn)
    _slow(monkeypatch, pos, "_status")
    calls = iter(["approved", "rejected"])
    lock = threading.Lock()

    def decide(c):
        with lock:
            status = next(calls)
        pos.decide(c, "PO-DEMO-001", status, create_tasks=True)

    results = _race(db_file, decide)
    assert results == ["InvalidTransition", "ok"]
    final = conn.execute("SELECT status FROM purchase_orders WHERE po_number='PO-DEMO-001'").fetchone()[0]
    n_tasks = len(tasks.list_tasks(conn))
    assert (final, n_tasks) in {("approved", 1), ("rejected", 0)}
