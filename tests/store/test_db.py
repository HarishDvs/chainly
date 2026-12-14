from backend.store.db import connect, init_db


def _count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]  # table name is a test constant


def test_init_creates_tables_and_seeds_12_items(tmp_path):
    conn = connect(tmp_path / "a.db")
    init_db(conn)
    assert _count(conn, "items") == 12
    row = conn.execute("SELECT current_stock FROM items WHERE item_id = ?", ("ITM002",)).fetchone()
    assert row["current_stock"] == 18
    for table in ("purchase_orders", "po_lines", "tasks", "task_events", "stock_moves"):
        assert _count(conn, table) == 0


def test_init_is_idempotent(tmp_path):
    conn = connect(tmp_path / "a.db")
    init_db(conn)
    conn.execute("UPDATE items SET current_stock = 999 WHERE item_id = ?", ("ITM001",))
    conn.commit()
    init_db(conn)
    assert _count(conn, "items") == 12
    row = conn.execute("SELECT current_stock FROM items WHERE item_id = ?", ("ITM001",)).fetchone()
    assert row["current_stock"] == 999


def test_first_request_on_missing_db_file(client, db_file):
    r = client.get("/health")
    assert r.status_code == 200
    assert db_file.exists()
