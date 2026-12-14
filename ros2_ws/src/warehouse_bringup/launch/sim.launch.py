"""
Warehouse simulation: one Gazebo Harmonic server + N TurtleBot3 waffles, each with its own Nav2.

    ros2 launch warehouse_bringup sim.launch.py robots:=3 gui:=false

Every robot lives in its own namespace (/robot1, /robot2, ...): its topics, its TF tree
(/tf is remapped to tf), its AMCL and its whole Nav2 stack (nav2_bringup's bringup_launch.py,
with a per-robot params file carrying that robot's AMCL initial pose).

Per robot: robot_state_publisher + a gz<->ROS bridge (config/robot_bridge.yaml) + spawn + Nav2.
Globally: one Gazebo server and ONE /clock bridge. (One clock bridge per robot made sim time
jump backwards, which cleared every TF buffer and aborted all goals.)
"""
import os
import tempfile
from pathlib import Path

import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (AppendEnvironmentVariable, DeclareLaunchArgument, ExecuteProcess,
                            GroupAction, IncludeLaunchDescription, LogInfo, OpaqueFunction)
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, FindExecutable, LaunchConfiguration
from launch_ros.actions import Node

from warehouse_bringup.robots import filter_server_params, robot_params, robot_specs
from warehouse_sim.layout import load


def _robot_actions(spec, params_file: Path, map_yaml: str, autostart: str) -> list:
    tb3_dir = get_package_share_directory("nav2_minimal_tb3_sim")
    bringup_dir = get_package_share_directory("warehouse_bringup")
    nav2_launch = os.path.join(get_package_share_directory("nav2_bringup"), "launch", "bringup_launch.py")
    urdf = Path(tb3_dir, "urdf", "turtlebot3_waffle.urdf").read_text()
    remap_tf = [("/tf", "tf"), ("/tf_static", "tf_static")]
    ns = spec.name
    return [
        LogInfo(msg=f"{ns}: spawn at charger ({spec.x}, {spec.y}, yaw {spec.yaw})"),
        Node(package="robot_state_publisher", executable="robot_state_publisher", namespace=ns,
             parameters=[{"use_sim_time": True, "robot_description": urdf}], remappings=remap_tf),
        Node(package="ros_gz_bridge", executable="parameter_bridge", namespace=ns, name="gz_bridge",
             parameters=[{"config_file": os.path.join(bringup_dir, "config", "robot_bridge.yaml"),
                          "expand_gz_topic_names": True, "use_sim_time": True}]),
        Node(package="ros_gz_sim", executable="create", namespace=ns, output="screen",
             arguments=["-name", ns,
                        "-string", Command([FindExecutable(name="xacro"), " namespace:=", ns, " ",
                                            os.path.join(tb3_dir, "urdf", "gz_waffle.sdf.xacro")]),
                        "-x", str(spec.x), "-y", str(spec.y), "-z", "0.01", "-Y", str(spec.yaw)]),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(nav2_launch),
            launch_arguments={
                "namespace": ns, "use_namespace": "True", "slam": "False", "map": map_yaml,
                "use_sim_time": "True", "params_file": str(params_file), "autostart": autostart,
                "use_composition": "True", "use_respawn": "False",
            }.items(),
        ),
    ]


def _keepout_actions() -> list:
    """Fleet-wide aisle keepout filter (one mask for all robots): mask map server,
    filter info server and the lifecycle manager that activates them. Both publish
    transient-local, so robots whose costmaps start later still receive them."""
    mask_yaml = os.path.join(get_package_share_directory("warehouse_sim"), "maps", "keepout.yaml")
    mask, info = filter_server_params(mask_yaml)
    return [
        Node(package="nav2_map_server", executable="map_server", name="keepout_mask_server",
             namespace="fleet", parameters=[mask]),
        Node(package="nav2_map_server", executable="costmap_filter_info_server",
             name="costmap_filter_info_server", namespace="fleet", parameters=[info]),
        Node(package="nav2_lifecycle_manager", executable="lifecycle_manager",
             name="lifecycle_manager_filters", namespace="fleet",
             parameters=[{"use_sim_time": True, "autostart": True,
                          "node_names": ["keepout_mask_server", "costmap_filter_info_server"]}]),
    ]


def _robots(context, *args, **kwargs):
    sim_dir = get_package_share_directory("warehouse_sim")
    bringup_dir = get_package_share_directory("warehouse_bringup")
    layout = load(os.path.join(sim_dir, "config", "layout.yaml"))
    count = int(LaunchConfiguration("robots").perform(context))
    base = yaml.safe_load(Path(bringup_dir, "config", "nav2_params.yaml").read_text())
    map_yaml = os.path.join(sim_dir, "maps", "warehouse.yaml")
    autostart = LaunchConfiguration("autostart").perform(context)

    actions = []
    for spec in robot_specs(layout, count):
        params_file = Path(tempfile.gettempdir(), f"warehouse_nav2_{spec.name}.yaml")
        params_file.write_text(yaml.safe_dump(robot_params(base, spec), sort_keys=False))
        actions.append(GroupAction(_robot_actions(spec, params_file, map_yaml, autostart)))
    return actions


def generate_launch_description():
    sim_dir = get_package_share_directory("warehouse_sim")
    tb3_dir = get_package_share_directory("nav2_minimal_tb3_sim")
    world = os.path.join(sim_dir, "worlds", "warehouse.sdf")

    return LaunchDescription([
        DeclareLaunchArgument("robots", default_value="3", description="Number of robots (1..3)"),
        DeclareLaunchArgument("gui", default_value="false", description="Open the Gazebo GUI client"),
        DeclareLaunchArgument("autostart", default_value="True", description="Activate Nav2 on start"),
        AppendEnvironmentVariable("GZ_SIM_RESOURCE_PATH", os.path.join(tb3_dir, "models")),
        AppendEnvironmentVariable("GZ_SIM_RESOURCE_PATH", str(Path(tb3_dir).parent.resolve())),
        ExecuteProcess(cmd=["gz", "sim", "-r", "-s", world], output="screen"),
        ExecuteProcess(cmd=["gz", "sim", "-g"], output="screen", condition=IfCondition(LaunchConfiguration("gui"))),
        Node(package="ros_gz_bridge", executable="parameter_bridge", name="clock_bridge",
             arguments=["/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock"]),
        *_keepout_actions(),
        OpaqueFunction(function=_robots),
    ])
