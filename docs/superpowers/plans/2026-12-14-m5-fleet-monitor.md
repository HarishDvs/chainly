# M5 fleet_monitor (rclcpp) + failure handling Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox syntax.

**Goal:** an rclcpp node that watches each robot's odometry, battery and fleet state, publishes
per-robot health and alerts, and makes the fleet manager requeue the task of a robot that went silent.

**Architecture:** ROS-free C++ class `HealthMonitor` (gtest) + thin `fleet_monitor_node`;
fleet_manager subscribes to `/fleet/health` and calls `core.robot_down/robot_up`.

**Spec:** docs/superpowers/specs/2026-12-14-warehouse-fleet-design.md §5.4

## Global Constraints
- stale: no odom for 2 s → DOWN. stuck: navigating and moved < 0.1 m in 15 s → STUCK.
  battery LOW < 25 %, CRITICAL < 10 % (battery is SIMULATED, from fleet_manager).
- RobotHealth per robot at 1 Hz; Alert on change, RELIABLE + TRANSIENT_LOCAL.
- Thresholds from `config/monitor.yaml`. Single-threaded executor; explain why in a comment.

## Review Focus
- A robot that never published odom at all must still go DOWN after 2 s.
- STUCK must not fire while a robot waits for an aisle, dwells, or is e-stopped (not navigating).
- A DOWN robot that comes back must be marked OK and become assignable again.
- Alerts fire once per change, not every evaluation.
- Gazebo dying stops /clock: sim time freezes, so nothing goes stale. Document it.

### Task 1: interfaces RobotHealth.msg, Alert.msg
### Task 2: HealthMonitor class + gtest (red first)
`HealthMonitor(robots, HealthConfig)`, `on_odom(robot, t, x, y)`, `on_battery(robot, pct)`,
`on_navigating(robot, bool)`, `evaluate(now) -> vector<AlertEvent>`, `health(now) -> vector<RobotHealthState>`.
Tests: stale_after_2s, never_seen_goes_down, recovers, stuck_only_when_navigating,
moving_robot_not_stuck, battery_levels_alert_once.
### Task 3: node + config + launch; fleet_manager reacts to /fleet/health DOWN/OK; live test
Kill one robot's gz bridge mid-task → DOWN within ~2 s → task requeued → completed by another robot.
Record in docs/fleet/metrics/m5_robot_down.md.
### Task 4: project notes M5 section.
