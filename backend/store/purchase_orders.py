"""
Purchase orders from the supplier agent (or the fixed demo set), and the
approve/reject decision that turns an approved PO into robot putaway tasks.
"""
import json
import sqlite3
from pathlib import Path

from . import tasks
from .db import utcnow, write_txn

DEMO_POS = Path(__file__).resolve().parent.parent / "data" / "sample" / "demo_pos.json"


def as_qty(value) -> int | None:
    """LLMs return 120, 120.0 or "120": accept whole positive numbers, reject the rest."""
    if isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    return value if isinstance(value, int) and value > 0 else None


def _valid(conn: sqlite3.Connection, po: dict) -> bool:
    if as_qty(po.get("order_qty")) is None:
        return False
    if not po.get("po_number") or not po.get("item_id"):
        return False
    return conn.execute("SELECT 1 FROM items WHERE item_id = ?", (po["item_id"],)).fetchone() is not None


def save_pos(conn: sqlite3.Connection, pos: list[dict], source: str) -> list[str]:
    """Store POs (one line each, as the supplier agent produces them). Invalid or duplicate POs are skipped."""
    saved = []
    with write_txn(conn):
        for po in pos:
            if not _valid(conn, po):
                continue
            cur = conn.execute(
                "INSERT OR IGNORE INTO purchase_orders"
                " (po_number, source, supplier_id, supplier_name, urgency, total_cost, payload, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (po["po_number"], source, po.get("selected_supplier_id"), po.get("selected_supplier_name"),
                 po.get("urgency"), po.get("total_cost"), json.dumps(po), utcnow()),
            )
            if cur.rowcount == 0:
                continue
            conn.execute(
                "INSERT INTO po_lines (po_number, item_id, qty, unit_price) VALUES (?, ?, ?, ?)",
                (po["po_number"], po["item_id"], as_qty(po["order_qty"]), po.get("unit_price")),
            )
            saved.append(po["po_number"])
    return saved


def _task_ids(conn: sqlite3.Connection, po_number: str) -> list[int]:
    rows = conn.execute(
        "SELECT id FROM tasks WHERE kind = 'putaway' AND source_ref = ? ORDER BY id", (po_number,)
    ).fetchall()
    return [r[0] for r in rows]


def _status(conn: sqlite3.Connection, po_number: str) -> str | None:
    row = conn.execute("SELECT status FROM purchase_orders WHERE po_number = ?", (po_number,)).fetchone()
    return row["status"] if row else None


def decide(conn: sqlite3.Connection, po_number: str, status: str, create_tasks: bool) -> dict:
    """Record a decision. Decisions are final; approving (in local mode) creates one putaway per line."""
    with write_txn(conn):
        current = _status(conn, po_number)
        if current is None:
            raise tasks.NotFound(po_number)
        if current == status:
            return {"po_number": po_number, "status": status, "task_ids": _task_ids(conn, po_number)}
        if current != "pending":
            raise tasks.InvalidTransition(f"PO already {current}")
        conn.execute(
            "UPDATE purchase_orders SET status = ?, decided_at = ? WHERE po_number = ?",
            (status, utcnow(), po_number),
        )
        if status == "approved" and create_tasks:
            lines = conn.execute(
                "SELECT item_id, qty FROM po_lines WHERE po_number = ? ORDER BY id", (po_number,)
            ).fetchall()
            for line in lines:
                tasks.create_putaway(conn, line["item_id"], line["qty"], po_number, commit=False)
    return {"po_number": po_number, "status": status, "task_ids": _task_ids(conn, po_number)}


def list_pos(conn: sqlite3.Connection) -> list[dict]:
    """Stored POs (demo and LLM), oldest first, with their decision and any putaway task ids."""
    rows = conn.execute(
        "SELECT po_number, source, status, payload FROM purchase_orders ORDER BY created_at, po_number"
    ).fetchall()
    out = []
    for r in rows:
        po = json.loads(r["payload"])
        out.append({**po, "po_number": r["po_number"], "source": r["source"], "status": r["status"],
                    "task_ids": _task_ids(conn, r["po_number"])})
    return out


def list_decisions(conn: sqlite3.Connection) -> dict[str, str]:
    rows = conn.execute(
        "SELECT po_number, status FROM purchase_orders WHERE status != 'pending' ORDER BY decided_at"
    ).fetchall()
    return {r["po_number"]: r["status"] for r in rows}


def load_demo_pos(conn: sqlite3.Connection) -> list[dict]:
    demo = json.loads(DEMO_POS.read_text(encoding="utf-8"))
    save_pos(conn, demo, source="demo")
    return demo
