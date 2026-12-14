"""
Scenario tests for FleetCore with a fake clock and a fake Nav2.

FakeSim plays the node's role: it executes Navigate commands by "arriving" after a
travel time (or failing / never answering, per robot), feeds poses and results back,
and records task events and snapshots.
"""
import math

from fleet_manager.core.fleet import FleetConfig, FleetCore
from fleet_manager.core.model import CancelNav, Navigate, StopRobot, TaskEvent, TaskSpec

ROBOTS = ["robot1", "robot2", "robot3"]
CFG = FleetConfig(dwell_s=3.0, low_battery_pct=30.0, charge_until_pct=90.0, fault_cooldown_s=60.0,
                  nav_speed=0.2, nav_slack_s=20.0, drain_per_m=0.0, idle_drain_per_s=0.0, charge_per_s=5.0)


class FakeSim:
    def __init__(self, core, layout, outcome=None, travel_s=2.0):
        self.core, self.layout, self.t = core, layout, 0.0
        self.outcome = outcome or (lambda robot, cmd: True)   # True / False / None (never answers)
        self.travel_s = travel_s
        self.inflight = {}           # robot -> (Navigate, arrive_at)
        self.events, self.commands, self.snapshots = [], [], []
        for i, name in enumerate(ROBOTS, 1):
            p = layout.locations[f"charger{i}"]
            core.on_pose(name, p.x, p.y, p.yaw)

    def apply(self, cmds):
        for c in cmds:
            self.commands.append((self.t, c))
            if isinstance(c, Navigate):
                self.inflight[c.robot] = (c, self.t + self.travel_s)
            elif isinstance(c, CancelNav):
                self.inflight.pop(c.robot, None)
            elif isinstance(c, TaskEvent):
                self.events.append(c)

    def step(self, dt=0.5):
        self.t += dt
        for robot, (cmd, arrive) in list(self.inflight.items()):
            if self.t < arrive:
                continue
            result = self.outcome(robot, cmd)
            if result is None:
                continue                                  # Nav2 never answers (stuck)
            del self.inflight[robot]
            if result:
                self.core.on_pose(robot, cmd.pose.x, cmd.pose.y, cmd.pose.yaw)
            self.core.on_nav_result(robot, cmd.seq, result)
        self.apply(self.core.tick(self.t))
        self.snapshots.append((self.t, self.core.snapshot()))

    def run(self, seconds, dt=0.5):
        for _ in range(int(seconds / dt)):
            self.step(dt)

    def statuses(self, task_id):
        return [(e.status, e.robot) for e in self.events if e.task_id == task_id]


def _core(layout):
    return FleetCore(layout, ROBOTS, CFG)


def _robot(snapshot, name):
    return next(r for r in snapshot["robots"] if r["name"] == name)


def test_task_completes_with_events_in_order(layout):
    core = _core(layout)
    sim = FakeSim(core, layout)
    assert core.submit(TaskSpec(1, "putaway", "ITM002", 120, "dock", "slot:ITM002")) == (True, "queued")
    sim.run(60)
    statuses = [s for s, _ in sim.statuses(1)]
    assert statuses == ["assigned", "active", "completed"]
    assert all(r["state"] == "IDLE" for r in core.snapshot()["robots"])
    assert core.snapshot()["reservations"] == []


def test_nearest_idle_robot_is_assigned(layout):
    core = _core(layout)
    sim = FakeSim(core, layout)
    core.on_pose("robot2", 1.6, 1.2, 0.0)              # robot2 parked next to the dock
    core.submit(TaskSpec(1, "putaway", "ITM002", 10, "dock", "slot:ITM002"))
    sim.run(1)
    assert sim.statuses(1)[0] == ("assigned", "robot2")


def test_two_robots_never_inside_the_same_aisle(layout):
    core = _core(layout)
    sim = FakeSim(core, layout)
    core.submit(TaskSpec(1, "pick", "ITM001", 1, "slot:ITM001", "packing"))
    core.submit(TaskSpec(2, "pick", "ITM003", 1, "slot:ITM003", "packing"))
    sim.run(120)
    assert [s for s, _ in sim.statuses(1)][-1] == "completed"
    assert [s for s, _ in sim.statuses(2)][-1] == "completed"
    waited = any(r["waiting_for"] == "aisle1" for _, snap in sim.snapshots for r in snap["robots"])
    assert waited, "the second robot should have waited at the aisle entry"
    for _, snap in sim.snapshots:
        assert sum(1 for r in snap["robots"] if r["aisle_held"] == "aisle1") <= 1


def test_estop_cancels_motion_and_resume_completes(layout):
    core = _core(layout)
    sim = FakeSim(core, layout, travel_s=4.0)
    core.submit(TaskSpec(1, "putaway", "ITM002", 10, "dock", "slot:ITM002"))
    sim.run(1)
    moving = [c for _, c in sim.commands if isinstance(c, Navigate)]
    assert moving, "a robot should be navigating"
    stop_cmds = core.set_estop(True)
    sim.apply(stop_cmds)
    assert any(isinstance(c, CancelNav) for c in stop_cmds)
    assert any(isinstance(c, StopRobot) for c in stop_cmds)
    n_nav = sum(isinstance(c, Navigate) for _, c in sim.commands)
    sim.run(10)
    assert sum(isinstance(c, Navigate) for _, c in sim.commands) == n_nav   # nothing moves under e-stop
    assert _robot(core.snapshot(), moving[0].robot)["state"] == "ESTOP"
    core.set_estop(False)
    sim.run(90)
    assert [s for s, _ in sim.statuses(1)][-1] == "completed"


def test_stale_nav_result_after_cancel_is_ignored(layout):
    core = _core(layout)
    sim = FakeSim(core, layout, travel_s=4.0)
    core.submit(TaskSpec(1, "putaway", "ITM002", 10, "dock", "slot:ITM002"))
    sim.run(1)
    nav = [c for _, c in sim.commands if isinstance(c, Navigate)][0]
    sim.apply(core.set_estop(True))
    core.on_nav_result(nav.robot, nav.seq, True)        # late "succeeded" for the cancelled goal
    snap = _robot(core.snapshot(), nav.robot)
    assert snap["step"].startswith("NAV")                 # did not advance


def test_failing_robot_requeues_task_to_another(layout):
    core = _core(layout)
    sim = FakeSim(core, layout, outcome=lambda robot, cmd: robot != "robot1")
    core.on_pose("robot1", 1.6, 1.2, 0.0)               # robot1 is nearest, but its Nav2 always aborts
    core.submit(TaskSpec(1, "putaway", "ITM002", 10, "dock", "slot:ITM002"))
    sim.run(120)
    st = sim.statuses(1)
    assert st[0] == ("assigned", "robot1")
    assert ("requeued", "robot1") in st
    assert st[-1][0] == "completed" and st[-1][1] != "robot1"
    assert sum(1 for s, r in st if s == "assigned" and r == "robot1") == 1   # not re-picked


def test_failed_robot_goes_fault_then_recovers(layout):
    core = _core(layout)
    sim = FakeSim(core, layout, outcome=lambda robot, cmd: robot != "robot1")
    core.on_pose("robot1", 1.6, 1.2, 0.0)
    core.submit(TaskSpec(1, "putaway", "ITM002", 10, "dock", "slot:ITM002"))
    sim.run(10)
    assert _robot(core.snapshot(), "robot1")["state"] == "FAULT"
    sim.run(70)
    assert _robot(core.snapshot(), "robot1")["state"] == "IDLE"


def test_stuck_navigation_counts_as_failure(layout):
    core = _core(layout)
    sim = FakeSim(core, layout, outcome=lambda robot, cmd: None if robot == "robot1" else True)
    core.on_pose("robot1", 1.6, 1.2, 0.0)
    core.submit(TaskSpec(1, "putaway", "ITM002", 10, "dock", "slot:ITM002"))
    sim.run(300)
    st = sim.statuses(1)
    assert ("requeued", "robot1") in st and st[-1][0] == "completed"
    assert any(isinstance(c, CancelNav) and c.robot == "robot1" for _, c in sim.commands)


def test_cancel_releases_held_aisle(layout):
    core = _core(layout)
    sim = FakeSim(core, layout, travel_s=3.0)
    core.submit(TaskSpec(1, "pick", "ITM001", 1, "slot:ITM001", "packing"))
    for _ in range(200):
        sim.step()
        if core.snapshot()["reservations"]:
            break
    assert core.snapshot()["reservations"] == [f"aisle1={sim.statuses(1)[0][1]}"]
    ok, _ = core.cancel(1)
    sim.apply(core.drain_commands())
    assert ok
    assert core.snapshot()["reservations"] == []
    assert sim.statuses(1)[-1][0] == "cancelled"
    assert all(r["state"] == "IDLE" for r in core.snapshot()["robots"])


def test_cancel_queued_task(layout):
    core = _core(layout)
    core.set_estop(True)                                   # nothing gets assigned
    core.submit(TaskSpec(5, "pick", "ITM001", 1, "slot:ITM001", "packing"))
    assert core.cancel(5)[0] is True
    assert [e.status for e in core.drain_commands() if isinstance(e, TaskEvent)] == ["cancelled"]
    assert core.snapshot()["tasks"] == []


def test_low_battery_robots_charge_before_working(layout):
    core = _core(layout)
    sim = FakeSim(core, layout)
    for r in ROBOTS:
        core.set_battery(r, 20.0)
    core.submit(TaskSpec(1, "putaway", "ITM002", 10, "dock", "slot:ITM002"))
    sim.run(2)
    assert sim.statuses(1) == []                           # nobody fit to work yet
    assert any(r["state"] == "CHARGING" for r in core.snapshot()["robots"]) or \
        any(r["task_id"] >= 2_000_000_000 for r in core.snapshot()["robots"])
    sim.run(120)
    assert [s for s, _ in sim.statuses(1)][-1] == "completed"
    assert all(r["battery_pct"] >= 30.0 for r in core.snapshot()["robots"])


def test_robot_down_requeues_and_stays_down(layout):
    core = _core(layout)
    sim = FakeSim(core, layout, travel_s=4.0)
    core.on_pose("robot1", 1.6, 1.2, 0.0)
    core.submit(TaskSpec(1, "putaway", "ITM002", 10, "dock", "slot:ITM002"))
    sim.run(1)
    sim.apply(core.robot_down("robot1", "heartbeat lost"))
    sim.run(120)
    st = sim.statuses(1)
    assert ("requeued", "robot1") in st and st[-1][0] == "completed"
    assert _robot(core.snapshot(), "robot1")["state"] == "DOWN"
    core.robot_up("robot1")
    assert _robot(core.snapshot(), "robot1")["state"] == "IDLE"


def test_pause_one_robot(layout):
    core = _core(layout)
    sim = FakeSim(core, layout, travel_s=4.0)
    core.on_pose("robot1", 1.6, 1.2, 0.0)
    core.submit(TaskSpec(1, "putaway", "ITM002", 10, "dock", "slot:ITM002"))
    sim.run(1)
    ok, _ = core.pause("robot1", True)
    sim.apply(core.drain_commands())
    assert ok and _robot(core.snapshot(), "robot1")["state"] == "PAUSED"
    core.pause("robot1", False)
    sim.run(90)
    assert sim.statuses(1)[-1] == ("completed", "robot1")


def test_manual_goal_not_reported_to_chainly(layout):
    core = _core(layout)
    sim = FakeSim(core, layout)
    ok, _ = core.send_goal("robot2", location="packing")
    assert ok
    sim.run(20)
    navs = [c for _, c in sim.commands if isinstance(c, Navigate) and c.robot == "robot2"]
    assert math.isclose(navs[0].pose.x, 12.5) and math.isclose(navs[0].pose.y, 1.0)
    assert sim.events == []
    assert _robot(core.snapshot(), "robot2")["state"] == "IDLE"


def test_manual_goal_rejected_when_busy_or_unknown(layout):
    core = _core(layout)
    FakeSim(core, layout)
    core.submit(TaskSpec(1, "putaway", "ITM002", 10, "dock", "slot:ITM002"))
    core.tick(0.5)
    busy = next(r["name"] for r in core.snapshot()["robots"] if r["state"] == "BUSY")
    assert core.send_goal(busy, location="packing")[0] is False
    assert core.send_goal("robot9", location="packing")[0] is False
    assert core.send_goal("robot3", location="nowhere")[0] is False


def test_submit_validation(layout):
    core = _core(layout)
    assert core.submit(TaskSpec(1, "putaway", "ITM002", 10, "dock", "slot:ITM002"))[0] is True
    assert core.submit(TaskSpec(1, "putaway", "ITM002", 10, "dock", "slot:ITM002")) == (True, "already known")
    assert core.submit(TaskSpec(2, "pick", "ITM999", 1, "slot:ITM999", "packing"))[0] is False
    assert core.submit(TaskSpec(3, "teleport", "ITM001", 1, "dock", "packing"))[0] is False


def test_goal_superseded_before_acceptance_is_not_current(layout):
    """The node asks this when Nav2 accepts a goal: if e-stop/pause/cancel happened while the
    goal was still being accepted (no handle to cancel yet), it must cancel it right away."""
    core = _core(layout)
    sim = FakeSim(core, layout)
    core.submit(TaskSpec(1, "pick", "ITM010", 1, "slot:ITM010", "packing"))
    sim.step()
    sim.step()                    # tick 1 assigns, tick 2 sends the first goal
    nav = next(c for _, c in sim.commands if isinstance(c, Navigate))
    assert core.nav_is_current(nav.robot, nav.seq)
    core.set_estop(True)
    assert not core.nav_is_current(nav.robot, nav.seq)
    assert not core.nav_is_current("robot9", 1)


def test_finished_task_resubmitted_is_not_run_again(layout):
    core = _core(layout)
    sim = FakeSim(core, layout)
    core.submit(TaskSpec(1, "pick", "ITM010", 1, "slot:ITM010", "packing"))
    sim.run(60)
    assert sim.statuses(1)[-1][0] == "completed"
    assert core.submit(TaskSpec(1, "pick", "ITM010", 1, "slot:ITM010", "packing")) == (True, "already finished")
    sim.run(10)
    assert [s for s, _ in sim.statuses(1)].count("assigned") == 1


def _run_until(sim, cond, limit=300):
    for _ in range(limit):
        sim.step()
        if cond():
            return
    raise AssertionError("condition never met")


def test_robot_down_inside_aisle_keeps_it_blocked_until_recovered(layout):
    """A robot that dies *inside* an aisle physically blocks it: the reservation must stay,
    or the next robot is sent into a blocked one-robot-wide aisle."""
    core = _core(layout)
    sim = FakeSim(core, layout)
    core.submit(TaskSpec(1, "pick", "ITM010", 1, "slot:ITM010", "packing"))
    _run_until(sim, lambda: any(r["step"].startswith("DWELL") for r in core.snapshot()["robots"]))
    victim = next(r["name"] for r in core.snapshot()["robots"] if r["step"].startswith("DWELL"))
    sim.apply(core.robot_down(victim, "no odometry"))
    assert f"aisle3={victim}" in core.snapshot()["reservations"]
    sim.run(30)                                           # the requeued task waits for aisle3
    assert not any(e.status == "completed" for e in sim.events)
    core.robot_up(victim)                                 # operator recovered it
    t_up = sim.t
    sim.run(5)
    first = next(c for t, c in sim.commands if t > t_up and isinstance(c, Navigate))
    assert first.robot == victim and first.label.startswith("aisle3") and "exit" in first.label
    sim.run(120)
    assert sim.statuses(1)[-1][0] == "completed"
    assert core.snapshot()["reservations"] == []


def test_robot_down_outside_aisle_releases_reservation(layout):
    core = _core(layout)
    sim = FakeSim(core, layout, travel_s=6.0)
    core.submit(TaskSpec(1, "pick", "ITM010", 1, "slot:ITM010", "packing"))
    _run_until(sim, lambda: any(r["aisle_held"] for r in core.snapshot()["robots"]))
    holder = next(r["name"] for r in core.snapshot()["robots"] if r["aisle_held"])
    sim.apply(core.robot_down(holder, "no odometry"))      # still driving to the entry
    assert core.snapshot()["reservations"] == []


def test_nav_failure_inside_aisle_keeps_it_then_evacuates_after_cooldown(layout):
    """Seen live: a robot's Nav2 aborted while it was inside aisle3, the aisle was released,
    and another robot was sent in on top of it."""
    core = _core(layout)
    failing = {"on": False}
    sim = FakeSim(core, layout, outcome=lambda robot, cmd: not failing["on"])
    core.submit(TaskSpec(1, "pick", "ITM010", 1, "slot:ITM010", "packing"))
    _run_until(sim, lambda: any(r["step"].startswith("DWELL") for r in core.snapshot()["robots"]))
    victim = next(r["name"] for r in core.snapshot()["robots"] if r["step"].startswith("DWELL"))
    failing["on"] = True
    _run_until(sim, lambda: _robot(core.snapshot(), victim)["state"] == "FAULT")
    assert f"aisle3={victim}" in core.snapshot()["reservations"]
    failing["on"] = False
    sim.run(CFG.fault_cooldown_s + 5)                     # cooldown over -> evacuate, release
    assert f"aisle3={victim}" not in core.snapshot()["reservations"]
    sim.run(120)
    assert sim.statuses(1)[-1][0] == "completed"


def _until_step(sim, core, prefix):
    _run_until(sim, lambda: any(r["step"].startswith(prefix) for r in core.snapshot()["robots"]))
    return next(r["name"] for r in core.snapshot()["robots"] if r["step"].startswith(prefix))


def test_cancel_inside_aisle_keeps_it_then_evacuates(layout):
    """Review #1: an operator cancel must not free an aisle the robot is still standing in."""
    core = _core(layout)
    sim = FakeSim(core, layout)
    core.submit(TaskSpec(1, "pick", "ITM010", 1, "slot:ITM010", "packing"))
    robot = _until_step(sim, core, "DWELL")
    assert core.cancel(1) == (True, "cancelled")
    assert f"aisle3={robot}" in core.snapshot()["reservations"]
    t_cancel = sim.t
    sim.run(5)
    first = next(c for t, c in sim.commands if t > t_cancel and isinstance(c, Navigate))
    assert first.robot == robot and "exit" in first.label
    sim.run(30)
    assert core.snapshot()["reservations"] == []


def test_down_after_reaching_entry_keeps_aisle_even_if_pose_lags(layout):
    """Review #3: AMCL publishes only every 0.25 m, so the last pose can still read 'outside'
    after the robot crossed into the aisle. Reaching the entry commits the robot to the aisle."""
    core = _core(layout)
    sim = FakeSim(core, layout, travel_s=6.0)              # FakeSim only updates pose on arrival
    core.submit(TaskSpec(1, "pick", "ITM010", 1, "slot:ITM010", "packing"))
    robot = _until_step(sim, core, "NAV to slot:ITM010")      # entry reached, driving to the slot
    assert not layout.aisles["aisle3"].rect.contains(*_xy(core, robot))
    sim.apply(core.robot_down(robot, "no odometry"))
    assert f"aisle3={robot}" in core.snapshot()["reservations"]


def _xy(core, robot):
    r = _robot(core.snapshot(), robot)
    return r["x"], r["y"]


def test_manual_pose_goal_inside_an_aisle_is_refused(layout):
    """Review #2: a click-to-go goal has no aisle reservation, so it may not end inside one."""
    from fleet_manager.core.model import Pose
    core = _core(layout)
    FakeSim(core, layout)
    ok, msg = core.send_goal("robot1", pose=Pose(7.0, 7.3, 0.0))       # middle of aisle3
    assert not ok and "aisle3" in msg
    assert core.send_goal("robot1", pose=Pose(1.0, 1.0, 0.0))[0]       # open floor is fine


def test_manual_goal_refused_while_robot_still_holds_an_aisle(layout):
    """Review #8: before evacuation starts, a manual goal into another aisle would hit
    try_acquire's ValueError inside the node's timer and kill fleet_manager."""
    core = _core(layout)
    sim = FakeSim(core, layout)
    core.submit(TaskSpec(1, "pick", "ITM010", 1, "slot:ITM010", "packing"))
    robot = _until_step(sim, core, "DWELL")
    sim.apply(core.robot_down(robot, "no odometry"))
    core.robot_up(robot)                                   # IDLE, still holds aisle3, no tick yet
    ok, msg = core.send_goal(robot, location="slot:ITM001")
    assert not ok and "aisle3" in msg


def _park_core(layout, park_after_s=5.0):
    import dataclasses
    return FleetCore(layout, ROBOTS, dataclasses.replace(CFG, park_after_s=park_after_s))


def _home(layout, robot):
    p = layout.locations[f"charger{ROBOTS.index(robot) + 1}"]
    return p.x, p.y


def test_idle_robot_drives_home_instead_of_staying_at_the_station(layout):
    """Measured in the 20-task run: idle robots stayed at packing, the next robots crowded in,
    bumped, and AMCL lost track (one robot 6-9 m off). Idle robots now park at home."""
    core = _park_core(layout)
    sim = FakeSim(core, layout)
    core.submit(TaskSpec(1, "pick", "ITM010", 1, "slot:ITM010", "packing"))
    _run_until(sim, lambda: sim.statuses(1) and sim.statuses(1)[-1][0] == "completed")
    robot = sim.statuses(1)[-1][1]
    assert _xy(core, robot) == layout.stations["packing"]      # finished at the station's exit point
    sim.run(20)
    assert _xy(core, robot) == _home(layout, robot)
    assert _robot(core.snapshot(), robot)["state"] == "IDLE"


def test_robot_on_its_way_home_can_take_new_work(layout):
    core = _park_core(layout, park_after_s=1.0)
    sim = FakeSim(core, layout, travel_s=30.0)
    core.on_pose("robot1", 12.0, 1.0, 0.0)                 # far from home
    sim.run(2)
    assert _robot(core.snapshot(), "robot1")["step"].startswith("NAV to charger1")
    for r in ("robot2", "robot3"):
        core.pause(r, True)
    core.submit(TaskSpec(1, "pick", "ITM001", 1, "slot:ITM001", "packing"))
    sim.run(1)
    assert sim.statuses(1)[0] == ("assigned", "robot1")
    assert any(isinstance(c, CancelNav) and c.robot == "robot1" for _, c in sim.commands)


def test_robot_charges_at_its_own_home_charger(layout):
    core = _park_core(layout)
    sim = FakeSim(core, layout)
    core.set_battery("robot3", 10.0)
    core.on_pose("robot3", 1.0, 9.0, 0.0)                  # right next to charger1
    sim.run(30)
    assert _xy(core, "robot3") == _home(layout, "robot3")


def test_failed_park_leaves_robot_idle_and_is_not_retried(layout):
    core = _park_core(layout, park_after_s=1.0)
    sim = FakeSim(core, layout, outcome=lambda robot, cmd: not (robot == "robot1" and "charger" in cmd.label))
    core.on_pose("robot1", 12.0, 1.0, 0.0)
    sim.run(20)
    navs = [c for _, c in sim.commands if isinstance(c, Navigate) and c.robot == "robot1"]
    assert len(navs) == 2                                  # first try + one retry, then it gives up
    assert _robot(core.snapshot(), "robot1")["state"] == "IDLE"


def test_two_robots_never_hold_the_packing_station_together(layout):
    core = _core(layout)
    sim = FakeSim(core, layout)
    core.submit(TaskSpec(1, "pick", "ITM001", 1, "slot:ITM001", "packing"))
    core.submit(TaskSpec(2, "pick", "ITM010", 1, "slot:ITM010", "packing"))
    sim.run(200)
    assert [s for s, _ in sim.statuses(1)][-1] == "completed"
    assert [s for s, _ in sim.statuses(2)][-1] == "completed"
    for _, snap in sim.snapshots:
        assert sum(1 for r in snap["robots"] if r["aisle_held"] == "packing") <= 1
    pk = layout.locations["packing"]
    for r in core.snapshot()["robots"]:                    # nobody left parked on the station
        assert (r["x"], r["y"]) != (pk.x, pk.y)
    assert core.snapshot()["reservations"] == []


def test_robot_down_on_a_station_keeps_it_then_drives_out(layout):
    core = _core(layout)
    sim = FakeSim(core, layout)
    core.submit(TaskSpec(1, "pick", "ITM010", 1, "slot:ITM010", "packing"))
    robot = _until_step(sim, core, "DWELL unload")
    sim.apply(core.robot_down(robot, "no odometry"))
    assert f"packing={robot}" in core.snapshot()["reservations"]
    core.robot_up(robot)
    t_up = sim.t
    sim.run(5)
    first = next(c for t, c in sim.commands if t > t_up and isinstance(c, Navigate) and c.robot == robot)
    assert first.label == "packing exit"
    sim.run(30)
    assert core.snapshot()["reservations"] == []
