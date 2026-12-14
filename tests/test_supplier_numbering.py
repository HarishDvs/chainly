from datetime import datetime

from backend.agents.supplier import stamp_po_numbers


def test_po_numbers_unique_within_same_second():
    now = datetime(2026, 12, 14, 10, 0, 0)
    first = stamp_po_numbers([{}, {}], now)
    second = stamp_po_numbers([{}, {}], now)
    numbers = [p["po_number"] for p in first + second]
    assert len(set(numbers)) == 4
    assert all(n.startswith("PO-20261214100000-") for n in numbers)
    assert first[0]["created_at"] == now.isoformat()
