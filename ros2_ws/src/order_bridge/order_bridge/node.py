"""
order_bridge node: chainly (HTTP) <-> fleet (ROS). Decisions live in order_bridge.bridge.

Threading: MultiThreadedExecutor with two callback groups.
  - http_group (mutually exclusive): the poll timer. urllib calls BLOCK for up to timeout_s,
    so they run here, where blocking only delays the next poll.
  - default group: the /fleet/task_events subscription and SubmitTask responses (fast).
So a slow or dead chainly never stalls ROS callbacks, and SubmitTask is called with
call_async + a done-callback, never waited on.
"""
import os

import rclpy
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from warehouse_interfaces.msg import Task, TaskEvent
from warehouse_interfaces.srv import SubmitTask

from .bridge import Bridge
from .client import ChainlyClient

EVENTS = QoSProfile(depth=100, reliability=ReliabilityPolicy.RELIABLE, durability=DurabilityPolicy.TRANSIENT_LOCAL)


class OrderBridgeNode(Node):
    def __init__(self) -> None:
        super().__init__("order_bridge")
        url = self.declare_parameter("chainly_url", "http://127.0.0.1:8000").value
        poll_s = self.declare_parameter("poll_s", 2.0).value
        timeout_s = self.declare_parameter("http_timeout_s", 3.0).value
        token = os.environ.get("WAREHOUSE_BRIDGE_TOKEN", "")   # secret: env only, never a parameter
        client = ChainlyClient(url, token, timeout_s)             # raises if token missing / http to non-local

        self.submit_client = self.create_client(SubmitTask, "/fleet/submit_task")
        self.bridge = Bridge(client, self._submit, log=lambda m: self.get_logger().warn(m))
        self.create_subscription(TaskEvent, "/fleet/task_events", self._on_event, EVENTS)
        self.create_timer(poll_s, self._cycle, callback_group=MutuallyExclusiveCallbackGroup())
        self.get_logger().info(f"order bridge up: polling {url} every {poll_s}s")

    def _cycle(self) -> None:
        if self.submit_client.service_is_ready():    # fleet not up: leave chainly's tasks pending
            n = self.bridge.poll()                   # (also sends waiting / timed-out submits)
            if n:
                self.get_logger().info(f"{n} new task(s) from chainly")
        self.bridge.flush()                          # events already received go out regardless

    def _submit(self, task: dict) -> None:
        req = SubmitTask.Request(task=Task(
            id=int(task["id"]), kind=task["kind"], item_id=task["item_id"], qty=int(task["qty"]),
            from_loc=task["from_loc"], to_loc=task["to_loc"]))
        future = self.submit_client.call_async(req)
        future.add_done_callback(lambda f, tid=int(task["id"]): self._on_submitted(tid, f))

    def _on_submitted(self, task_id: int, future) -> None:
        res = future.result()
        if res is None:
            self.bridge.on_submit_result(task_id, False, "no response from fleet")
        else:
            self.bridge.on_submit_result(task_id, res.accepted, res.message)

    def _on_event(self, msg: TaskEvent) -> None:
        self.bridge.on_fleet_event(msg.task_id, msg.status, msg.robot, msg.detail)


def main() -> None:
    rclpy.init()
    node = OrderBridgeNode()
    executor = MultiThreadedExecutor(num_threads=2)
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
