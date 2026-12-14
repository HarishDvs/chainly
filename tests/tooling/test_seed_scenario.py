"""scripts/seed_scenario.py: which dispatch orders a scenario creates."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "seed_scenario", Path(__file__).resolve().parents[2] / "scripts" / "seed_scenario.py")
seed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seed)

STOCK = [{"item_id": "ITM001", "available": 10}, {"item_id": "ITM002", "available": 0},
         {"item_id": "ITM003", "available": 1}, {"item_id": "ITM004", "available": 50}]


def test_picks_round_robin_over_items_with_stock():
    picks = seed.plan_picks(STOCK, 4)
    assert picks == [("ITM001", 1), ("ITM003", 1), ("ITM004", 1), ("ITM001", 1)]


def test_never_picks_more_than_available():
    picks = seed.plan_picks(STOCK, 30)
    for item in ("ITM001", "ITM003", "ITM004"):
        avail = next(s["available"] for s in STOCK if s["item_id"] == item)
        assert sum(q for i, q in picks if i == item) <= avail
    assert ("ITM002", 1) not in picks


def test_stops_when_stock_runs_out():
    assert len(seed.plan_picks([{"item_id": "ITM001", "available": 2}], 5)) == 2
