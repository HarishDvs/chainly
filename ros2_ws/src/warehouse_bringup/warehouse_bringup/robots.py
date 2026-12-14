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
    """
    Base Nav2 params plus, for this robot: its AMCL initial pose, and the aisle keepout
    filter on its global costmap. The filter topics are absolute and fleet-wide: the mask
    is the same for every robot, so one mask server serves them all.
    Base is not modified.
    """
    params = copy.deepcopy(base)
    amcl = params.setdefault("amcl", {}).setdefault("ros__parameters", {})
    amcl["set_initial_pose"] = True
    amcl["initial_pose"] = {"x": spec.x, "y": spec.y, "z": 0.0, "yaw": spec.yaw}
    gc = params.setdefault("global_costmap", {}).setdefault("global_costmap", {}).setdefault("ros__parameters", {})
    gc["filters"] = ["keepout_filter"]
    gc["keepout_filter"] = {"plugin": "nav2_costmap_2d::KeepoutFilter", "enabled": True,
                            "filter_info_topic": "/costmap_filter_info"}
    return params


def filter_server_params(mask_yaml: str) -> tuple[dict, dict]:
    """Params for the fleet's one keepout mask map_server and costmap_filter_info_server.
    (Three per-robot copies timed out starting under load in a live run.)"""
    mask_topic = "/keepout_filter_mask"
    mask = {"use_sim_time": True, "yaml_filename": mask_yaml, "topic_name": mask_topic, "frame_id": "map"}
    info = {"use_sim_time": True, "type": 0, "filter_info_topic": "/costmap_filter_info",
            "mask_topic": mask_topic, "base": 0.0, "multiplier": 1.0}
    return mask, info
