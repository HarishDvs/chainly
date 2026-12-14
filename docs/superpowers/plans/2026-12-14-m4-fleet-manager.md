# Milestone 4: interfaces + rclpy fleet manager: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** `fleet_manager` (rclpy) takes tasks over a ROS service, assigns each to the nearest idle, charged robot, drives it through the task's steps with Nav2 (`NavigateToPose`), reserves aisles so two robots never enter the same aisle, simulates battery and charging, supports e-stop / pause / cancel / manual goals, and publishes the whole fleet state.

**Architecture:** All decisions live in a ROS-free core (`fleet_manager/core/*.py`, pytest). `FleetCore` takes inputs (`submit`, `on_nav_result`, `on_pose`, `tick`, `set_estop`, …) and returns **commands** (`Navigate`, `CancelNav`, `StopRobot`, `TaskEvent`). The node only translates commands into ROS calls and ROS callbacks into inputs. Everything is async (no blocking calls in callbacks), so a single-threaded executor is safe.

**Tech Stack:** ROS 2 Jazzy, rclpy, nav2_msgs, rosidl (ament_cmake) for interfaces.

**Spec:** design §5.3, §5.2 (interfaces), §4 (aisle reservation).

## Global Constraints
- Interfaces package: `warehouse_interfaces` (ament_cmake + rosidl_default_generators).
- Fleet-wide topics/services under `/fleet/`; per robot under `/robotN/`.
- Parameters from `fleet_manager/config/fleet.yaml`; battery is **simulated** and named so.
- `/fleet/state` and `/fleet/task_events` QoS: reliable; state is transient-local depth 1, events keep-last 100.
- Task ids: chainly tasks use chainly's id (1..10^9); internal charge/manual tasks use ids from 2_000_000_000 upward and are never reported to chainly.

## Interfaces (warehouse_interfaces)
- `msg/Task`: `uint32 id, string kind, string item_id, uint32 qty, string from_loc, string to_loc, string status, string robot`
- `msg/RobotState`: `string name, string state, float32 battery_pct, float64 x, float64 y, float64 yaw, uint32 task_id, string step, string aisle_held, string waiting_for`
- `msg/FleetState`: `builtin_interfaces/Time stamp, bool estop, RobotState[] robots, Task[] tasks, string[] reservations`
- `msg/TaskEvent`: `uint32 task_id, string status, string robot, string detail`
- `srv/SubmitTask`: `Task task --- bool accepted, string message`
- `srv/CancelTask`: `uint32 task_id --- bool ok, string message`
- `srv/SetEStop`: `bool engaged --- bool ok, string message`
- `srv/PauseRobot`: `string robot, bool paused --- bool ok, string message`
- `srv/SendGoal`: `string robot, string location, float64 x, float64 y, float64 yaw --- bool ok, string message` (location wins if non-empty)

## Core behaviour (decided here)
- Robot states: `IDLE, BUSY, CHARGING, PAUSED, ESTOP, FAULT, DOWN`.
- **Steps** for moving to a location: if the location is in an aisle → `NAV(entry nearest to the robot)`, `ACQUIRE(aisle)`, `NAV(location)`, `DWELL(3 s)`, `NAV(same entry)`, `RELEASE(aisle)`; otherwise `NAV(location)`, `DWELL(3 s)`. A task = steps to `from_loc` (dwell = "load") + steps to `to_loc` (dwell = "unload"). Charge task = steps to charger (no dwell) then CHARGING until `charge_until_pct`.
- **ACQUIRE**: if the aisle is free → hold it; else the robot waits at the entry (`waiting_for = aisle`) and retries each tick. A robot holds at most one aisle (it always releases before the next ACQUIRE), so there's no circular wait, so no deadlock.
- **Assignment** (each tick, FIFO over the queue): candidates are `IDLE` robots with battery ≥ `min_battery_to_assign`, not excluded for that task; pick the smallest straight-line distance to the task's first location. Emits `TaskEvent(assigned)`; the first NAV emits `active`.
- **Battery (simulated)**: −`drain_per_m` per metre of odometry, −`idle_drain_per_s`; when a robot finishes a task below `low_battery_pct` (or is idle below it) it gets a charge task to the nearest free charger; CHARGING adds `charge_per_s` until `charge_until_pct`, then IDLE.
- **Failure**: Nav2 abort → retry the same NAV once → then cancel: release the aisle, `TaskEvent(requeued)`, the task goes back to the queue head excluding that robot, and the robot goes `FAULT` for `fault_cooldown_s`, then IDLE. A NAV step running longer than `3 × (dist / 0.2 m/s) + 20 s` counts as an abort (stuck).
- **E-stop**: engaged → `CancelNav` + `StopRobot` for every moving robot, state ESTOP, no assignment; cleared → each robot resumes its current step (re-sends NAV). **Pause** = the same for one robot.
- **Cancel**: queued task → removed; assigned task → `CancelNav`, release, the robot returns to IDLE. Emits `cancelled`.
- **SendGoal** (manual): an internal task of kind `manual` that is only `NAV(location)`; rejected if the robot isn't IDLE.
- `robot_down(name)` (used by the monitor in M5): like a failure, but the robot goes DOWN until `robot_up`.

## Review Focus
1. Two robots ordered into the same aisle at once: exactly one enters, the other waits at the entry, then enters after release. Test in Task 2.
2. E-stop during a NAV, then clear: the robot resumes the same step and the task completes. Test in Task 2.
3. A robot whose Nav2 keeps aborting: the task completes on another robot, and the bad robot is not re-picked for it. Test in Task 2.
4. Cancel a task while its robot holds an aisle: the aisle is released. Test in Task 2.
5. All robots low on battery: tasks wait in the queue (not dropped), robots charge, then work resumes. Test in Task 2.

---

### Task 1: `warehouse_interfaces`
- [ ] Create the package with the msgs/srvs above; `colcon build --packages-select warehouse_interfaces`; check `ros2 interface show warehouse_interfaces/msg/FleetState`.
- [ ] Commit `feat(interfaces): warehouse fleet msgs and srvs`.

### Task 2: fleet core (pure Python, pytest)
Files: `ros2_ws/src/fleet_manager/fleet_manager/core/{__init__,model,steps,reservations,battery,assignment,fleet}.py`, `test/test_{steps,reservations,battery,assignment,fleet}.py`.
- `model.py`: `Pose(x,y,yaw)`, `TaskSpec(id,kind,item_id,qty,from_loc,to_loc)`, `Step(kind: Literal['NAV','ACQUIRE','RELEASE','DWELL'], pose: Pose|None, aisle: str|None, seconds: float, label: str)`, commands `Navigate(robot,pose,label)`, `CancelNav(robot)`, `StopRobot(robot)`, `TaskEvent(task_id,status,robot,detail)`.
- `steps.py`: `steps_to(location_id, from_xy, layout, dwell, label) -> list[Step]`; `task_steps(task, start_xy, layout, dwell_s) -> list[Step]`.
- `reservations.py`: `Reservations.try_acquire(aisle, robot) -> bool`, `.release(robot) -> str|None`, `.holder(aisle)`, `.held_by(robot)`, `.as_list() -> ["aisle1=robot2"]`.
- `battery.py`: `SimBattery(pct, cfg).update(dist_m, dt_s, charging) -> float` (clamped 0..100).
- `assignment.py`: `choose_robot(first_xy, candidates: list[(name, xy)]) -> str|None`.
- `fleet.py`: `FleetCore(layout, robot_names, cfg)` with `submit(TaskSpec) -> (bool, str)`, `cancel(id)`, `send_goal(robot, location|pose)`, `on_pose(robot, x, y, yaw)`, `on_odom_distance(robot, d)`, `on_nav_result(robot, succeeded: bool)`, `set_estop(bool)`, `pause(robot, bool)`, `robot_down(robot)`, `robot_up(robot)`, `tick(now_s) -> list[command]`, `snapshot() -> dict` (for FleetState). Tests drive it with a fake clock and fake nav results.
- [ ] Tests first per module (incl. the Review Focus scenarios); red; implement; green. Commit `feat(fleet): ROS-free fleet core with reservations, battery, recovery`.

### Task 3: fleet_manager node + launch
Files: `fleet_manager/node.py` (console `fleet_manager`), `config/fleet.yaml`, `launch/fleet.launch.py`; `warehouse_bringup/launch/warehouse.launch.py` (sim + fleet manager).
- The node: params → `FleetCore`; per robot an `ActionClient(NavigateToPose, /robotN/navigate_to_pose)`, subs `amcl_pose` and `odom`, pubs `cmd_vel` and `battery_state` (sensor_msgs/BatteryState, simulated); services `/fleet/{submit_task,cancel_task,set_estop,pause_robot,send_goal}`; pubs `/fleet/state` 2 Hz, `/fleet/task_events`; a 10 Hz timer calls `tick` and executes the commands. Goal results come via `add_done_callback`, never by waiting.
- [ ] Smoke: launch the 3-robot warehouse + fleet manager; submit 3 tasks into the same aisle via `ros2 service call`; watch `/fleet/state`: one robot in the aisle at a time, all tasks completed. Record timings.
- [ ] Commit `feat(fleet): fleet_manager node, launch and live smoke run`.

### Task 4: Docs + skills
- [ ] `.claude/skills/ros2-new-node/SKILL.md` and `.claude/skills/ros2-add-interface/SKILL.md`, written from what Tasks 1–3 actually did.
- [ ] the project notes Milestone 4 section; CLAUDE.md commands. Commit.
