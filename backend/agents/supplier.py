"""
Agent 3 — Supplier Agent
Triggered by Agent 1 critical alerts. Scores suppliers, generates Purchase Orders via Groq.
"""
import json
import secrets
from datetime import datetime
from groq import Groq
from ..state import AgentState

PO_TIMESTAMP_FORMAT = "%Y%m%d%H%M%S"


def stamp_po_numbers(pos: list[dict], now: datetime) -> list[dict]:
    """PO-<timestamp>-<run id>-<n>. The random run id keeps two runs in the same second apart."""
    run_id = secrets.token_hex(2).upper()
    for i, po in enumerate(pos, 1):
        po["po_number"] = f"PO-{now.strftime(PO_TIMESTAMP_FORMAT)}-{run_id}-{i:03d}"
        po["created_at"] = now.isoformat()
    return pos


def _call_groq(api_key: str, prompt: str) -> str:
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
    )
    return response.choices[0].message.content


def supplier_agent(state: AgentState) -> AgentState:
    """
    For each critical item, selects the best supplier and generates a Purchase Order.
    """
    critical_items = state.get("critical_items", [])
    at_risk_items = state.get("at_risk_items", [])
    suppliers = state.get("suppliers", [])
    forecasts = state.get("forecasts", [])

    # Use critical items if available, otherwise all at-risk
    items_to_order = critical_items if critical_items else at_risk_items
    if not items_to_order:
        return {**state, "agent3_error": "No items to order.", "purchase_orders": []}
    if not suppliers:
        return {**state, "agent3_error": "No supplier data provided.", "purchase_orders": []}

    # Build forecast lookup
    forecast_lookup = {f["item_id"]: f for f in forecasts} if forecasts else {}

    prompt = f"""You are a procurement AI assistant for a warehouse operation.

Items requiring immediate reorder:
{json.dumps(items_to_order, indent=2)}

Available suppliers:
{json.dumps(suppliers, indent=2)}

30-day demand forecasts (use to size order quantity):
{json.dumps(list(forecast_lookup.values()), indent=2) if forecast_lookup else "Not available — use recommended_order_qty from item data."}

For each item:
1. Select the best supplier from those who stock it (consider: price, reliability_score, lead_time_days)
2. Calculate order quantity = max(recommended_order_qty, total_predicted_30d if available)
3. Generate a purchase order

Return ONLY valid JSON, no markdown, no explanation:
{{
  "purchase_orders": [
    {{
      "po_number": "PO-2025-001",
      "item_id": "...",
      "item_name": "...",
      "selected_supplier_id": "...",
      "selected_supplier_name": "...",
      "selection_reason": "...",
      "order_qty": 0,
      "unit_price": 0.0,
      "total_cost": 0.0,
      "estimated_delivery_days": 0,
      "urgency": "critical|high|medium",
      "status": "PENDING"
    }}
  ],
  "total_order_value": 0.0,
  "summary": "..."
}}"""

    try:
        raw = _call_groq(state["groq_api_key"], prompt).strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        result = json.loads(raw.strip())
    except json.JSONDecodeError as e:
        return {**state, "agent3_error": f"LLM returned invalid JSON: {e}", "agent3_raw": raw}
    except Exception as e:
        return {**state, "agent3_error": f"LLM call failed: {e}"}

    # Stamp with timestamp
    stamp_po_numbers(result.get("purchase_orders", []), datetime.now())

    return {
        **state,
        "agent3_result": result,
        "purchase_orders": result.get("purchase_orders", []),
        "agent3_error": None,
    }
