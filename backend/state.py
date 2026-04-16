"""
Shared LangGraph state — passed between all three agents.
"""
from typing import Any, Optional
from typing_extensions import TypedDict


class AgentState(TypedDict, total=False):
    # Config
    gemini_api_key: str
    threshold: int                  # low-stock threshold %

    # Agent 1 inputs / outputs
    inventory_csv: str              # raw CSV string uploaded by user
    inventory_df: list[dict]        # parsed rows
    at_risk_items: list[dict]
    critical_items: list[dict]
    trigger_supplier_agent: bool
    agent1_result: dict
    agent1_error: Optional[str]
    agent1_raw: Optional[str]

    # Agent 2 inputs / outputs
    sales_history: dict[str, list]  # {item_id: [day1, day2, ...]}
    forecasts: list[dict]
    agent2_result: dict
    agent2_error: Optional[str]
    agent2_raw: Optional[str]

    # Agent 3 inputs / outputs
    suppliers: list[dict]           # supplier catalog
    purchase_orders: list[dict]
    agent3_result: dict
    agent3_error: Optional[str]
    agent3_raw: Optional[str]
