"""
Agent 2 — Forecast Agent
Reads 90-day sales history, calls Groq for 30-day demand forecast.
"""
import json
from groq import Groq
from ..state import AgentState


def _call_groq(api_key: str, prompt: str) -> str:
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
    )
    return response.choices[0].message.content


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

    prompt = f"""You are a demand forecasting expert for a warehouse/logistics operation.

Sales data (last 90 days per item):
{json.dumps(enriched, indent=2)}

Generate a 30-day demand forecast for each item. Identify trends, seasonality, and anomalies.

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

Include all 30 days in daily_forecast for each item."""

    try:
        raw = _call_groq(state["groq_api_key"], prompt).strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        result = json.loads(raw.strip())
    except json.JSONDecodeError as e:
        return {**state, "agent2_error": f"LLM returned invalid JSON: {e}", "agent2_raw": raw}
    except Exception as e:
        return {**state, "agent2_error": f"LLM call failed: {e}"}

    return {
        **state,
        "agent2_result": result,
        "forecasts": result.get("forecasts", []),
        "agent2_error": None,
    }
