"""
Run a task scenario against the live fleet and measure it.

    ros2 run fleet_manager fleet_scenario --tasks pick:ITM001 pick:ITM003 putaway:ITM002 [--json out.json]

Submits the tasks at once, then watches /fleet/task_events and /fleet/state until every
task completes (or the timeout). Measures per-task times and checks, from the robots'
real (AMCL) positions, that no aisle ever held more than one robot.
"""
import argparse
import json
import os
import sys
import time

import rclpy
from ament_index_python.packages import get_package_share_directory
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from warehouse_interfaces.msg import FleetState, Task, TaskEvent
from warehouse_interfaces.srv import SubmitTask
from warehouse_sim.layout import load

LATCHED = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE, durability=DurabilityPolicy.TRANSIENT_LOCAL)
EVENTS = QoSProfile(depth=100, reliability=ReliabilityPolicy.RELIABLE, durability=DurabilityPolicy.TRANSIENT_LOCAL)


def spec_to_task(i: int, spec: str) -> Task:
    kind, item = spec.split(":")
    slot = f"slot:{item}"
    frm, to = ("dock", slot) if kind == "putaway" else (slot, "packing")
    return Task(id=i, kind=kind, item_id=item, qty=1, from_loc=frm, to_loc=to)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", nargs="+", required=True)
    # Fresh ids per run by default: re-using ids would get "already finished" answers and
    # replayed (transient-local) events from an earlier run, i.e. a fake pass.
    ap.add_argument("--first-id", type=int, default=900_000 + (int(time.time()) % 100_000) * 10)
    ap.add_argument("--timeout", type=float, default=600.0)
    ap.add_argument("--json", default="")
    args, ros_args = ap.parse_known_args()
    rclpy.init(args=ros_args)
    node = Node("fleet_scenario")
    layout = load(os.path.join(get_package_share_directory("warehouse_sim"), "config", "layout.yaml"))
    AISLES = {n: (a.rect.x0, a.rect.y0, a.rect.x1, a.rect.y1) for n, a in layout.aisles.items()}
    events, max_in_aisle, waits = [], {a: 0 for a in AISLES}, set()

    def on_event(m: TaskEvent):
        events.append((time.monotonic(), m.task_id, m.status, m.robot, m.detail))
        print(f"[{time.monotonic() - t0:6.1f}s] task {m.task_id} {m.status:9s} {m.robot} {m.detail}", flush=True)

    def on_state(m: FleetState):
        for name, (x0, y0, x1, y1) in AISLES.items():
            inside = sum(1 for r in m.robots if x0 <= r.x <= x1 and y0 <= r.y <= y1)
            max_in_aisle[name] = max(max_in_aisle[name], inside)
        waits.update(f"{r.name}->{r.waiting_for}" for r in m.robots if r.waiting_for)

    node.create_subscription(TaskEvent, "/fleet/task_events", on_event, EVENTS)
    node.create_subscription(FleetState, "/fleet/state", on_state, LATCHED)
    client = node.create_client(SubmitTask, "/fleet/submit_task")
    if not client.wait_for_service(timeout_sec=60.0):
        sys.exit("fleet_manager not running")
    t0 = time.monotonic()
    ids = []
    for i, spec in enumerate(args.tasks):
        task = spec_to_task(args.first_id + i, spec)
        fut = client.call_async(SubmitTask.Request(task=task))
        rclpy.spin_until_future_complete(node, fut, timeout_sec=10.0)
        res = fut.result()
        if res is None or not res.accepted or res.message.startswith("already"):
            sys.exit(f"submit {task.id} {spec} not accepted as new: {res.message if res else 'no answer'}")
        print(f"submit {task.id} {spec}: {res.message}", flush=True)
        ids.append(task.id)

    def done():
        finished = {e[1] for e in events if e[2] in ("completed", "cancelled", "failed")}
        return all(i in finished for i in ids)

    while not done() and time.monotonic() - t0 < args.timeout:
        rclpy.spin_once(node, timeout_sec=0.2)

    per_task = {}
    for i in ids:
        evs = [e for e in events if e[1] == i]
        first = {s: t for t, _, s, _, _ in reversed(evs)}
        per_task[i] = {"status": evs[-1][2] if evs else "none", "robot": evs[-1][3] if evs else "",
                       "total_s": round(first.get("completed", time.monotonic()) - t0, 1),
                       "requeued": sum(1 for e in evs if e[2] == "requeued")}
    result = {"tasks": per_task, "max_robots_in_aisle": max_in_aisle, "waits_seen": sorted(waits),
              "elapsed_s": round(time.monotonic() - t0, 1), "all_completed": done()}
    print(json.dumps(result, indent=2))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
    node.destroy_node()
    rclpy.shutdown()
    sys.exit(0 if result["all_completed"] and max(max_in_aisle.values()) <= 1 else 1)
