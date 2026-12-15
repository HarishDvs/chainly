"""The numbers the agent pages show before (and alongside) the LLM: plain arithmetic, no Groq."""
from backend.store.insights import item_insights, sales_stats, suppliers_by_item


def _item(**kw):
    base = {"item_id": "ITM001", "item_name": "Box", "category": "packaging", "unit": "pcs",
            "current_stock": 50, "available": 50, "reorder_point": 100, "max_stock": 1000}
    return {**base, **kw}


def test_stock_pct_days_of_cover_and_flags():
    [row] = item_insights([_item()], {"ITM001": [10] * 90}, threshold=20)
    assert row["stock_pct"] == 5.0
    assert row["avg_daily"] == 10.0
    assert row["days_of_cover"] == 5.0
    assert row["below_reorder"] is True and row["below_threshold"] is True and row["flagged"] is True
    assert row["reasons"] == ["50 < reorder point 100", "5.0% < 20% of max"]


def test_healthy_item_not_flagged():
    [row] = item_insights([_item(current_stock=800)], {"ITM001": [10] * 90}, threshold=20)
    assert row["flagged"] is False and row["reasons"] == []
    assert row["days_of_cover"] == 80.0


def test_no_sales_history_gives_no_days_of_cover():
    [row] = item_insights([_item()], {}, threshold=20)
    assert row["avg_daily"] == 0 and row["days_of_cover"] is None


def test_zero_max_stock_does_not_divide_by_zero():
    [row] = item_insights([_item(max_stock=0)], {}, threshold=20)
    assert row["stock_pct"] == 0.0


def test_sales_stats_trend_compares_last_30_to_previous_30():
    history = [5] * 30 + [10] * 30 + [15] * 30
    s = sales_stats(history)
    assert s["avg_90"] == 10.0
    assert s["last_30_avg"] == 15.0 and s["prev_30_avg"] == 10.0
    assert s["trend_pct"] == 50.0
    assert s["min"] == 5 and s["max"] == 15


def test_sales_stats_empty_and_short_history():
    assert sales_stats([])["avg_90"] == 0 and sales_stats([])["trend_pct"] is None
    assert sales_stats([4, 6])["trend_pct"] is None


def test_suppliers_by_item_sorted_by_price():
    suppliers = [
        {"supplier_id": "S1", "name": "A", "lead_time_days": 3, "reliability_score": 90,
         "catalog": {"ITM001": {"unit_price": 2.0, "min_order": 10}}},
        {"supplier_id": "S2", "name": "B", "lead_time_days": 7, "reliability_score": 80,
         "catalog": {"ITM001": {"unit_price": 1.5, "min_order": 50}, "ITM002": {"unit_price": 9, "min_order": 1}}},
    ]
    by_item = suppliers_by_item(suppliers)
    assert [s["supplier_id"] for s in by_item["ITM001"]] == ["S2", "S1"]
    assert by_item["ITM001"][0] == {"supplier_id": "S2", "name": "B", "lead_time_days": 7,
                                    "reliability_score": 80, "unit_price": 1.5, "min_order": 50}
    assert list(by_item) == ["ITM001", "ITM002"]
