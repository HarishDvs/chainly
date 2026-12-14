"""Bridge logic with a fake chainly client and a fake fleet submit function."""
from order_bridge.bridge import Bridge
from order_bridge.client import ChainlyUnavailable, Rejected

TASK = {"id": 5, "kind": "putaway", "item_id": "ITM002", "qty": 120, "from_loc": "dock",
        "to_loc": "slot:ITM002", "status": "pending"}


class FakeClient:
    def __init__(self):
        self.pending, self.posted, self.down, self.reject = [], [], False, set()

    def pending_tasks(self):
        if self.down:
            raise ChainlyUnavailable("down")
        return list(self.pending)

    def post_event(self, task_id, status, robot, detail):
        if self.down:
            raise ChainlyUnavailable("down")
        if (task_id, status) in self.reject:
            raise Rejected(409, "invalid transition")
        self.posted.append((task_id, status, robot))
        if status == "queued":
            self.pending = [t for t in self.pending if t["id"] != task_id]


def _bridge():
    client, submitted = FakeClient(), []
    return Bridge(client, submitted.append), client, submitted


def test_pending_task_is_marked_queued_then_submitted():
    bridge, client, submitted = _bridge()
    client.pending = [TASK]
    assert bridge.poll() == 1
    assert [t["id"] for t in submitted] == [5]
    bridge.flush()
    assert client.posted == [(5, "queued", "")]


def test_queued_is_posted_before_fleet_events():
    bridge, client, _ = _bridge()
    client.pending = [TASK]
    bridge.poll()
    bridge.on_fleet_event(5, "assigned", "robot1", "8 steps")    # arrives before the flush
    bridge.flush()
    assert [s for _, s, _ in client.posted] == ["queued", "assigned"]


def test_task_is_submitted_once_even_if_still_pending():
    bridge, client, submitted = _bridge()
    client.pending = [TASK]
    client.down = False
    bridge.poll()
    bridge.poll()                                                 # queued not flushed yet
    assert len(submitted) == 1


def test_chainly_down_keeps_events_in_order_and_retries():
    bridge, client, _ = _bridge()
    bridge.on_fleet_event(5, "assigned", "robot1", "")
    bridge.on_fleet_event(5, "active", "robot1", "")
    client.down = True
    assert bridge.flush() == 0
    assert bridge.backlog() == 2
    client.down = False
    assert bridge.flush() == 2
    assert [s for _, s, _ in client.posted] == ["assigned", "active"]


def test_rejected_event_is_dropped_not_retried():
    bridge, client, _ = _bridge()
    client.reject = {(5, "completed")}
    bridge.on_fleet_event(5, "completed", "robot1", "")
    bridge.on_fleet_event(6, "assigned", "robot2", "")
    bridge.flush()
    assert client.posted == [(6, "assigned", "robot2")] and bridge.backlog() == 0


def test_rejected_submit_marks_task_failed():
    bridge, client, _ = _bridge()
    client.pending = [TASK]
    bridge.poll()
    bridge.on_submit_result(5, False, "unknown location 'slot:ITM099'")
    bridge.flush()
    assert [s for _, s, _ in client.posted] == ["queued", "failed"]


def test_poll_survives_chainly_down():
    bridge, client, submitted = _bridge()
    client.down = True
    assert bridge.poll() == 0 and submitted == []


def test_internal_fleet_tasks_are_not_forwarded():
    bridge, client, _ = _bridge()
    bridge.on_fleet_event(2_000_000_001, "completed", "robot1", "")
    bridge.flush()
    assert client.posted == []


def _task(i):
    return dict(TASK, id=i)


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_at_most_max_inflight_submits_then_the_rest_as_answers_come():
    """A burst of 20 submits overflowed the service's request queue (depth 10) and 10 tasks
    were silently lost in the 20-task scenario. The bridge now keeps <= max_inflight open."""
    client, submitted = FakeClient(), []
    bridge = Bridge(client, submitted.append, clock=Clock(), max_inflight=5)
    client.pending = [_task(i) for i in range(1, 13)]
    assert bridge.poll() == 12
    assert [t["id"] for t in submitted] == [1, 2, 3, 4, 5]
    for i in (1, 2, 3):
        bridge.on_submit_result(i, True, "queued")
    bridge.pump()
    assert [t["id"] for t in submitted] == [1, 2, 3, 4, 5, 6, 7, 8]
    bridge.flush()
    assert [p[0] for p in client.posted] == list(range(1, 13))     # every task marked queued, in order


def test_unanswered_submit_is_resent_after_timeout():
    clock, client, submitted = Clock(), FakeClient(), []
    bridge = Bridge(client, submitted.append, clock=clock, submit_timeout_s=10.0)
    client.pending = [TASK]
    bridge.poll()
    clock.t = 9.0
    bridge.pump()
    assert [t["id"] for t in submitted] == [5]
    clock.t = 10.5
    bridge.pump()
    assert [t["id"] for t in submitted] == [5, 5]                # the fleet answers a repeat "already known"
    bridge.on_submit_result(5, True, "already known")
    clock.t = 30.0
    bridge.pump()
    assert len(submitted) == 2


def test_result_for_a_task_not_in_flight_is_ignored():
    bridge, client, _ = _bridge()
    bridge.on_submit_result(99, False, "late answer to a superseded request")
    bridge.flush()
    assert client.posted == []
