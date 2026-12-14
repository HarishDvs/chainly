"""Fleet KPIs computed from chainly's task_events (backend/store/metrics.py)."""
from backend.store import metrics


def ev(task_id, status, robot, at_s):
    """An event row as chainly stores it; at_s = seconds after 12:00:00 UTC."""
    m, s = divmod(at_s, 60)
    h, m = divmod(m, 60)
    return {"task_id": task_id, "status": status, "robot": robot,
            "at": f"2026-12-14T{12 + h:02d}:{m:02d}:{s:02d}+00:00"}


TWO_TASKS = [
    ev(1, "queued", None, 0), ev(1, "assigned", "robot1", 1), ev(1, "active", "robot1", 2),
    ev(1, "completed", "robot1", 101),
    ev(2, "queued", None, 0), ev(2, "assigned", "robot2", 1), ev(2, "active", "robot2", 2),
    ev(2, "completed", "robot2", 201),
]


def test_task_time_is_queued_to_completed():
    m = metrics.compute(TWO_TASKS)
    assert m["completed"] == 2
    assert m["task_time_s"] == {"mean": 151.0, "p95": 201.0, "max": 201.0}


def test_throughput_uses_first_queued_to_last_terminal_window():
    m = metrics.compute(TWO_TASKS)
    assert m["window_s"] == 201.0
    assert m["tasks_per_hour"] == round(2 / (201 / 3600), 1)


def test_utilization_is_assigned_time_over_window():
    m = metrics.compute(TWO_TASKS)
    assert m["utilization"] == {"robot1": round(100 / 201, 3), "robot2": round(200 / 201, 3)}


def test_requeue_recovery_measures_reassign_and_completion():
    events = [
        ev(1, "queued", None, 0), ev(1, "assigned", "robot1", 1), ev(1, "active", "robot1", 2),
        ev(1, "requeued", "robot1", 50), ev(1, "assigned", "robot2", 53),
        ev(1, "active", "robot2", 54), ev(1, "completed", "robot2", 150),
    ]
    m = metrics.compute(events)
    assert m["recoveries"] == [{"task_id": 1, "from_robot": "robot1", "to_robot": "robot2",
                                "reassign_s": 3.0, "complete_s": 100.0}]
    # robot1 was busy 1..50, robot2 53..150
    assert m["utilization"] == {"robot1": round(49 / 150, 3), "robot2": round(97 / 150, 3)}


def test_failed_and_cancelled_are_counted_not_timed():
    events = TWO_TASKS + [ev(3, "queued", None, 0), ev(3, "assigned", "robot3", 1),
                          ev(3, "failed", "robot3", 30), ev(4, "queued", None, 0),
                          ev(4, "cancelled", None, 5)]
    m = metrics.compute(events)
    assert (m["completed"], m["failed"], m["cancelled"]) == (2, 1, 1)
    assert m["task_time_s"]["mean"] == 151.0
    assert m["utilization"]["robot3"] == round(29 / 201, 3)


def test_no_events_gives_empty_metrics():
    m = metrics.compute([])
    assert m["completed"] == 0 and m["tasks_per_hour"] == 0.0 and m["task_time_s"] is None


def test_p95_is_nearest_rank():
    assert metrics.p95([float(x) for x in range(1, 21)]) == 19.0
    assert metrics.p95([5.0]) == 5.0


def test_markdown_report_has_the_headline_numbers():
    text = metrics.to_markdown(metrics.compute(TWO_TASKS), title="demo")
    assert "# demo" in text and "Tasks/hour" in text and "35.8" in text and "robot2" in text


def test_load_events_reads_the_store_in_order(conn):
    from backend.store import tasks
    t = tasks.create_pick(conn, "ITM010", 1, source_ref=None)
    tasks.apply_event(conn, t["id"], "queued", None, None)
    rows = metrics.load_events(conn)
    assert [(r["task_id"], r["status"]) for r in rows] == [(t["id"], "pending"), (t["id"], "queued")]


def test_pending_events_do_not_open_the_window():
    m = metrics.compute([ev(1, "pending", None, 0)] + [dict(e) for e in TWO_TASKS[:4]])
    # window starts at the first 'queued' (t=0 here too); a lone pending changes nothing
    assert m["window_s"] == 101.0


def test_utilization_never_exceeds_the_window_when_work_continues_after_the_last_completion():
    """A run that timed out had requeues after its last completed task: busy time fell outside
    a window that ended at the last *finished* task, giving 125 % utilization."""
    events = [
        ev(1, "queued", None, 0), ev(1, "assigned", "robot1", 0), ev(1, "completed", "robot1", 100),
        ev(2, "queued", None, 0), ev(2, "assigned", "robot2", 0), ev(2, "requeued", "robot2", 300),
    ]
    m = metrics.compute(events)
    assert m["window_s"] == 300.0                      # last event of any kind
    assert m["utilization"] == {"robot1": round(100 / 300, 3), "robot2": 1.0}
    assert m["tasks_per_hour"] == round(1 / (300 / 3600), 1)
