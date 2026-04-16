"""
Agent 1 — Inventory + Alert Agent
Reads inventory CSV, identifies at-risk items via Gemini, returns structured assessment.
"""
import json
import io
import pandas as pd
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage
from ..state import AgentState


def inventory_agent(state: AgentState) -> AgentState:
    """
    Reads inventory data from state, calls Gemini to assess risk,
    returns updated state with alerts list and at-risk items.
    """
    llm = ChatGoogleGenerativeAI(
        model="gemini-1.5-flash",
        google_api_key=state["gemini_api_key"],
        temperature=0.1,
    )

    threshold = state.get("threshold", 20)
    inventory_csv = state.get("inventory_csv", "")

    if not inventory_csv:
        return {**state, "agent1_error": "No inventory data provided."}

    # Parse CSV
    try:
        df = pd.read_csv(io.StringIO(inventory_csv))
        required = {"item_id", "item_name", "current_stock", "reorder_point", "max_stock"}
        missing = required - set(df.columns)
        if missing:
            return {**state, "agent1_error": f"CSV missing columns: {missing}"}
    except Exception as e:
        return {**state, "agent1_error": f"CSV parse error: {e}"}

    # Calculate stock % for each item
    df["stock_pct"] = (df["current_stock"] / df["max_stock"] * 100).round(1)
    inventory_json = df.to_dict(orient="records")

    prompt = f"""You are a logistics AI assistant analyzing warehouse inventory.
Threshold for alert: {threshold}% of max stock.

Inventory data:
{json.dumps(inventory_json, indent=2)}

Identify ALL items where current_stock is below the reorder_point OR stock_pct is below {threshold}%.

Return ONLY valid JSON, no markdown, no explanation:
{{
  "at_risk": [
    {{
      "item_id": "...",
      "item_name": "...",
      "current_stock": 0,
      "max_stock": 0,
      "stock_pct": 0.0,
      "reorder_point": 0,
      "urgency": "critical|high|medium",
      "recommended_order_qty": 0,
      "reason": "one sentence explanation"
    }}
  ],
  "summary": "one sentence overall status",
  "total_items_checked": 0,
  "items_at_risk": 0
}}"""

    try:
        response = llm.invoke([HumanMessage(content=prompt)])
        raw = response.content.strip()
        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        result = json.loads(raw.strip())
    except json.JSONDecodeError as e:
        return {**state, "agent1_error": f"Gemini returned invalid JSON: {e}", "agent1_raw": raw}
    except Exception as e:
        return {**state, "agent1_error": f"Gemini call failed: {e}"}

    # Determine if Agent 3 should be triggered (any critical items)
    critical_items = [i for i in result.get("at_risk", []) if i.get("urgency") == "critical"]
    trigger_supplier = len(critical_items) > 0

    return {
        **state,
        "agent1_result": result,
        "at_risk_items": result.get("at_risk", []),
        "critical_items": critical_items,
        "trigger_supplier_agent": trigger_supplier,
        "inventory_df": inventory_json,
        "agent1_error": None,
    }
