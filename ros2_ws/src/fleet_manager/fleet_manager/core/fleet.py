"""
FleetCore: every fleet decision, with no ROS in sight.

Inputs are plain method calls (submit, on_pose, on_nav_result, tick, set_estop, ...).
Outputs are commands (Navigate, CancelNav, StopRobot, TaskEvent) that the ROS node
executes. That split is what makes the whole behaviour unit-testable with a fake
clock and a fake Nav2 (test/test_fleet.py).
"""
import math

from warehouse_sim.layout import Layout

from .assignment import choose_robot
from .battery import SimBattery
from .model import INTERNAL_TASK_BASE, CancelNav, Navigate, Pose, Step, StopRobot, TaskEvent, TaskSpec
from .reservations import Reservations
from .state import FleetConfig, RobotRuntime
from .steps import exit_steps, steps_to, task_steps

CHAINLY_KINDS = ("putaway", "pick")


class FleetCore:
    def __init__(self, layout: Layout, robot_names: list[str], cfg: FleetConfig) -> None:
        self.layout, self.cfg = layout, cfg
        self.robots = {n: RobotRuntime(n, SimBattery(cfg.start_battery_pct, cfg.battery())) for n in robot_names}
        self.queue: list[TaskSpec] = []
        self.tasks: dict[int, dict] = {}            # open tasks, for snapshots
        self.excluded: dict[int, set[str]] = {}     # task id -> robots that failed it
        self.finished: set[int] = set()             # chainly task ids already completed/cancelled
        self.reservations = Reservations()
        self.estop = False
        self.now = 0.0
        self._pending: list = []
        self._seq = 0
        self._next_internal = INTERNAL_TASK_BASE
        self.chargers = sorted(k for k in layout.locations if k.startswith("charger"))
        # Each robot has a home: the charger it starts at. It charges there and parks there when
        # idle, so finished robots don't crowd shared stations (packing, dock).
        self.home = dict(zip(robot_names, self.chargers))

    # ---- inputs -------------------------------------------------------------------
    def submit(self, spec: TaskSpec) -> tuple[bool, str]:
        if spec.id in self.tasks:
            return True, "already known"
        if spec.id in self.finished:
            return True, "already finished"         # a retried submit must not redo the work
        if spec.kind not in CHAINLY_KINDS:
            return False, f"unknown task kind {spec.kind!r}"
        for loc in (spec.from_loc, spec.to_loc):
            if loc not in self.layout.locations:
                return False, f"unknown location {loc!r}"
        self.tasks[spec.id] = {"spec": spec, "status": "queued", "robot": ""}
        self.queue.append(spec)
        return True, "queued"

    def cancel(self, task_id: int) -> tuple[bool, str]:
        for spec in self.queue:
            if spec.id == task_id:
                self.queue.remove(spec)
                self._event(spec, "cancelled", "", "cancelled while queued")
                return True, "cancelled"
        for rt in self.robots.values():
            if rt.task and rt.task.id == task_id:
                task = rt.task
                self._stop_nav(rt)
                if not self._inside_held_aisle(rt):     # still in it: keep it, tick() evacuates
                    self.reservations.release(rt.name)
                rt.clear_task()
                rt.mode, rt.charger = "IDLE", None
                self._event(task, "cancelled", rt.name, "cancelled by operator")
                return True, "cancelled"
        return False, f"unknown task {task_id}"

    def send_goal(self, robot: str, location: str = "", pose: Pose | None = None) -> tuple[bool, str]:
        rt = self.robots.get(robot)
        if rt is None:
            return False, f"unknown robot {robot!r}"
        if rt.mode != "IDLE" or self._halted(rt):
            return False, f"{robot} is not idle"
        held = self.reservations.held_by(robot)
        if held:                                    # must drive out of it first (tick() does that)
            return False, f"{robot} is still leaving {held}"
        if location:
            if location not in self.layout.locations:
                return False, f"unknown location {location!r}"
            steps = steps_to(location, (rt.pose.x, rt.pose.y), self.layout, 0.0, "")
        elif pose is not None:
            aisle = next((n for n, a in self.layout.aisles.items() if a.rect.contains(pose.x, pose.y)), None)
            if aisle:                               # a free-pose goal has no reservation
                return False, f"pose is inside {aisle}: send a slot location instead"
            steps = steps_to_pose(pose)
        else:
            return False, "give a location or a pose"
        self._start_internal(rt, "manual", location or "pose", steps)
        return True, f"{robot} -> {location or (pose.x, pose.y)}"

    def set_estop(self, engaged: bool) -> list:
        self.estop = engaged
        if engaged:
            for rt in self.robots.values():
                self._stop_nav(rt)
                if rt.mode != "DOWN":
                    self._pending.append(StopRobot(rt.name))
        return self.drain_commands()

    def pause(self, robot: str, paused: bool) -> tuple[bool, str]:
        rt = self.robots.get(robot)
        if rt is None:
            return False, f"unknown robot {robot!r}"
        rt.paused = paused
        if paused:
            self._stop_nav(rt)
            self._pending.append(StopRobot(robot))
        return True, f"{robot} {'paused' if paused else 'resumed'}"

    def robot_down(self, robot: str, reason: str) -> list:
        """Requeue its task. A robot that died inside its aisle keeps it blocked (see _fail_task)."""
        rt = self.robots[robot]
        if rt.mode != "DOWN":
            self._fail_task(rt, f"robot down: {reason}", new_mode="DOWN")
        return self.drain_commands()

    def robot_up(self, robot: str) -> None:
        rt = self.robots[robot]
        if rt.mode == "DOWN":
            rt.mode = "IDLE"            # if it still holds an aisle, tick() evacuates it first

    def on_pose(self, robot: str, x: float, y: float, yaw: float) -> None:
        self.robots[robot].pose = Pose(x, y, yaw)

    def on_odom_distance(self, robot: str, dist_m: float) -> None:
        self.robots[robot].battery.update(dist_m, 0.0, charging=False)

    def set_battery(self, robot: str, pct: float) -> None:
        self.robots[robot].battery.pct = pct

    def on_nav_result(self, robot: str, seq: int, succeeded: bool) -> None:
        rt = self.robots[robot]
        if seq != rt.nav_seq or not rt.nav_inflight:
            return                                  # result of a goal we already cancelled
        rt.nav_inflight = False
        if succeeded:
            self._next_step(rt)
        else:
            self._nav_failed(rt, "navigation aborted")

    def nav_is_current(self, robot: str, seq: int) -> bool:
        """False if goal `seq` was superseded (cancelled, e-stop, pause) before Nav2 accepted it."""
        rt = self.robots.get(robot)
        return rt is not None and rt.nav_inflight and rt.nav_seq == seq

    def drain_commands(self) -> list:
        out, self._pending = self._pending, []
        return out

    # ---- the clock ------------------------------------------------------------------
    def tick(self, now: float) -> list:
        dt, self.now = max(0.0, now - self.now), now
        for rt in self.robots.values():
            if rt.mode != "IDLE":
                rt.idle_since = now
            rt.battery.update(0.0, dt, charging=rt.mode == "CHARGING")
            if rt.mode == "FAULT" and now >= rt.fault_until:
                rt.mode = "IDLE"
            if rt.mode == "CHARGING" and rt.battery.pct >= self.cfg.charge_until_pct:
                rt.mode, rt.charger = "IDLE", None
            if self._halted(rt):
                rt.step_started = None              # dwell restarts after a stop
                continue
            if rt.mode == "BUSY":
                self._run_steps(rt)
        if not self.estop:
            for rt in self.robots.values():
                if rt.mode != "IDLE" or rt.paused:
                    continue
                held = self.reservations.held_by(rt.name)
                if held is not None:
                    self._start_internal(rt, "evacuate", held, exit_steps(held, (rt.pose.x, rt.pose.y), self.layout))
                elif rt.battery.pct < self.cfg.low_battery_pct:
                    self._start_charge(rt)
            self._assign()
            for rt in self.robots.values():
                if self._should_park(rt):
                    home = self.home[rt.name]
                    self._start_internal(rt, "park", home, steps_to(home, (rt.pose.x, rt.pose.y), self.layout, 0.0, ""))
        return self.drain_commands()

    def _should_park(self, rt: RobotRuntime) -> bool:
        if (rt.mode != "IDLE" or rt.paused or rt.park_failed or self.cfg.park_after_s <= 0 or rt.name not in self.home
                or self.now - rt.idle_since < self.cfg.park_after_s or self.reservations.held_by(rt.name)):
            return False
        h = self.layout.locations[self.home[rt.name]]
        return math.hypot(rt.pose.x - h.x, rt.pose.y - h.y) > 0.3

    # ---- internals ----------------------------------------------------------------
    def _halted(self, rt: RobotRuntime) -> bool:
        return self.estop or rt.paused

    def _run_steps(self, rt: RobotRuntime) -> None:
        while rt.step is not None:
            step = rt.step
            if step.kind == "NAV":
                if not rt.nav_inflight:
                    self._send_nav(rt, step)
                elif self.now - rt.step_started > rt.nav_limit_s:
                    self._stop_nav(rt)
                    self._nav_failed(rt, f"stuck: no result after {rt.nav_limit_s:.0f}s")
                return
            if step.kind == "ACQUIRE":
                if not self.reservations.try_acquire(step.aisle, rt.name):
                    rt.waiting_for = step.aisle
                    return
                rt.waiting_for = ""
            elif step.kind == "RELEASE":
                self.reservations.release(rt.name)
            elif step.kind == "DWELL":
                if rt.step_started is None:
                    rt.step_started = self.now
                if self.now - rt.step_started < step.seconds:
                    return
            self._next_step(rt)
        if rt.task is not None:
            self._finish(rt)

    def _send_nav(self, rt: RobotRuntime, step) -> None:
        self._seq += 1
        rt.nav_seq, rt.nav_inflight, rt.step_started = self._seq, True, self.now
        dist = math.hypot(step.pose.x - rt.pose.x, step.pose.y - rt.pose.y)
        rt.nav_limit_s = 3 * dist / self.cfg.nav_speed + self.cfg.nav_slack_s
        self._pending.append(Navigate(rt.name, step.pose, self._seq, step.label))
        if not rt.sent_active:
            rt.sent_active = True
            self._event(rt.task, "active", rt.name, step.describe())

    def _next_step(self, rt: RobotRuntime) -> None:
        rt.idx += 1
        rt.step_started, rt.retries = None, 0

    def _stop_nav(self, rt: RobotRuntime) -> None:
        if rt.nav_inflight:
            self._pending.append(CancelNav(rt.name))
            rt.nav_inflight = False

    def _nav_failed(self, rt: RobotRuntime, detail: str) -> None:
        if rt.retries < self.cfg.nav_retries:
            rt.retries += 1                         # re-sent on the next tick
            return
        if rt.task is not None and rt.task.kind == "park":
            self.tasks.pop(rt.task.id, None)        # couldn't get home: stay put, available for work
            rt.clear_task()
            rt.mode, rt.park_failed = "IDLE", True
            return
        self._fail_task(rt, detail, new_mode="FAULT")

    def _inside_held_aisle(self, rt: RobotRuntime) -> bool:
        """Is the robot (possibly) inside the aisle it holds? The pose alone isn't enough: AMCL
        publishes only every ~0.25 m, so once the NAV to the aisle entry is done the robot counts
        as inside until it releases the aisle."""
        held = self.reservations.held_by(rt.name)
        if held is None:
            return False
        if held in self.layout.stations:            # on the station once the NAV to it is done
            return any(s.kind == "NAV" and s.label == held for s in rt.steps[:rt.idx])
        if self.layout.aisles[held].rect.contains(rt.pose.x, rt.pose.y):
            return True
        return any(s.kind == "NAV" and s.label.startswith(f"{held} ") and s.label.endswith(" entry")
                   for s in rt.steps[:rt.idx])

    def _fail_task(self, rt: RobotRuntime, detail: str, new_mode: str) -> None:
        self._stop_nav(rt)
        # A robot that failed *inside* its aisle is still physically in it: keep the aisle
        # reserved, or the next robot is sent into a blocked one-robot-wide aisle. It is
        # evacuated (drive out, then release) once it is IDLE again.
        if not self._inside_held_aisle(rt):
            self.reservations.release(rt.name)
        task = rt.task
        rt.clear_task()
        rt.mode, rt.charger = new_mode, None
        rt.fault_until = self.now + self.cfg.fault_cooldown_s
        if task is None:
            return
        if task.kind in CHAINLY_KINDS:
            self.excluded.setdefault(task.id, set()).add(rt.name)
            self.queue.insert(0, task)
            self._event(task, "requeued", rt.name, detail)
        else:
            self.tasks.pop(task.id, None)

    def _finish(self, rt: RobotRuntime) -> None:
        task = rt.task
        rt.clear_task()
        rt.mode = "CHARGING" if task.kind == "charge" else "IDLE"
        self.excluded.pop(task.id, None)
        if task.kind in CHAINLY_KINDS:
            self._event(task, "completed", rt.name, "")
        else:
            self.tasks.pop(task.id, None)

    def _start_internal(self, rt: RobotRuntime, kind: str, target: str, steps: list) -> None:
        self._next_internal += 1
        spec = TaskSpec(self._next_internal, kind, "", 0, target, target)
        self.tasks[spec.id] = {"spec": spec, "status": "active", "robot": rt.name}
        rt.clear_task()
        rt.task, rt.steps, rt.mode = spec, steps, "BUSY"

    def _available(self, rt: RobotRuntime) -> bool:
        return rt.mode == "IDLE" or (rt.mode == "BUSY" and rt.task is not None and rt.task.kind == "park")

    def _start_charge(self, rt: RobotRuntime) -> None:
        taken = {r.charger for r in self.robots.values() if r.charger}
        free = [c for c in self.chargers if c not in taken]
        if self.home.get(rt.name) in free:
            free = [self.home[rt.name]]             # its own charger when free
        if not free:
            return
        here = (rt.pose.x, rt.pose.y)
        charger = min(free, key=lambda c: math.hypot(self.layout.locations[c].x - here[0],
                                                     self.layout.locations[c].y - here[1]))
        rt.charger = charger
        self._start_internal(rt, "charge", charger, steps_to(charger, here, self.layout, 0.0, ""))

    def _assign(self) -> None:
        for task in list(self.queue):
            excluded = self.excluded.get(task.id, set())
            if excluded >= set(self.robots):
                excluded.clear()                    # every robot failed it once: let all retry
            candidates = [(n, (r.pose.x, r.pose.y)) for n, r in self.robots.items()
                          if self._available(r) and not r.paused and n not in excluded
                          and r.battery.pct >= self.cfg.low_battery_pct]
            pickup = self.layout.locations[task.from_loc]
            name = choose_robot((pickup.x, pickup.y), candidates)
            if name is None:
                continue
            rt = self.robots[name]
            self.queue.remove(task)
            rt.park_failed = False
            if rt.task is not None:                 # was driving home: drop that
                self._stop_nav(rt)
                self.tasks.pop(rt.task.id, None)
            rt.clear_task()
            rt.task, rt.mode = task, "BUSY"
            rt.steps = task_steps(task, (rt.pose.x, rt.pose.y), self.layout, self.cfg.dwell_s)
            self._event(task, "assigned", name, f"{len(rt.steps)} steps")

    def _event(self, task: TaskSpec, status: str, robot: str, detail: str) -> None:
        entry = self.tasks.get(task.id)
        if entry is not None:
            entry["status"], entry["robot"] = status, robot
        if status in ("completed", "cancelled", "failed"):
            self.tasks.pop(task.id, None)
            if task.kind in CHAINLY_KINDS:
                self.finished.add(task.id)
        if task.kind in CHAINLY_KINDS:
            self._pending.append(TaskEvent(task.id, status, robot, detail))

    # ---- output for /fleet/state ----------------------------------------------------------
    def robot_state(self, rt: RobotRuntime) -> str:
        if rt.mode == "DOWN":
            return "DOWN"
        if self.estop:
            return "ESTOP"
        return "PAUSED" if rt.paused else rt.mode

    def snapshot(self) -> dict:
        robots = [{
            "name": rt.name, "state": self.robot_state(rt), "battery_pct": round(rt.battery.pct, 1),
            "x": rt.pose.x, "y": rt.pose.y, "yaw": rt.pose.yaw,
            "task_id": rt.task.id if rt.task else 0,
            "step": rt.step.describe() if rt.step else "",
            "aisle_held": self.reservations.held_by(rt.name) or "", "waiting_for": rt.waiting_for,
        } for rt in self.robots.values()]
        tasks = [{"id": t["spec"].id, "kind": t["spec"].kind, "item_id": t["spec"].item_id,
                  "qty": t["spec"].qty, "from_loc": t["spec"].from_loc, "to_loc": t["spec"].to_loc,
                  "status": t["status"], "robot": t["robot"]} for t in self.tasks.values()]
        return {"estop": self.estop, "robots": robots, "tasks": tasks, "reservations": self.reservations.as_list()}


def steps_to_pose(pose: Pose) -> list:
    return [Step("NAV", pose=pose, label=f"({pose.x:.1f}, {pose.y:.1f})")]
