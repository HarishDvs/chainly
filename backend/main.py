"""
FastAPI server — exposes REST endpoints that the frontend HTML pages call.
Serves static HTML files so everything runs from a single EB deployment.
"""
import csv as csv_module
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Load .env for local dev; on EB env vars are set via console
load_dotenv(Path(__file__).parent.parent / ".env")

from .graph import logistics_graph
from .routes.warehouse import router as warehouse_router
from .store.db import connect, init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    conn = connect()
    try:
        init_db(conn)   # creates the SQLite schema and seeds items on first run
    finally:
        conn.close()
    yield


# ── App setup ──────────────────────────────────────────────────────────────
app = FastAPI(title="Logistics Intelligence Platform API", version="1.0.0", lifespan=lifespan)

# Serve the HTML pages as static files
ROOT = Path(__file__).parent.parent
app.mount("/static", StaticFiles(directory=str(ROOT / "frontend")), name="static")

# Page routes — so / loads index.html, /agent1 loads agent1.html etc.
@app.get("/")
def serve_index(): return FileResponse(str(ROOT / "frontend" / "index.html"))

@app.get("/agent1")
def serve_agent1(): return FileResponse(str(ROOT / "frontend" / "agent1.html"))

@app.get("/agent2")
def serve_agent2(): return FileResponse(str(ROOT / "frontend" / "agent2.html"))

@app.get("/agent3")
def serve_agent3(): return FileResponse(str(ROOT / "frontend" / "agent3.html"))

@app.get("/fleet")
def serve_fleet():
    page = ROOT / "frontend" / "fleet.html"
    if not page.exists():
        raise HTTPException(status_code=404, detail="Fleet page not built yet")
    return FileResponse(str(page))

app.include_router(warehouse_router)

_origins = os.getenv("ALLOWED_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_DIR = Path(__file__).parent / "data" / "sample"
GROQ_KEY = os.getenv("GROQ_API_KEY", "")
THRESHOLD = int(os.getenv("LOW_STOCK_THRESHOLD", "20"))


def _load_suppliers() -> list:
    path = DATA_DIR / "suppliers.json"
    if path.exists():
        return json.loads(path.read_text())
    return []


def _load_sales_history() -> dict:
    path = DATA_DIR / "sales_history.json"
    if path.exists():
        return json.loads(path.read_text())
    return {}


# ── Models ─────────────────────────────────────────────────────────────────
class ForecastRequest(BaseModel):
    item_ids: list[str] = []   # empty = all items


class PODecision(BaseModel):
    po_number: str
    status: str   # "approved" or "rejected"


_po_decisions: dict[str, str] = {}  # po_number → status, session-scoped


# ── Health ─────────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    return {
        "status": "ok",
        "groq_configured": bool(GROQ_KEY),
    }


# ── Agent 1: Inventory + Alert ──────────────────────────────────────────────
@app.post("/api/agent1/analyze")
async def agent1_analyze(file: UploadFile = File(...)):
    """
    Upload an inventory CSV. Runs Agent 1 (+ Agent 2 + Agent 3 if critical items).
    Returns full pipeline result.
    """
    if not GROQ_KEY:
        raise HTTPException(status_code=500, detail="GROQ_API_KEY not configured in .env")

    content = await file.read()
    try:
        csv_text = content.decode("utf-8")
    except Exception:
        raise HTTPException(status_code=400, detail="File must be UTF-8 encoded CSV")

    initial_state = {
        "groq_api_key": GROQ_KEY,
        "threshold": THRESHOLD,
        "inventory_csv": csv_text,
        "sales_history": _load_sales_history(),
        "suppliers": _load_suppliers(),
    }

    result = logistics_graph.invoke(initial_state)

    return JSONResponse({
        "agent1": {
            "result": result.get("agent1_result"),
            "at_risk": result.get("at_risk_items", []),
            "critical": result.get("critical_items", []),
            "error": result.get("agent1_error"),
        },
        "agent2": {
            "result": result.get("agent2_result"),
            "forecasts": result.get("forecasts", []),
            "error": result.get("agent2_error"),
        },
        "agent3": {
            "triggered": result.get("trigger_supplier_agent", False),
            "purchase_orders": result.get("purchase_orders", []),
            "result": result.get("agent3_result"),
            "error": result.get("agent3_error"),
        },
    })


# ── Agent 2: Forecast only ──────────────────────────────────────────────────
@app.post("/api/agent2/forecast")
async def agent2_forecast(body: ForecastRequest):
    """
    Run just the forecast agent against stored sales history.
    """
    if not GROQ_KEY:
        raise HTTPException(status_code=500, detail="GROQ_API_KEY not configured in .env")

    history = _load_sales_history()
    if body.item_ids:
        history = {k: v for k, v in history.items() if k in body.item_ids}

    from .agents.forecast import forecast_agent
    state = {
        "groq_api_key": GROQ_KEY,
        "sales_history": history,
        "at_risk_items": [],
        "inventory_df": [],
    }
    result = forecast_agent(state)

    return JSONResponse({
        "forecasts": result.get("forecasts", []),
        "result": result.get("agent2_result"),
        "error": result.get("agent2_error"),
    })


# ── Agent 2: Available items ────────────────────────────────────────────────
@app.get("/api/agent2/items")
def get_forecast_items():
    """Items that have sales history, enriched with names from inventory CSV."""
    history = _load_sales_history()
    name_lookup: dict[str, str] = {}
    inv_path = DATA_DIR / "inventory.csv"
    if inv_path.exists():
        reader = csv_module.DictReader(inv_path.read_text().splitlines())
        for row in reader:
            name_lookup[row["item_id"]] = row["item_name"]
    items = [
        {"id": item_id, "name": name_lookup.get(item_id, item_id)}
        for item_id in sorted(history.keys())
    ]
    return JSONResponse({"items": items})


# ── Agent 3: Supplier / PO only ─────────────────────────────────────────────
@app.post("/api/agent3/purchase-orders")
async def agent3_po(file: UploadFile = File(...)):
    """
    Upload inventory CSV — runs full pipeline and returns purchase orders.
    """
    return await agent1_analyze(file)   # full pipeline always generates POs if critical


# ── Agent 3: PO approval decisions ─────────────────────────────────────────
@app.post("/api/agent3/decisions")
def record_po_decision(body: PODecision):
    if body.status not in ("approved", "rejected"):
        raise HTTPException(status_code=400, detail="status must be 'approved' or 'rejected'")
    _po_decisions[body.po_number] = body.status
    return {"ok": True, "po_number": body.po_number, "status": body.status}


@app.get("/api/agent3/decisions")
def get_po_decisions():
    return JSONResponse({"decisions": _po_decisions})


# ── Data: sample inventory CSV download ─────────────────────────────────────
@app.get("/api/sample-inventory")
def get_sample_inventory():
    path = DATA_DIR / "inventory.csv"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Sample file not found")
    return JSONResponse({"csv": path.read_text()})

@app.get("/download/sample-inventory.csv")
def download_sample_csv():
    path = DATA_DIR / "inventory.csv"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Sample file not found")
    return FileResponse(str(path), media_type="text/csv", filename="sample_inventory.csv")


# ── Run directly ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host=os.getenv("APP_HOST", "127.0.0.1"),
        port=int(os.getenv("APP_PORT", 8000)),
        reload=True,
    )
