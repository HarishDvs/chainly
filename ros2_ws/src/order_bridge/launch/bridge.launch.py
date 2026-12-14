"""chainly <-> fleet bridge. Needs WAREHOUSE_BRIDGE_TOKEN in the environment (same value as chainly's)."""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    params = os.path.join(get_package_share_directory("order_bridge"), "config", "bridge.yaml")
    return LaunchDescription([
        Node(package="order_bridge", executable="order_bridge", name="order_bridge",
             parameters=[params], output="screen"),
    ])
