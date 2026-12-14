"""Shared pytest fixtures: every test gets its own throwaway SQLite file."""
import pytest
from fastapi.testclient import TestClient

BRIDGE_TOKEN = "test-token"


@pytest.fixture
def db_file(tmp_path, monkeypatch):
    path = tmp_path / "chainly-test.db"
    monkeypatch.setenv("CHAINLY_DB_PATH", str(path))
    monkeypatch.setenv("WAREHOUSE_MODE", "local")
    monkeypatch.setenv("WAREHOUSE_BRIDGE_TOKEN", BRIDGE_TOKEN)
    return path


@pytest.fixture
def client(db_file):
    from backend.main import app

    with TestClient(app) as c:  # context manager runs the lifespan (DB init)
        yield c


@pytest.fixture
def conn(db_file):
    from backend.store.db import connect, init_db

    c = connect(db_file)
    init_db(c)
    yield c
    c.close()
