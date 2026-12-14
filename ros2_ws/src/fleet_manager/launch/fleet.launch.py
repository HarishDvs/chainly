"""Fleet manager only (start the simulation first): ros2 launch fleet_manager fleet.launch.py"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    params = os.path.join(get_package_share_directory("fleet_manager"), "config", "fleet.yaml")
    return LaunchDescription([
        Node(package="fleet_manager", executable="fleet_manager", name="fleet_manager",
             parameters=[params], output="screen"),
    ])
