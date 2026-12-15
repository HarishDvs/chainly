"""
The arithmetic behind the agent pages. The LLM agents get the same inputs; these numbers are what a
person would check by hand (stock vs reorder point, days of cover, sales trend, supplier options),
so the pages can show them instantly and without a Groq key.
"""
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "sample"


def load_sales_history() -> dict:
    path = DATA_DIR / "sales_history.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def load_suppliers() -> list:
    path = DATA_DIR / "suppliers.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def _avg(values: list) -> float:
    return round(sum(values) / len(values), 2) if values else 0


def sales_stats(history: list) -> dict:
    """Averages over the last 90 days, and last 30 days vs the 30 before them."""
    h = history[-90:]
    last, prev = h[-30:], h[-60:-30]
    trend = None
    if len(h) >= 60 and _avg(prev):
        trend = round((_avg(last) - _avg(prev)) / _avg(prev) * 100, 1)
    return {
        "avg_90": round(_avg(h), 1) if h else 0,
        "last_30_avg": round(_avg(last), 1) if last else 0,
        "prev_30_avg": round(_avg(prev), 1) if prev else 0,
        "trend_pct": trend,
        "min": min(h) if h else 0,
        "max": max(h) if h else 0,
    }


def item_insights(items: list[dict], sales_history: dict, threshold: int) -> list[dict]:
    """One row per item: the same rule Agent 1's prompt states (below reorder point OR under threshold %)."""
    rows = []
    for item in items:
        history = sales_history.get(item["item_id"], [])
        avg_daily = round(_avg(history[-90:]), 1) if history else 0
        stock, reorder, max_stock = item["current_stock"], item["reorder_point"], item["max_stock"]
        stock_pct = round(stock / max_stock * 100, 1) if max_stock else 0.0
        below_reorder = stock < reorder
        below_threshold = stock_pct < threshold
        reasons = []
        if below_reorder:
            reasons.append(f"{stock} < reorder point {reorder}")
        if below_threshold:
            reasons.append(f"{stock_pct}% < {threshold}% of max")
        rows.append({
            **item,
            "stock_pct": stock_pct,
            "avg_daily": avg_daily,
            "days_of_cover": round(stock / avg_daily, 1) if avg_daily else None,
            "below_reorder": below_reorder,
            "below_threshold": below_threshold,
            "flagged": below_reorder or below_threshold,
            "reasons": reasons,
            "sales": sales_stats(history),
        })
    return rows


def suppliers_by_item(suppliers: list[dict]) -> dict[str, list[dict]]:
    """For each item, the suppliers that stock it, cheapest first."""
    out: dict[str, list[dict]] = {}
    for s in suppliers:
        for item_id, offer in s.get("catalog", {}).items():
            out.setdefault(item_id, []).append({
                "supplier_id": s["supplier_id"], "name": s["name"],
                "lead_time_days": s["lead_time_days"], "reliability_score": s["reliability_score"],
                "unit_price": offer["unit_price"], "min_order": offer["min_order"],
            })
    for offers in out.values():
        offers.sort(key=lambda o: o["unit_price"])
    return dict(sorted(out.items()))
