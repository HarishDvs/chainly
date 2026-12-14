"""
Stock of record. Pick tasks that are still open reserve stock, so two
dispatches can't both take the last units.
"""
import csv
import io
import sqlite3

from .db import utcnow

OPEN_STATUSES = ("pending", "queued", "assigned", "active", "requeued")

_RESERVED_SQL = (
    "SELECT COALESCE(SUM(qty), 0) FROM tasks "
    "WHERE kind = 'pick' AND item_id = ? AND status IN (?, ?, ?, ?, ?)"
)


def reserved_stock(conn: sqlite3.Connection, item_id: str) -> int:
    return conn.execute(_RESERVED_SQL, (item_id, *OPEN_STATUSES)).fetchone()[0]


def available_stock(conn: sqlite3.Connection, item_id: str) -> int:
    row = conn.execute("SELECT current_stock FROM items WHERE item_id = ?", (item_id,)).fetchone()
    if row is None:
        return 0
    return row["current_stock"] - reserved_stock(conn, item_id)


def list_stock(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT item_id, item_name, category, unit, current_stock, reorder_point, max_stock "
        "FROM items ORDER BY item_id"
    ).fetchall()
    result = []
    for r in rows:
        item = dict(r)
        item["reserved"] = reserved_stock(conn, r["item_id"])
        item["available"] = item["current_stock"] - item["reserved"]
        result.append(item)
    return result


def apply_completion(conn: sqlite3.Connection, task: dict) -> None:
    """Apply a completed task's stock change. Caller owns the transaction."""
    current = conn.execute(
        "SELECT current_stock FROM items WHERE item_id = ?", (task["item_id"],)
    ).fetchone()["current_stock"]
    note = None
    if task["kind"] == "putaway":
        delta = task["qty"]
    else:
        delta = -min(task["qty"], current)
        if task["qty"] > current:
            note = f"shortfall: wanted {task['qty']}, had {current}"
    conn.execute(
        "UPDATE items SET current_stock = current_stock + ? WHERE item_id = ?",
        (delta, task["item_id"]),
    )
    conn.execute(
        "INSERT INTO stock_moves (item_id, delta, reason, task_id, note, at) VALUES (?, ?, ?, ?, ?, ?)",
        (task["item_id"], delta, task["kind"], task["id"], note, utcnow()),
    )


CSV_HEADER = ("item_id", "item_name", "category", "current_stock", "reorder_point", "max_stock", "unit")


def stock_as_csv(conn: sqlite3.Connection) -> str:
    """Current stock in the same CSV format the agent 1 upload expects."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(CSV_HEADER)
    for item in list_stock(conn):
        writer.writerow([item[col] for col in CSV_HEADER])
    return buf.getvalue()
