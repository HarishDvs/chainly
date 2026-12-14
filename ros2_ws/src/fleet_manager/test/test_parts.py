"""Unit tests for the small fleet-core parts: steps, reservations, battery, assignment."""
import pytest

from fleet_manager.core.assignment import choose_robot
from fleet_manager.core.battery import BatteryConfig, SimBattery
from fleet_manager.core.model import TaskSpec
from fleet_manager.core.reservations import Reservations
from fleet_manager.core.steps import steps_to, task_steps


def _kinds(steps):
    return [s.kind for s in steps]


# --- steps -----------------------------------------------------------------
def test_steps_into_aisle_reserve_first_then_approach(layout):
    """Reserve BEFORE approaching: robots denied the aisle wait where they are instead of
    crowding the entry the holder must come out of (seen live: entry jams -> stuck goals)."""
    steps = steps_to("slot:ITM001", (0.8, 9.2), layout, dwell_s=3.0, label="load")
    assert _kinds(steps) == ["ACQUIRE", "NAV", "NAV", "DWELL", "NAV", "RELEASE"]
    assert steps[0].aisle == "aisle1" and steps[5].aisle == "aisle1"
    assert (steps[1].pose.x, steps[1].pose.y) == (3.0, 3.3)        # west entry
    assert (steps[2].pose.x, steps[2].pose.y) == (4.5, 3.3)        # the slot
    assert (steps[4].pose.x, steps[4].pose.y) == (2.3, 3.3)        # exit point, beyond the entry
    assert steps[3].seconds == 3.0 and steps[3].label == "load"


def test_steps_from_east_side_use_east_entry(layout):
    steps = steps_to("slot:ITM004", (12.5, 1.0), layout, dwell_s=3.0, label="load")
    assert (steps[1].pose.x, steps[1].pose.y) == (11.0, 3.3)
    assert (steps[4].pose.x, steps[4].pose.y) == (11.7, 3.3)


def test_steps_to_open_floor_location(layout):
    assert _kinds(steps_to("charger2", (5, 5), layout, dwell_s=3.0, label="")) == ["NAV", "DWELL"]


def test_station_is_reserved_and_left_by_its_exit_point(layout):
    """Measured: three robots sent to packing at once collided; odometry drifted up to 2.3 m and
    AMCL lost a robot by 6.3 m. A station is now a one-robot zone, and a robot drives clear of
    it before releasing it, so finished robots never sit on a station."""
    steps = steps_to("packing", (11.7, 3.3), layout, dwell_s=3.0, label="unload")
    assert _kinds(steps) == ["ACQUIRE", "NAV", "DWELL", "NAV", "RELEASE"]
    assert steps[0].aisle == "packing" and steps[4].aisle == "packing"
    ex = layout.stations["packing"]
    assert (steps[3].pose.x, steps[3].pose.y) == ex and steps[3].label == "packing exit"


def test_task_never_holds_two_zones(layout):
    """At most one zone (aisle or station) at a time: no hold-and-wait, so no deadlock."""
    for task in (TaskSpec(1, "putaway", "ITM002", 1, "dock", "slot:ITM002"),
                 TaskSpec(2, "pick", "ITM010", 1, "slot:ITM010", "packing")):
        held = 0
        for st in task_steps(task, (0.8, 9.2), layout, dwell_s=3.0):
            held += {"ACQUIRE": 1, "RELEASE": -1}.get(st.kind, 0)
            assert held <= 1
        assert held == 0


def test_steps_without_dwell(layout):
    assert _kinds(steps_to("charger2", (5, 5), layout, dwell_s=0.0, label="")) == ["NAV"]


def test_task_steps_putaway(layout):
    task = TaskSpec(7, "putaway", "ITM002", 120, "dock", "slot:ITM002")
    steps = task_steps(task, (0.8, 9.2), layout, dwell_s=3.0)
    assert _kinds(steps) == ["ACQUIRE", "NAV", "DWELL", "NAV", "RELEASE",            # dock (station)
                             "ACQUIRE", "NAV", "NAV", "DWELL", "NAV", "RELEASE"]     # aisle slot
    assert steps[2].label == "load" and steps[8].label == "unload"


def test_unknown_location_raises(layout):
    with pytest.raises(KeyError):
        steps_to("slot:ITM999", (0, 0), layout, 3.0, "load")


# --- reservations ----------------------------------------------------------
def test_reservation_is_exclusive():
    r = Reservations()
    assert r.try_acquire("aisle1", "robot1") is True
    assert r.try_acquire("aisle1", "robot2") is False
    assert r.try_acquire("aisle1", "robot1") is True   # re-entrant for the holder
    assert r.holder("aisle1") == "robot1"
    assert r.release("robot1") == "aisle1"
    assert r.try_acquire("aisle1", "robot2") is True
    assert r.as_list() == ["aisle1=robot2"]


def test_robot_holds_at_most_one_aisle():
    """Hold-and-wait is impossible, so a circular wait (deadlock) can't form."""
    r = Reservations()
    r.try_acquire("aisle1", "robot1")
    with pytest.raises(ValueError):
        r.try_acquire("aisle2", "robot1")


def test_release_when_holding_nothing():
    assert Reservations().release("robot1") is None


# --- battery (simulated) ----------------------------------------------------
CFG = BatteryConfig(drain_per_m=0.5, idle_drain_per_s=0.01, charge_per_s=2.0)


def test_battery_drains_with_distance_and_time():
    b = SimBattery(80.0, CFG)
    assert b.update(dist_m=10.0, dt_s=0.0, charging=False) == pytest.approx(75.0)
    assert b.update(dist_m=0.0, dt_s=100.0, charging=False) == pytest.approx(74.0)


def test_battery_charges_and_clamps():
    b = SimBattery(99.0, CFG)
    assert b.update(0.0, 5.0, charging=True) == 100.0
    assert SimBattery(0.2, CFG).update(10.0, 0.0, charging=False) == 0.0


# --- assignment -------------------------------------------------------------
def test_choose_nearest_candidate():
    assert choose_robot((4.0, 3.0), [("robot1", (0.0, 0.0)), ("robot2", (5.0, 3.0))]) == "robot2"


def test_choose_none_when_no_candidates():
    assert choose_robot((4.0, 3.0), []) is None


def test_choose_tie_breaks_by_name():
    assert choose_robot((0.0, 0.0), [("robot2", (1.0, 0.0)), ("robot1", (0.0, 1.0))]) == "robot1"
