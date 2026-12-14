"""
/api/warehouse: stock, dispatch orders (pick tasks) and the ROS bridge's task events.
"""
import json
import sqlite3
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..store import stock, tasks
from ..store.db import get_conn
from .guards import require_bridge_token, require_local_mode

router = APIRouter(prefix="/api/warehouse", tags=["warehouse"])

# Generated from ros2_ws/src/warehouse_sim/config/layout.yaml (python3 -m warehouse_sim.generate)
LAYOUT_JSON = Path(__file__).resolve().parent.parent / "data" / "layout.json"

TaskStatus = Literal["pending", "queued", "assigned", "active", "requeued", "completed", "failed", "cancelled"]
EventStatus = Literal["queued", "assigned", "active", "requeued", "completed", "failed", "cancelled"]


class DispatchOrder(BaseModel):
    item_id: str = Field(pattern=r"^ITM\d{3}$")
    qty: int = Field(ge=1, le=10000)


class TaskEvent(BaseModel):
    status: EventStatus
    robot: str | None = Field(default=None, max_length=32, pattern=r"^robot\d+$")
    detail: str | None = Field(default=None, max_length=500)


@router.get("/stock")
def get_stock(conn: sqlite3.Connection = Depends(get_conn)):
    return {"items": stock.list_stock(conn)}


@router.get("/layout")
def get_layout():
    """Warehouse geometry and named locations (dock, packing, chargers, item slots)."""
    if not LAYOUT_JSON.exists():
        raise HTTPException(status_code=404, detail="Layout not generated")
    return json.loads(LAYOUT_JSON.read_text(encoding="utf-8"))


@router.get("/tasks")
def get_tasks(
    status: TaskStatus | None = Query(default=None),
    conn: sqlite3.Connection = Depends(get_conn),
):
    return {"tasks": tasks.list_tasks(conn, status)}


@router.post("/tasks", status_code=201, dependencies=[Depends(require_local_mode)])
def dispatch_order(body: DispatchOrder, conn: sqlite3.Connection = Depends(get_conn)):
    try:
        return tasks.create_pick(conn, body.item_id, body.qty, source_ref=None)
    except tasks.NotFound:
        raise HTTPException(status_code=404, detail=f"Unknown item {body.item_id}")
    except tasks.InsufficientStock as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/tasks/{task_id}/events", dependencies=[Depends(require_bridge_token)])
def task_event(task_id: int, body: TaskEvent, conn: sqlite3.Connection = Depends(get_conn)):
    try:
        return tasks.apply_event(conn, task_id, body.status, body.robot, body.detail)
    except tasks.NotFound:
        raise HTTPException(status_code=404, detail=f"Unknown task {task_id}")
    except tasks.InvalidTransition as e:
        raise HTTPException(status_code=409, detail=f"Invalid transition {e}")
