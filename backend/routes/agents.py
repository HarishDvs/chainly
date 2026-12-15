"""Read-only data for the agent pages: live stock with the agents' arithmetic, and stored POs."""
import os
import sqlite3

from fastapi import APIRouter, Depends

from ..store import insights
from ..store.db import get_conn
from ..store.purchase_orders import list_pos
from ..store.stock import list_stock

router = APIRouter(tags=["agents"])


@router.get("/api/agents/overview")
def overview(conn: sqlite3.Connection = Depends(get_conn)):
    threshold = int(os.getenv("LOW_STOCK_THRESHOLD", "20"))
    history = insights.load_sales_history()
    return {
        "threshold": threshold,
        "items": insights.item_insights(list_stock(conn), history, threshold),
        "sales_history": history,
        "suppliers_by_item": insights.suppliers_by_item(insights.load_suppliers()),
    }


@router.get("/api/warehouse/purchase-orders")
def purchase_orders(conn: sqlite3.Connection = Depends(get_conn)):
    return {"purchase_orders": list_pos(conn)}
