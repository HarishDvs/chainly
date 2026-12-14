"""
Seed a fleet scenario through chainly's own API (what a user would click on /fleet and agent3):
load the demo POs, approve them (-> putaway tasks), then create pick (dispatch) orders.

    python scripts/seed_scenario.py --url http://127.0.0.1:8000 --picks 17

Needs a chainly server with WAREHOUSE_MODE=local. Use a scratch CHAINLY_DB_PATH: this
creates real tasks. Standard library only, so it also runs inside WSL.
"""
import argparse
import json
import urllib.request


def plan_picks(stock: list[dict], n: int) -> list[tuple[str, int]]:
    """n single-unit picks, round-robin over items with stock, never beyond what's available."""
    left = {s["item_id"]: s["available"] for s in stock if s["available"] > 0}
    picks: list[tuple[str, int]] = []
    while len(picks) < n and left:
        for item in list(left):
            if len(picks) == n:
                break
            picks.append((item, 1))
            left[item] -= 1
            if left[item] == 0:
                del left[item]
    return picks


def _call(url: str, method: str = "GET", body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--picks", type=int, default=17)
    ap.add_argument("--no-pos", action="store_true", help="skip the demo-PO putaways")
    args = ap.parse_args()
    base = args.url.rstrip("/")
    created = []
    if not args.no_pos:
        for po in _call(f"{base}/api/warehouse/demo-pos", "POST")["purchase_orders"]:
            r = _call(f"{base}/api/agent3/decisions", "POST", {"po_number": po["po_number"], "status": "approved"})
            created += r.get("task_ids", [])
    stock = _call(f"{base}/api/warehouse/stock")["items"]
    for item, qty in plan_picks(stock, args.picks):
        created.append(_call(f"{base}/api/warehouse/tasks", "POST", {"item_id": item, "qty": qty})["id"])
    print(f"created {len(created)} tasks: {created}")


if __name__ == "__main__":
    main()
