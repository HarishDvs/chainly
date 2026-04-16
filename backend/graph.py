"""
LangGraph workflow — orchestrates the 3 logistics agents.

Flow:
  inventory_agent
      ├── (critical items found) → forecast_agent → supplier_agent → END
      └── (no critical items)    → forecast_agent → END
"""
from langgraph.graph import StateGraph, END
from .state import AgentState
from .agents.inventory import inventory_agent
from .agents.forecast import forecast_agent
from .agents.supplier import supplier_agent


def should_run_supplier(state: AgentState) -> str:
    """Route to supplier agent only if Agent 1 flagged critical items."""
    if state.get("trigger_supplier_agent") and not state.get("agent1_error"):
        return "supplier"
    return END


def build_graph() -> StateGraph:
    g = StateGraph(AgentState)

    g.add_node("inventory", inventory_agent)
    g.add_node("forecast", forecast_agent)
    g.add_node("supplier", supplier_agent)

    # Always start with inventory
    g.set_entry_point("inventory")

    # Inventory → Forecast (always, unless error)
    g.add_edge("inventory", "forecast")

    # Forecast → Supplier OR end (based on whether critical items exist)
    g.add_conditional_edges(
        "forecast",
        should_run_supplier,
        {"supplier": "supplier", END: END},
    )

    g.add_edge("supplier", END)

    return g.compile()


# Singleton compiled graph
logistics_graph = build_graph()
