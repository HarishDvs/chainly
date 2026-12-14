"""
Smoke test: send one Nav2 goal per robot at the same time and report the outcome.

    ros2 run warehouse_bringup smoke_nav --robots robot1 robot2 robot3 --goals slot:ITM003 packing dock

Exits 0 only if every goal SUCCEEDED. Goals are named layout locations (layout.json).
"""
import argparse
import json
import math
import os
import sys
import time

import rclpy
from action_msgs.msg import GoalStatus
from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionClient
from rclpy.node import Node

STATUS = {GoalStatus.STATUS_SUCCEEDED: "SUCCEEDED", GoalStatus.STATUS_ABORTED: "ABORTED",
          GoalStatus.STATUS_CANCELED: "CANCELED"}


def load_locations() -> dict:
    path = os.path.join(get_package_share_directory("warehouse_sim"), "config", "layout.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)["locations"]


def make_pose(loc: dict, stamp) -> PoseStamped:
    pose = PoseStamped()
    pose.header.frame_id = "map"
    pose.header.stamp = stamp
    pose.pose.position.x, pose.pose.position.y = loc["x"], loc["y"]
    pose.pose.orientation.z = math.sin(loc["yaw"] / 2)
    pose.pose.orientation.w = math.cos(loc["yaw"] / 2)
    return pose


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--robots", nargs="+", required=True)
    parser.add_argument("--goals", nargs="+", required=True)
    parser.add_argument("--timeout", type=float, default=240.0)
    args, ros_args = parser.parse_known_args()
    if len(args.robots) != len(args.goals):
        sys.exit("--robots and --goals must have the same length")

    rclpy.init(args=ros_args)
    node = Node("smoke_nav")
    locations = load_locations()
    clients = {r: ActionClient(node, NavigateToPose, f"/{r}/navigate_to_pose") for r in args.robots}
    for robot, client in clients.items():
        if not client.wait_for_server(timeout_sec=120.0):
            sys.exit(f"{robot}: navigate_to_pose server not available")

    start = time.monotonic()
    pending = {}
    for robot, goal_name in zip(args.robots, args.goals):
        goal = NavigateToPose.Goal()
        goal.pose = make_pose(locations[goal_name], node.get_clock().now().to_msg())
        pending[robot] = (goal_name, clients[robot].send_goal_async(goal))
        node.get_logger().info(f"{robot} -> {goal_name}")

    results, handles = {}, {}
    while len(results) < len(pending) and time.monotonic() - start < args.timeout:
        rclpy.spin_once(node, timeout_sec=0.1)
        for robot, (goal_name, fut) in pending.items():
            if robot in results or not fut.done():
                continue
            handle = fut.result()
            if not handle.accepted:
                results[robot] = ("REJECTED", time.monotonic() - start)
                continue
            if robot not in handles:
                handles[robot] = handle.get_result_async()
            elif handles[robot].done():
                status = handles[robot].result().status
                results[robot] = (STATUS.get(status, f"STATUS_{status}"), time.monotonic() - start)

    ok = True
    for robot, (goal_name, _) in pending.items():
        status, secs = results.get(robot, ("TIMEOUT", time.monotonic() - start))
        ok &= status == "SUCCEEDED"
        print(f"{robot:8s} {goal_name:14s} {status:10s} {secs:6.1f} s")
    node.destroy_node()
    rclpy.shutdown()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
