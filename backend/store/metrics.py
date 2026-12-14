"""
Fleet KPIs computed from chainly's own task_events (no ROS): throughput, task time,
utilization per robot, and recovery after a requeue (robot DOWN -> task reassigned -> completed).

Timestamps are when chainly *recorded* each event (the bridge polls/flushes every ~2 s),
so each number carries up to a couple of seconds of bridge latency.

CLI: python -m backend.store.metrics <db_path> [title]   -> Markdown on stdout
"""
import math
import sqlite3
import sys
from datetime import datetime

TERMINAL = ("completed", "failed", "cancelled")
ENDS_ASSIGNMENT = ("requeued",) + TERMINAL


def _t(at: str) -> float:
    return datetime.fromisoformat(at).timestamp()


def load_events(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT task_id, status, robot, at FROM task_events ORDER BY id").fetchall()
    return [{"task_id": r[0], "status": r[1], "robot": r[2], "at": r[3]} for r in rows]


def p95(values: list[float]) -> float:
    """Nearest-rank 95th percentile."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


def _by_task(events: list[dict]) -> dict[int, list[tuple[float, dict]]]:
    out: dict[int, list[tuple[float, dict]]] = {}
    for e in events:
        out.setdefault(e["task_id"], []).append((_t(e["at"]), e))
    return out


def _walk_task(evs, busy: dict[str, float], recoveries: list[dict], task_id: int) -> None:
    """Accumulate busy time per robot and requeue recoveries for one task's events."""
    holder, since = None, 0.0
    requeue, requeued_at = None, 0.0          # the open recovery, if the task was requeued
    for t, e in evs:
        st = e["status"]
        if st == "assigned":
            holder, since = e["robot"], t
            if requeue is not None and requeue["to_robot"] is None:
                requeue["to_robot"], requeue["reassign_s"] = e["robot"], round(t - requeued_at, 1)
        elif st in ENDS_ASSIGNMENT and holder is not None:
            busy[holder] = busy.get(holder, 0.0) + (t - since)
            if st == "requeued":
                requeue, requeued_at = {"task_id": task_id, "from_robot": holder, "to_robot": None,
                                        "reassign_s": None, "complete_s": None}, t
                recoveries.append(requeue)
            elif st == "completed" and requeue is not None:
                requeue["complete_s"] = round(t - requeued_at, 1)
            holder = None


def compute(events: list[dict]) -> dict:
    tasks = _by_task(events)
    starts = [t for evs in tasks.values() for t, e in evs if e["status"] == "queued"]
    ends = [t for evs in tasks.values() for t, e in evs if e["status"] != "pending"]   # last event of any kind
    counts = {s: sum(1 for evs in tasks.values() if evs[-1][1]["status"] == s) for s in TERMINAL}
    window = (max(ends) - min(starts)) if starts and ends else 0.0

    durations, busy, recoveries = [], {}, []
    for task_id, evs in tasks.items():
        queued = next((t for t, e in evs if e["status"] == "queued"), None)
        if evs[-1][1]["status"] == "completed" and queued is not None:
            durations.append(evs[-1][0] - queued)
        _walk_task(evs, busy, recoveries, task_id)

    return {
        "completed": counts["completed"], "failed": counts["failed"], "cancelled": counts["cancelled"],
        "window_s": round(window, 1),
        "tasks_per_hour": round(counts["completed"] / (window / 3600), 1) if window else 0.0,
        "task_time_s": {"mean": round(sum(durations) / len(durations), 1), "p95": round(p95(durations), 1),
                        "max": round(max(durations), 1)} if durations else None,
        "utilization": {r: round(b / window, 3) for r, b in sorted(busy.items())} if window else {},
        "recoveries": recoveries,
    }


def to_markdown(m: dict, title: str) -> str:
    tt = m["task_time_s"] or {"mean": "-", "p95": "-", "max": "-"}
    lines = [
        f"# {title}", "",
        "Computed by `backend/store/metrics.py` from chainly's `task_events` "
        "(times are when chainly recorded each event; up to ~2 s bridge latency).", "",
        "| Metric | Value |", "|---|---|",
        f"| Completed / failed / cancelled | {m['completed']} / {m['failed']} / {m['cancelled']} |",
        f"| Window (first queued -> last event) | {m['window_s']} s |",
        f"| Tasks/hour | {m['tasks_per_hour']} |",
        f"| Task time mean / p95 / max (queued -> completed) | {tt['mean']} / {tt['p95']} / {tt['max']} s |",
        "", "| Robot | Utilization (assigned time / window) |", "|---|---|",
    ]
    lines += [f"| {r} | {u:.0%} |" for r, u in m["utilization"].items()]
    if m["recoveries"]:
        lines += ["", "| Requeued task | From | To | Reassigned after | Completed after |", "|---|---|---|---|---|"]
        lines += [f"| {r['task_id']} | {r['from_robot']} | {r['to_robot'] or '-'} | {r['reassign_s']} s | "
                  f"{r['complete_s'] if r['complete_s'] is not None else '-'} s |" for r in m["recoveries"]]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    from .db import connect

    c = connect(sys.argv[1])
    print(to_markdown(compute(load_events(c)), sys.argv[2] if len(sys.argv) > 2 else "Fleet run metrics"))
    c.close()
