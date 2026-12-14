"""
Bridge logic, ROS-free: chainly's pending tasks go to the fleet; fleet task events go back.

Ordering: every status change for chainly goes through ONE FIFO outbox. "queued" is put in
the outbox *before* the task is submitted to the fleet, so chainly can never receive
"assigned" for a task it still thinks is pending (that would be a 409 and a lost event).

Delivery: if chainly is unreachable the outbox stops at its head and keeps everything, in
order, for the next flush (at-least-once). If chainly *rejects* an event (404/409/422) it is
dropped: chainly's state machine already decided, and repeats would be rejected again.

Submits: at most `max_inflight` SubmitTask calls are open at once, and one with no answer
after `submit_timeout_s` is sent again (the fleet answers a repeat "already known"). A burst of
20 calls overflowed the service's request queue (default depth 10) and lost 10 tasks silently.

Thread-safety: the node calls poll()/flush() from its HTTP callback group and
on_fleet_event()/on_submit_result() from ROS callbacks on other threads, so the outbox
and the submitted-set are guarded by one lock. HTTP calls happen outside the lock.
"""
import threading
import time
from collections import deque
from typing import Callable

from .client import ChainlyUnavailable, Rejected

INTERNAL_TASK_BASE = 2_000_000_000   # fleet-internal tasks (charging, manual goals): not chainly's


class Bridge:
    def __init__(self, client, submit: Callable[[dict], None], log: Callable[[str], None] = print,
                 clock: Callable[[], float] = time.monotonic, max_inflight: int = 5,
                 submit_timeout_s: float = 10.0) -> None:
        self.client = client
        self.submit = submit            # hands a task to the fleet (async; result via on_submit_result)
        self.log = log
        self.clock = clock
        self.max_inflight = max_inflight
        self.submit_timeout_s = submit_timeout_s
        self._lock = threading.Lock()
        self._outbox: deque[tuple[int, str, str, str]] = deque()
        self._submitted: set[int] = set()
        self._waiting: deque[dict] = deque()                 # taken from chainly, not yet sent
        self._inflight: dict[int, tuple[dict, float]] = {}   # id -> (task, sent at)

    # ---- chainly -> fleet ----------------------------------------------------------
    def poll(self) -> int:
        try:
            pending = self.client.pending_tasks()
        except ChainlyUnavailable as e:
            self.log(f"chainly unavailable while polling: {e}")
            return 0
        new = []
        with self._lock:
            for task in pending:
                if task["id"] not in self._submitted:
                    self._submitted.add(task["id"])
                    self._outbox.append((task["id"], "queued", "", "sent to fleet"))
                    self._waiting.append(task)
                    new.append(task)
        self.pump()
        return len(new)

    def pump(self) -> int:
        """Re-send timed-out submits, then send waiting tasks up to max_inflight."""
        now, send = self.clock(), []
        with self._lock:
            for task_id, (task, sent) in list(self._inflight.items()):
                if now - sent >= self.submit_timeout_s:
                    self._inflight[task_id] = (task, now)
                    send.append(task)
            while self._waiting and len(self._inflight) < self.max_inflight:
                task = self._waiting.popleft()
                self._inflight[task["id"]] = (task, now)
                send.append(task)
        for task in send:
            self.submit(task)
        return len(send)

    def on_submit_result(self, task_id: int, accepted: bool, message: str) -> None:
        with self._lock:
            if self._inflight.pop(task_id, None) is None:
                return                  # late answer to a request we already re-sent and settled
        if not accepted:
            self.log(f"fleet rejected task {task_id}: {message}")
            self._enqueue(task_id, "failed", "", f"fleet rejected: {message}")

    # ---- fleet -> chainly ----------------------------------------------------------
    def on_fleet_event(self, task_id: int, status: str, robot: str, detail: str) -> None:
        if task_id < INTERNAL_TASK_BASE:
            self._enqueue(task_id, status, robot, detail)

    def flush(self) -> int:
        """Deliver outbox events in order. Returns how many were delivered or dropped."""
        done = 0
        while True:
            with self._lock:
                if not self._outbox:
                    return done
                task_id, status, robot, detail = self._outbox[0]
            try:
                self.client.post_event(task_id, status, robot, detail)
            except ChainlyUnavailable as e:
                self.log(f"chainly unavailable, {self.backlog()} event(s) kept for retry: {e}")
                return done
            except Rejected as e:
                self.log(f"chainly rejected task {task_id} -> {status}: {e}; dropped")
            with self._lock:
                self._outbox.popleft()
            done += 1

    def backlog(self) -> int:
        with self._lock:
            return len(self._outbox)

    def _enqueue(self, task_id: int, status: str, robot: str, detail: str) -> None:
        with self._lock:
            self._outbox.append((task_id, status, robot, detail))
