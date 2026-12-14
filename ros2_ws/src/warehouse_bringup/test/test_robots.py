import math
from pathlib import Path

import pytest

from warehouse_bringup.robots import robot_params, robot_specs
from warehouse_sim.layout import load

LAYOUT = load(Path(__file__).resolve().parents[2] / "warehouse_sim" / "config" / "layout.yaml")


def test_specs_on_distinct_chargers():
    specs = robot_specs(LAYOUT, 3)
    assert [s.name for s in specs] == ["robot1", "robot2", "robot3"]
    assert len({(s.x, s.y) for s in specs}) == 3
    assert (specs[0].x, specs[0].y) == (0.8, 9.2)
    assert specs[0].yaw == pytest.approx(-math.pi / 2, abs=1e-3)


@pytest.mark.parametrize("count", [0, 4, -1])
def test_specs_bounds(count):
    with pytest.raises(ValueError, match="robots must be 1..3"):
        robot_specs(LAYOUT, count)


def test_params_initial_pose():
    base = {"amcl": {"ros__parameters": {"set_initial_pose": False, "alpha1": 0.2}}}
    spec = robot_specs(LAYOUT, 2)[1]
    out = robot_params(base, spec)
    amcl = out["amcl"]["ros__parameters"]
    assert amcl["set_initial_pose"] is True
    assert amcl["initial_pose"] == {"x": 1.8, "y": 9.2, "z": 0.0, "yaw": spec.yaw}
    assert amcl["alpha1"] == 0.2
    assert base["amcl"]["ros__parameters"]["set_initial_pose"] is False  # not mutated


def test_robot_bridge_has_no_clock():
    """Exactly one /clock publisher (a global bridge). With one per robot, interleaved
    clock messages made sim time jump backwards, which cleared every TF buffer and
    aborted all goals in the first 3-robot run."""
    import yaml

    cfg = yaml.safe_load((Path(__file__).resolve().parents[1] / "config" / "robot_bridge.yaml").read_text())
    topics = {entry["topic_name"] for entry in cfg}
    assert "/clock" not in topics and "clock" not in topics
    assert {"odom", "tf", "scan", "cmd_vel", "joint_states", "imu"} <= topics
