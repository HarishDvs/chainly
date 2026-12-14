"""
SQLite connection, schema and first-run seed.

stdlib sqlite3 on purpose: one file, no server, SQL visible in the code.
Every query in backend/store uses ? placeholders, never string building.
"""
import csv
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB = BACKEND_DIR / "data" / "chainly.db"
SEED_INVENTORY = BACKEND_DIR / "data" / "sample" / "inventory.csv"

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    item_id        TEXT PRIMARY KEY,
    item_name      TEXT NOT NULL,
    category       TEXT,
    unit           TEXT,
    current_stock  INTEGER NOT NULL CHECK (current_stock >= 0),
    reorder_point  INTEGER NOT NULL,
    max_stock      INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS purchase_orders (
    po_number      TEXT PRIMARY KEY,
    source         TEXT NOT NULL CHECK (source IN ('llm', 'demo')),
    supplier_id    TEXT,
    supplier_name  TEXT,
    urgency        TEXT,
    total_cost     REAL,
    payload        TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending', 'approved', 'rejected')),
    created_at     TEXT NOT NULL,
    decided_at     TEXT
);
CREATE TABLE IF NOT EXISTS po_lines (
    id          INTEGER PRIMARY KEY,
    po_number   TEXT NOT NULL REFERENCES purchase_orders (po_number),
    item_id     TEXT NOT NULL REFERENCES items (item_id),
    qty         INTEGER NOT NULL CHECK (qty > 0),
    unit_price  REAL
);
CREATE TABLE IF NOT EXISTS tasks (
    id          INTEGER PRIMARY KEY,
    kind        TEXT NOT NULL CHECK (kind IN ('putaway', 'pick')),
    item_id     TEXT NOT NULL REFERENCES items (item_id),
    qty         INTEGER NOT NULL CHECK (qty > 0),
    from_loc    TEXT NOT NULL,
    to_loc      TEXT NOT NULL,
    source_ref  TEXT,
    status      TEXT NOT NULL,
    robot       TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks (status);
CREATE TABLE IF NOT EXISTS task_events (
    id       INTEGER PRIMARY KEY,
    task_id  INTEGER NOT NULL REFERENCES tasks (id),
    status   TEXT NOT NULL,
    robot    TEXT,
    detail   TEXT,
    at       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS stock_moves (
    id       INTEGER PRIMARY KEY,
    item_id  TEXT NOT NULL REFERENCES items (item_id),
    delta    INTEGER NOT NULL,
    reason   TEXT NOT NULL,
    task_id  INTEGER REFERENCES tasks (id),
    note     TEXT,
    at       TEXT NOT NULL
);
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def db_path() -> Path:
    return Path(os.getenv("CHAINLY_DB_PATH") or DEFAULT_DB)


def connect(path: Path | None = None) -> sqlite3.Connection:
    target = Path(path) if path else db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    if conn.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 0:
        _seed_items(conn)
    conn.commit()


def _seed_items(conn: sqlite3.Connection) -> None:
    with SEED_INVENTORY.open(newline="", encoding="utf-8") as f:
        rows = [
            (r["item_id"], r["item_name"], r["category"], r["unit"],
             int(r["current_stock"]), int(r["reorder_point"]), int(r["max_stock"]))
            for r in csv.DictReader(f)
        ]
    conn.executemany(
        "INSERT INTO items (item_id, item_name, category, unit, current_stock, reorder_point, max_stock)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        rows,
    )


@contextmanager
def write_txn(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """
    A transaction that takes SQLite's write lock *before* the first read.

    Check-then-write code (is this transition legal? is there enough stock?) must
    run inside one: with Python's default deferred BEGIN, two requests can both pass
    the check and then both write. BEGIN IMMEDIATE makes the second one wait (up to
    the connection timeout) and then read the first one's result.
    """
    if conn.in_transaction:
        conn.commit()
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.rollback()
        raise
    conn.commit()


def get_conn() -> Iterator[sqlite3.Connection]:
    """FastAPI dependency: one connection per request."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()
