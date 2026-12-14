---
name: ros2-new-node
description: Use when adding a new ROS 2 node (rclpy or rclcpp) to ros2_ws in chainly. Lays out the ROS-free core + thin node split, QoS, params YAML, launch file and tests the project expects.
---

# New ROS 2 node in chainly

Follow the shape `fleet_manager` established. Every step is test-first.

## 1. Package
- Python: `ament_python`, `package.xml` format 3, maintainer `harish@example.com`, license MIT,
  `<test_depend>ament_copyright/flake8/pep257</test_depend>` are NOT used; just `python3-pytest`.
- `setup.py` installs `config/*.yaml` and `launch/*.launch.py` into `share/<pkg>` and declares
  console scripts. C++: `ament_cmake`, `ament_cmake_gtest` for tests.

## 2. Core first (no ROS imports)
- Put the decisions in `<pkg>/core/` (Python) or a plain C++ class. Inputs are method calls;
  outputs are plain command/event dataclasses. Time comes in as an argument (`tick(now)`),
  never from a clock inside the core.
- Write `test/test_*.py` scenarios against the core with a fake clock first; watch them fail.

## 3. The node (thin)
- Only wiring: subscriptions -> core inputs, timer -> `core.tick(now)`, commands -> publishers,
  action goals, service responses.
- State the QoS of every publisher/subscription explicitly:
  latched state = RELIABLE + TRANSIENT_LOCAL depth 1; event streams = RELIABLE + TRANSIENT_LOCAL
  with depth; sensor topics = `qos_profile_sensor_data`.
- Never block in a callback. Actions/services from callbacks: `*_async` + done-callback on the
  single-threaded executor; say so in the module docstring.
- Per-robot topics are absolute: `/{robot}/...`; fleet-wide under `/fleet/`.
- Anything simulated is labelled simulated (code comment, message field, docs).

## 4. Parameters and launch
- Every tunable is declared with a default and set from `config/<node>.yaml` (`use_sim_time: true`).
- `launch/<node>.launch.py` loads that YAML. Add it to `warehouse_bringup/launch/warehouse.launch.py`
  if it is part of the demo.

## 5. Verify
```
colcon build --symlink-install --packages-select <pkg>
colcon test --packages-select <pkg> && colcon test-result --verbose
```
Then a live check with the sim (kill it afterwards: `pkill -f "gz sim"`). Record measured numbers
in `docs/fleet/metrics/` and the "why" in the project notes in `docs/private/` (not in git) Part 3.
