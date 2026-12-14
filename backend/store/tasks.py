"""
Robot tasks as chainly sees them, and the state machine the ROS bridge drives.

Terminal states are final, so a re-sent 'completed' can't apply stock twice.
"""
import sqlite3

from . import stock
from .db import utcnow, write_txn

OPEN = stock.OPEN_STATUSES
TERMINAL = ("completed", "failed", "cancelled")
ALL_STATUSES = OPEN + TERMINAL

TRANSITIONS: dict[str, tuple[str, ...]] = {
    "pending": ("queued", "cancelled"),
    "queued": ("assigned", "cancelled", "failed"),
    "assigned": ("active", "requeued", "cancelled", "failed"),
    "active": ("completed", "requeued", "failed", "cancelled"),
    "requeued": ("assigned", "cancelled", "failed"),
}

_COLUMNS = "id, kind, item_id, qty, from_loc, to_loc, source_ref, status, robot, created_at, updated_at"


class NotFound(Exception):
    pass


class InvalidTransition(Exception):
    pass


class InsufficientStock(Exception):
    def __init__(self, available: int):
        super().__init__(f"Only {available} available")
        self.available = available


def _item_exists(conn: sqlite3.Connection, item_id: str) -> bool:
    return conn.execute("SELECT 1 FROM items WHERE item_id = ?", (item_id,)).fetchone() is not None


def _insert(conn, kind: str, item_id: str, qty: int, from_loc: str, to_loc: str, source_ref) -> int:
    now = utcnow()
    cur = conn.execute(
        "INSERT INTO tasks (kind, item_id, qty, from_loc, to_loc, source_ref, status, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
        (kind, item_id, qty, from_loc, to_loc, source_ref, now, now),
    )
    conn.execute(
        "INSERT INTO task_events (task_id, status, at) VALUES (?, 'pending', ?)", (cur.lastrowid, now)
    )
    return cur.lastrowid


def create_putaway(
    conn: sqlite3.Connection, item_id: str, qty: int, source_ref: str, commit: bool = True
) -> dict:
    """Inbound: dock -> the item's shelf slot. commit=False lets a caller batch several in one transaction."""
    if not _item_exists(conn, item_id):
        raise NotFound(item_id)
    task_id = _insert(conn, "putaway", item_id, qty, "dock", f"slot:{item_id}", source_ref)
    if commit:
        conn.commit()
    return get_task(conn, task_id)


def create_pick(conn: sqlite3.Connection, item_id: str, qty: int, source_ref: str | None) -> dict:
    """Outbound: shelf slot -> packing station. Reserves stock until the task closes."""
    with write_txn(conn):
        if not _item_exists(conn, item_id):
            raise NotFound(item_id)
        available = stock.available_stock(conn, item_id)
        if qty > available:
            raise InsufficientStock(available)
        task_id = _insert(conn, "pick", item_id, qty, f"slot:{item_id}", "packing", source_ref)
    return get_task(conn, task_id)


def get_task(conn: sqlite3.Connection, task_id: int) -> dict:
    row = conn.execute(f"SELECT {_COLUMNS} FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise NotFound(task_id)
    return dict(row)


def list_tasks(conn: sqlite3.Connection, status: str | None = None) -> list[dict]:
    if status is None:
        rows = conn.execute(f"SELECT {_COLUMNS} FROM tasks ORDER BY id DESC").fetchall()
    else:
        rows = conn.execute(
            f"SELECT {_COLUMNS} FROM tasks WHERE status = ? ORDER BY id DESC", (status,)
        ).fetchall()
    return [dict(r) for r in rows]


def apply_event(
    conn: sqlite3.Connection, task_id: int, status: str, robot: str | None, detail: str | None
) -> dict:
    """Move a task to `status`; on 'completed' the stock change lands in the same transaction."""
    with write_txn(conn):
        task = get_task(conn, task_id)
        if status not in TRANSITIONS.get(task["status"], ()):
            raise InvalidTransition(f"{task['status']} -> {status}")
        now = utcnow()
        conn.execute(
            "UPDATE tasks SET status = ?, robot = COALESCE(?, robot), updated_at = ? WHERE id = ?",
            (status, robot, now, task_id),
        )
        conn.execute(
            "INSERT INTO task_events (task_id, status, robot, detail, at) VALUES (?, ?, ?, ?, ?)",
            (task_id, status, robot, detail, now),
        )
        if status == "completed":
            stock.apply_completion(conn, task)
    return get_task(conn, task_id)
