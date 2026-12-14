"""Robot health monitor only: ros2 launch fleet_monitor monitor.launch.py"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    params = os.path.join(get_package_share_directory("fleet_monitor"), "config", "monitor.yaml")
    return LaunchDescription([
        Node(package="fleet_monitor", executable="fleet_monitor_node", name="fleet_monitor",
             parameters=[params], output="screen"),
    ])
