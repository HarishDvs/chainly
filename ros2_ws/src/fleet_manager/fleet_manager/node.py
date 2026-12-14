"""
fleet_manager node: ROS wiring around FleetCore (all decisions live in fleet_manager.core).

Threading: one single-threaded executor. Nothing here blocks: Nav2 goals use
send_goal_async + done-callbacks, services only update the core and return. So the
classic "synchronous call inside a callback deadlocks the executor" cannot happen.
"""
import math
import os
import time
from functools import partial

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.signals import SignalHandlerOptions
from action_msgs.msg import GoalStatus
from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped, Twist
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import Odometry
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
from sensor_msgs.msg import BatteryState
from warehouse_interfaces.msg import FleetState, RobotHealth, RobotState, Task, TaskEvent as TaskEventMsg
from warehouse_interfaces.srv import CancelTask, PauseRobot, SendGoal, SetEStop, SubmitTask
from warehouse_sim.layout import load

from .core.fleet import FleetCore
from .core.model import CancelNav, Navigate, Pose, StopRobot, TaskEvent, TaskSpec
from .core.state import FleetConfig

LATCHED = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE, durability=DurabilityPolicy.TRANSIENT_LOCAL)
EVENTS = QoSProfile(depth=100, reliability=ReliabilityPolicy.RELIABLE, durability=DurabilityPolicy.TRANSIENT_LOCAL)
AMCL_QOS = LATCHED   # amcl publishes amcl_pose reliable + transient-local


def _yaw(q) -> float:
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


class FleetManagerNode(Node):
    def __init__(self) -> None:
        super().__init__("fleet_manager")
        default_layout = os.path.join(get_package_share_directory("warehouse_sim"), "config", "layout.yaml")
        self.declare_parameter("robots", ["robot1", "robot2", "robot3"])
        self.declare_parameter("layout_path", default_layout)
        self.declare_parameter("tick_hz", 10.0)
        self.declare_parameter("state_hz", 2.0)
        for field, default in FleetConfig().__dict__.items():
            self.declare_parameter(field, default)
        cfg = FleetConfig(**{f: self.get_parameter(f).value for f in FleetConfig().__dict__})
        robots = list(self.get_parameter("robots").value)
        self.core = FleetCore(load(self.get_parameter("layout_path").value), robots, cfg)

        self.nav = {r: ActionClient(self, NavigateToPose, f"/{r}/navigate_to_pose") for r in robots}
        self.goal_handles: dict[str, tuple[int, object]] = {}
        # Goals for robots whose navigate_to_pose server isn't discovered yet. Sent once it is;
        # the core's stuck timer still bounds the wait, so a dead server still fails over.
        self.deferred: dict[str, Navigate] = {}
        self.last_odom: dict[str, tuple[float, float]] = {}
        self.cmd_vel = {r: self.create_publisher(Twist, f"/{r}/cmd_vel", 10) for r in robots}
        self.battery_pub = {r: self.create_publisher(BatteryState, f"/{r}/battery_state", 10) for r in robots}
        for r in robots:
            self.create_subscription(PoseWithCovarianceStamped, f"/{r}/amcl_pose", partial(self._on_amcl, r), AMCL_QOS)
            self.create_subscription(Odometry, f"/{r}/odom", partial(self._on_odom, r), qos_profile_sensor_data)

        # Failure handling: fleet_monitor (rclcpp) decides when a robot is DOWN; we requeue its task.
        self.create_subscription(RobotHealth, "/fleet/health", self._on_health,
                                 QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE,
                                            durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.state_pub = self.create_publisher(FleetState, "/fleet/state", LATCHED)
        self.event_pub = self.create_publisher(TaskEventMsg, "/fleet/task_events", EVENTS)
        self.create_service(SubmitTask, "/fleet/submit_task", self._srv_submit)
        self.create_service(CancelTask, "/fleet/cancel_task", self._srv_cancel)
        self.create_service(SetEStop, "/fleet/set_estop", self._srv_estop)
        self.create_service(PauseRobot, "/fleet/pause_robot", self._srv_pause)
        self.create_service(SendGoal, "/fleet/send_goal", self._srv_send_goal)

        self.create_timer(1.0 / self.get_parameter("tick_hz").value, self._tick)
        self.create_timer(1.0 / self.get_parameter("state_hz").value, self._publish_state)
        self.get_logger().info(f"fleet manager up: robots={robots}")

    # ---- inputs -------------------------------------------------------------------
    def _now(self) -> float:
        return self.get_clock().now().nanoseconds / 1e9

    def _on_amcl(self, robot: str, msg: PoseWithCovarianceStamped) -> None:
        p = msg.pose.pose
        self.core.on_pose(robot, p.position.x, p.position.y, _yaw(p.orientation))

    def _on_odom(self, robot: str, msg: Odometry) -> None:
        x, y = msg.pose.pose.position.x, msg.pose.pose.position.y
        last = self.last_odom.get(robot)
        self.last_odom[robot] = (x, y)
        if last is not None:
            self.core.on_odom_distance(robot, math.hypot(x - last[0], y - last[1]))

    def _on_health(self, msg: RobotHealth) -> None:
        if msg.robot not in self.core.robots:
            return
        if msg.status == "DOWN":
            if self.core.robots[msg.robot].mode != "DOWN":
                self.get_logger().error(f"{msg.robot} is DOWN (fleet_monitor): requeueing its task")
            self.deferred.pop(msg.robot, None)
            self._execute(self.core.robot_down(msg.robot, f"no odometry for {msg.odom_age_s:.1f}s"))
        elif self.core.robots[msg.robot].mode == "DOWN":
            self.get_logger().info(f"{msg.robot} is back ({msg.status})")
            self.core.robot_up(msg.robot)

    def _tick(self) -> None:
        for robot, cmd in list(self.deferred.items()):
            if self.nav[robot].server_is_ready():
                del self.deferred[robot]
                self._navigate(cmd)
        self._execute(self.core.tick(self._now()))

    # ---- commands -> ROS ----------------------------------------------------------
    def _execute(self, commands: list) -> None:
        for cmd in commands:
            if isinstance(cmd, Navigate):
                self._navigate(cmd)
            elif isinstance(cmd, CancelNav):
                self.deferred.pop(cmd.robot, None)
                handle = self.goal_handles.pop(cmd.robot, None)
                if handle is not None:
                    handle[1].cancel_goal_async()
            elif isinstance(cmd, StopRobot):
                self.cmd_vel[cmd.robot].publish(Twist())
            elif isinstance(cmd, TaskEvent):
                self.event_pub.publish(TaskEventMsg(task_id=cmd.task_id, status=cmd.status,
                                                    robot=cmd.robot, detail=cmd.detail))
                self.get_logger().info(f"task {cmd.task_id} {cmd.status} {cmd.robot} {cmd.detail}")

    def _navigate(self, cmd: Navigate) -> None:
        client = self.nav[cmd.robot]
        if not client.server_is_ready():
            self.get_logger().warn(f"{cmd.robot}: navigate_to_pose not ready yet; goal deferred")
            self.deferred[cmd.robot] = cmd
            return
        goal = NavigateToPose.Goal()
        goal.pose = PoseStamped()
        goal.pose.header.frame_id = "map"
        goal.pose.header.stamp = self.get_clock().now().to_msg()
        goal.pose.pose.position.x, goal.pose.pose.position.y = cmd.pose.x, cmd.pose.y
        goal.pose.pose.orientation.z = math.sin(cmd.pose.yaw / 2)
        goal.pose.pose.orientation.w = math.cos(cmd.pose.yaw / 2)
        client.send_goal_async(goal).add_done_callback(partial(self._on_goal_response, cmd.robot, cmd.seq))

    def _on_goal_response(self, robot: str, seq: int, future) -> None:
        handle = future.result()
        if not handle.accepted:
            self.core.on_nav_result(robot, seq, False)
            return
        if not self.core.nav_is_current(robot, seq):
            # e-stop / pause / cancel arrived while this goal was being accepted, when there
            # was no handle to cancel yet: cancel it now, or the robot would drive on.
            handle.cancel_goal_async()
            return
        self.goal_handles[robot] = (seq, handle)
        handle.get_result_async().add_done_callback(partial(self._on_result, robot, seq))

    def _on_result(self, robot: str, seq: int, future) -> None:
        status = future.result().status
        if self.goal_handles.get(robot, (None,))[0] == seq:
            del self.goal_handles[robot]
        self.core.on_nav_result(robot, seq, status == GoalStatus.STATUS_SUCCEEDED)

    # ---- services -------------------------------------------------------------------
    def _srv_submit(self, req, res):
        t = req.task
        res.accepted, res.message = self.core.submit(
            TaskSpec(t.id, t.kind, t.item_id, t.qty, t.from_loc, t.to_loc))
        return res

    def _srv_cancel(self, req, res):
        res.ok, res.message = self.core.cancel(req.task_id)
        self._execute(self.core.drain_commands())
        return res

    def _srv_estop(self, req, res):
        self._execute(self.core.set_estop(req.engaged))
        res.ok, res.message = True, "E-STOP ENGAGED (software stop, not safety-rated)" if req.engaged else "e-stop cleared"
        self.get_logger().warn(res.message)
        return res

    def _srv_pause(self, req, res):
        res.ok, res.message = self.core.pause(req.robot, req.paused)
        self._execute(self.core.drain_commands())
        return res

    def _srv_send_goal(self, req, res):
        pose = None if req.location else Pose(req.x, req.y, req.yaw)
        res.ok, res.message = self.core.send_goal(req.robot, location=req.location, pose=pose)
        return res

    # ---- outputs --------------------------------------------------------------------
    def _publish_state(self) -> None:
        snap = self.core.snapshot()
        msg = FleetState(estop=snap["estop"], reservations=snap["reservations"])
        msg.stamp = self.get_clock().now().to_msg()
        msg.robots = [RobotState(**r) for r in snap["robots"]]
        msg.tasks = [Task(**t) for t in snap["tasks"]]
        self.state_pub.publish(msg)
        for r in snap["robots"]:
            batt = BatteryState(percentage=r["battery_pct"] / 100.0, present=True)
            batt.header.stamp = msg.stamp
            batt.location = "SIMULATED"
            self.battery_pub[r["name"]].publish(batt)


    def stop_all_robots(self) -> None:
        """On shutdown: cancel every Nav2 goal and send zero velocity, so robots don't keep
        driving to their last goal with nothing checking aisles, e-stop or pause."""
        futures = [handle.cancel_goal_async() for _, handle in self.goal_handles.values()]
        for pub in self.cmd_vel.values():
            pub.publish(Twist())
        deadline = time.monotonic() + 2.0
        while futures and not all(f.done() for f in futures) and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)


def main() -> None:
    # We handle SIGINT ourselves: rclpy's default handler shuts the context down before
    # `finally` runs, and then the robots could not be stopped.
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = FleetManagerNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        if rclpy.ok():
            node.stop_all_robots()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
