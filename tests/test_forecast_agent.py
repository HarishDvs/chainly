"""Agent 2 forecasts one item per LLM call: a single call for 9+ items got cut off mid-JSON."""
import json

from backend.agents import forecast


def _state(ids):
    return {"groq_api_key": "k", "sales_history": {i: [5] * 90 for i in ids},
            "at_risk_items": [], "inventory_df": [{"item_id": i, "item_name": f"name {i}"} for i in ids]}


def _answer(item_id, trend="stable"):
    return json.dumps({"forecasts": [{"item_id": item_id, "item_name": "x", "trend": trend,
                                      "daily_forecast": [{"day": d, "predicted_units": 5} for d in range(1, 31)],
                                      "total_predicted_30d": 150, "avg_daily_forecast": 5.0}]})


def test_one_call_per_item_merged_in_order(monkeypatch):
    prompts = []

    def fake(api_key, prompt):
        prompts.append(prompt)
        item = next(i for i in ("ITM001", "ITM002", "ITM003") if f'"item_id":"{i}"' in prompt)
        return _answer(item, "increasing" if item == "ITM002" else "stable")

    monkeypatch.setattr(forecast, "_call_groq", fake)
    out = forecast.forecast_agent(_state(["ITM001", "ITM002", "ITM003"]))
    assert len(prompts) == 3
    assert [f["item_id"] for f in out["forecasts"]] == ["ITM001", "ITM002", "ITM003"]
    assert out["agent2_error"] is None
    assert "3 items" in out["agent2_result"]["overall_summary"]


def test_one_bad_answer_does_not_sink_the_rest(monkeypatch):
    def fake(api_key, prompt):
        return "not json" if '"item_id":"ITM002"' in prompt else _answer(
            "ITM001" if '"item_id":"ITM001"' in prompt else "ITM003")

    monkeypatch.setattr(forecast, "_call_groq", fake)
    out = forecast.forecast_agent(_state(["ITM001", "ITM002", "ITM003"]))
    assert [f["item_id"] for f in out["forecasts"]] == ["ITM001", "ITM003"]
    assert out["agent2_error"] is None
    assert "ITM002" in out["agent2_result"]["overall_summary"]


def test_all_failing_reports_an_error(monkeypatch):
    monkeypatch.setattr(forecast, "_call_groq", lambda k, p: "nope")
    out = forecast.forecast_agent(_state(["ITM001"]))
    assert out["forecasts"] == [] or "forecasts" not in out
    assert "ITM001" in out["agent2_error"]
