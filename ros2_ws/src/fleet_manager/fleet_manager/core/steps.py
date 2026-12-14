"""
Turn "go to location X" into concrete steps.

A location inside an aisle is reached through the aisle's nearer entry. The aisle is
reserved BEFORE the robot drives to the entry, so a robot that is refused waits where
it is instead of crowding the mouth the holder must drive out of (a live run showed
two robots jamming the entry and both goals timing out). The robot leaves by the same
entry to an exit point EXIT_CLEARANCE beyond it, so it is clear of the mouth before the
aisle is released. A robot never parks inside an aisle.
"""
import math

from warehouse_sim.layout import Layout

from .model import Pose, Step, TaskSpec

EXIT_CLEARANCE = 0.7   # metres past the entry: a robot length plus margin


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def location_pose(location_id: str, layout: Layout) -> Pose:
    loc = layout.locations[location_id]          # KeyError for unknown locations
    return Pose(loc.x, loc.y, loc.yaw)


def steps_to(location_id: str, from_xy: tuple[float, float], layout: Layout,
             dwell_s: float, label: str) -> list[Step]:
    target = location_pose(location_id, layout)
    aisle_name = layout.aisle_of(location_id)
    dwell = [Step("DWELL", seconds=dwell_s, label=label)] if dwell_s > 0 else []
    if aisle_name is None:
        return [Step("NAV", pose=target, label=location_id), *dwell]

    aisle = layout.aisles[aisle_name]
    side, entry = min((("west", aisle.west), ("east", aisle.east)), key=lambda s: _dist(from_xy, s[1]))
    facing_in = 0.0 if side == "west" else math.pi
    facing_out = math.pi - facing_in
    outward = -1.0 if side == "west" else 1.0
    exit_x = round(entry[0] + outward * EXIT_CLEARANCE, 3)
    return [
        Step("ACQUIRE", aisle=aisle_name),
        Step("NAV", pose=Pose(entry[0], entry[1], facing_in), label=f"{aisle_name} {side} entry"),
        Step("NAV", pose=target, label=location_id),
        *dwell,
        Step("NAV", pose=Pose(exit_x, entry[1], facing_out), label=f"{aisle_name} {side} exit"),
        Step("RELEASE", aisle=aisle_name),
    ]


def task_steps(task: TaskSpec, start_xy: tuple[float, float], layout: Layout, dwell_s: float) -> list[Step]:
    """Pickup (dwell = load) then dropoff (dwell = unload)."""
    pickup = layout.locations[task.from_loc]
    return (steps_to(task.from_loc, start_xy, layout, dwell_s, "load")
            + steps_to(task.to_loc, (pickup.x, pickup.y), layout, dwell_s, "unload"))


def exit_steps(aisle_name: str, from_xy: tuple[float, float], layout: Layout) -> list[Step]:
    """Leave an aisle by its nearer entry to the exit point, then release it."""
    aisle = layout.aisles[aisle_name]
    side, entry = min((("west", aisle.west), ("east", aisle.east)), key=lambda s: _dist(from_xy, s[1]))
    outward = -1.0 if side == "west" else 1.0
    facing_out = math.pi if side == "west" else 0.0
    exit_x = round(entry[0] + outward * EXIT_CLEARANCE, 3)
    return [Step("NAV", pose=Pose(exit_x, entry[1], facing_out), label=f"{aisle_name} {side} exit"),
            Step("RELEASE", aisle=aisle_name)]
