"""
Which robots to spawn and their per-robot Nav2 parameters. Pure Python, unit-tested.

Each robot starts on its own charger, and AMCL is told that pose up front.
Without an initial pose AMCL never publishes map->odom, so the global costmap
and planner can't activate: the failure the first headless spike showed.
"""
import copy
from dataclasses import dataclass

from warehouse_sim.layout import Layout

MAX_ROBOTS = 3  # one charger each


@dataclass(frozen=True)
class RobotSpec:
    name: str
    x: float
    y: float
    yaw: float


def robot_specs(layout: Layout, count: int) -> list[RobotSpec]:
    if not 1 <= count <= MAX_ROBOTS:
        raise ValueError(f"robots must be 1..{MAX_ROBOTS}, got {count}")
    specs = []
    for i in range(1, count + 1):
        pose = layout.locations[f"charger{i}"]
        specs.append(RobotSpec(f"robot{i}", pose.x, pose.y, pose.yaw))
    return specs


def robot_params(base: dict, spec: RobotSpec) -> dict:
    """Base Nav2 params plus this robot's AMCL initial pose (base is not modified)."""
    params = copy.deepcopy(base)
    amcl = params.setdefault("amcl", {}).setdefault("ros__parameters", {})
    amcl["set_initial_pose"] = True
    amcl["initial_pose"] = {"x": spec.x, "y": spec.y, "z": 0.0, "yaw": spec.yaw}
    return params
