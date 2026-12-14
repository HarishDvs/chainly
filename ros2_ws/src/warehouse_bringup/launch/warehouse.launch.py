"""
Everything for the demo: simulation (Gazebo + N robots + Nav2) and the fleet manager.

    ros2 launch warehouse_bringup warehouse.launch.py robots:=3 gui:=false
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    bringup = get_package_share_directory("warehouse_bringup")
    fleet = get_package_share_directory("fleet_manager")
    monitor = get_package_share_directory("fleet_monitor")
    return LaunchDescription([
        DeclareLaunchArgument("robots", default_value="3"),
        DeclareLaunchArgument("gui", default_value="false"),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(bringup, "launch", "sim.launch.py")),
            launch_arguments={"robots": LaunchConfiguration("robots"), "gui": LaunchConfiguration("gui")}.items()),
        # Give Gazebo and the Nav2 stacks a head start; the fleet manager also tolerates
        # action servers that aren't ready yet (a NAV to a not-ready server counts as a failure).
        TimerAction(period=20.0, actions=[IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(fleet, "launch", "fleet.launch.py"))),
            IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(monitor, "launch", "monitor.launch.py")))]),
    ])
