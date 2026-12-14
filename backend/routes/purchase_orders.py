"""
PO decisions (agent3 page) and the fixed demo POs.
Request/response shapes of /api/agent3/decisions are unchanged; task_ids is new.
"""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..store import purchase_orders as pos
from ..store import tasks
from ..store.db import get_conn
from .guards import is_local_mode, require_local_mode

router = APIRouter(tags=["purchase-orders"])


class PODecision(BaseModel):
    po_number: str = Field(min_length=1, max_length=64)
    status: str   # "approved" or "rejected" (checked below to keep the existing 400)


@router.post("/api/agent3/decisions")
def record_po_decision(body: PODecision, conn: sqlite3.Connection = Depends(get_conn)):
    if body.status not in ("approved", "rejected"):
        raise HTTPException(status_code=400, detail="status must be 'approved' or 'rejected'")
    try:
        result = pos.decide(conn, body.po_number, body.status, create_tasks=is_local_mode())
    except tasks.NotFound:
        raise HTTPException(status_code=404, detail=f"Unknown PO {body.po_number}")
    except tasks.InvalidTransition as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"ok": True, **result}


@router.get("/api/agent3/decisions")
def get_po_decisions(conn: sqlite3.Connection = Depends(get_conn)):
    return {"decisions": pos.list_decisions(conn)}


@router.post("/api/warehouse/demo-pos", dependencies=[Depends(require_local_mode)])
def load_demo_pos(conn: sqlite3.Connection = Depends(get_conn)):
    return {"purchase_orders": pos.load_demo_pos(conn)}
