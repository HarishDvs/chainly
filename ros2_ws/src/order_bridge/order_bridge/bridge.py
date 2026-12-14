"""
Bridge logic, ROS-free: chainly's pending tasks go to the fleet; fleet task events go back.

Ordering: every status change for chainly goes through ONE FIFO outbox. "queued" is put in
the outbox *before* the task is submitted to the fleet, so chainly can never receive
"assigned" for a task it still thinks is pending (that would be a 409 and a lost event).

Delivery: if chainly is unreachable the outbox stops at its head and keeps everything, in
order, for the next flush (at-least-once). If chainly *rejects* an event (404/409/422) it is
dropped: chainly's state machine already decided, and repeats would be rejected again.

Thread-safety: the node calls poll()/flush() from its HTTP callback group and
on_fleet_event()/on_submit_result() from ROS callbacks on other threads, so the outbox
and the submitted-set are guarded by one lock. HTTP calls happen outside the lock.
"""
import threading
from collections import deque
from typing import Callable

from .client import ChainlyUnavailable, Rejected

INTERNAL_TASK_BASE = 2_000_000_000   # fleet-internal tasks (charging, manual goals): not chainly's


class Bridge:
    def __init__(self, client, submit: Callable[[dict], None], log: Callable[[str], None] = print) -> None:
        self.client = client
        self.submit = submit            # hands a task to the fleet (async; result via on_submit_result)
        self.log = log
        self._lock = threading.Lock()
        self._outbox: deque[tuple[int, str, str, str]] = deque()
        self._submitted: set[int] = set()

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
                    new.append(task)
        for task in new:
            self.submit(task)
        return len(new)

    def on_submit_result(self, task_id: int, accepted: bool, message: str) -> None:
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
