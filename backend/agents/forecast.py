"""
Agent 2 — Forecast Agent
Reads 90-day sales history, calls Groq for 30-day demand forecast.
"""
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from .llm import call_groq
from ..state import AgentState


def _call_groq(api_key: str, prompt: str) -> str:
    return call_groq(api_key, prompt, temperature=0.2)


def forecast_agent(state: AgentState) -> AgentState:
    """
    Uses sales history from state to generate a 30-day demand forecast via Groq.
    """
    sales_history = state.get("sales_history", {})
    if not sales_history:
        return {**state, "agent2_error": "No sales history provided."}

    # Focus on items that are at-risk (if agent1 ran) or all items
    at_risk_ids = {i["item_id"] for i in state.get("at_risk_items", [])}
    inventory_df = state.get("inventory_df", [])

    # Build item name lookup
    name_lookup = {row["item_id"]: row["item_name"] for row in inventory_df} if inventory_df else {}

    # Use at-risk items if available, else forecast all items in sales history
    items_to_forecast = (
        {k: v for k, v in sales_history.items() if k in at_risk_ids}
        if at_risk_ids
        else sales_history
    )

    if not items_to_forecast:
        items_to_forecast = sales_history

    # Trim to last 90 days
    trimmed = {k: v[-90:] for k, v in items_to_forecast.items()}

    # Enrich with names
    enriched = []
    for item_id, history in trimmed.items():
        enriched.append({
            "item_id": item_id,
            "item_name": name_lookup.get(item_id, item_id),
            "daily_sales_last_90_days": history,
            "avg_daily": round(sum(history) / len(history), 2) if history else 0,
        })

    # One LLM call per item, a few in parallel: a single call for 9+ items (30 daily values each) was
    # cut off mid-JSON. One bad answer only loses that item.
    with ThreadPoolExecutor(max_workers=2) as pool:
        answers = list(pool.map(lambda item: _forecast_one(state["groq_api_key"], item), enriched))

    forecasts = [f for f, _ in answers if f]
    failed = [(item["item_id"], err) for item, (f, err) in zip(enriched, answers) if not f]
    if not forecasts:
        return {**state, "forecasts": [], "agent2_error":
                "; ".join(f"{item_id}: {err}" for item_id, err in failed) or "No forecasts returned."}

    trends = Counter(f.get("trend", "unknown") for f in forecasts)
    summary = f"Forecast {len(forecasts)} items: " + ", ".join(f"{n} {t}" for t, n in trends.most_common()) + "."
    if failed:
        summary += " No forecast for " + ", ".join(item_id for item_id, _ in failed) + "."
    return {
        **state,
        "agent2_result": {"forecasts": forecasts, "overall_summary": summary},
        "forecasts": forecasts,
        "agent2_error": None,
    }


def _forecast_one(api_key: str, item: dict) -> tuple[dict | None, str | None]:
    """Ask for one item's 30-day forecast. Returns (forecast, None) or (None, error)."""
    prompt = f"""You are a demand forecasting expert for a warehouse/logistics operation.

Sales data (last 90 days for one item):
{json.dumps([item], separators=(",", ":"))}

Generate a 30-day demand forecast for this item. Identify trends, seasonality, and anomalies.

Return ONLY valid JSON, no markdown, no explanation:
{{
  "forecasts": [
    {{
      "item_id": "...",
      "item_name": "...",
      "daily_forecast": [
        {{"day": 1, "predicted_units": 0}},
        {{"day": 2, "predicted_units": 0}}
      ],
      "total_predicted_30d": 0,
      "avg_daily_forecast": 0.0,
      "trend": "increasing|stable|decreasing",
      "confidence": "high|medium|low",
      "key_factors": ["..."],
      "restock_recommendation": "..."
    }}
  ],
  "overall_summary": "..."
}}

Include all 30 days in daily_forecast."""

    try:
        raw = _call_groq(api_key, prompt).strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        result = json.loads(raw.strip())
        found = [f for f in result.get("forecasts", []) if f.get("item_id") == item["item_id"]]
        if not found:
            return None, "no forecast for this item in the answer"
        return found[0], None
    except json.JSONDecodeError as e:
        return None, f"LLM returned invalid JSON: {e}"
    except Exception as e:
        return None, f"LLM call failed: {e}"
