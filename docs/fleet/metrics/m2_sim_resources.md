# Milestones 2–3: simulation resource and navigation measurements

Measured 2026-12-14 on the dev laptop (Ryzen 7 6800H, 16 threads; WSL2 Ubuntu 24.04 with 12 GB;
ROS 2 Jazzy, Gazebo Harmonic, headless server, no RViz). Command: `smoke_nav` (warehouse_bringup).

| Run | Robots | RAM used by the sim | CPU (all cores) | Gazebo real-time factor | Result |
|---|---|---|---|---|---|
| charger1 → slot:ITM001 | 1 | ≈ 495 MB | ≈ 13 % | 1.01 | SUCCEEDED in 33.8 s |
| simultaneous goals | 3 | ≈ 950 MB | ≈ 35 % | 1.01 | 3 / 3 SUCCEEDED |

3-robot run detail (all goals sent at once):

| Robot | Start | Goal | Time |
|---|---|---|---|
| robot1 | charger1 (0.8, 9.2) | slot:ITM003 (aisle 1) | 44.3 s |
| robot2 | charger2 (1.8, 9.2) | packing (12.5, 1.0) | 64.9 s |
| robot3 | charger3 (2.8, 9.2) | slot:ITM010 (aisle 3) | 20.8 s |

RAM = `free -m` used with the sim running minus before launch. CPU = `top` snapshot during navigation.

## Failure found on the way (and fixed)
The first 3-robot run aborted every goal in 0.3 s. The log showed 364× "Detected jump back in time.
Clearing TF buffer". Each robot's gz bridge was also bridging `/clock`, and three publishers of the
same clock interleave, so sim time occasionally went backwards. That wiped every TF buffer, so the
planners never activated. Fix: one global `/clock` bridge, removed from the per-robot bridge config
(`warehouse_bringup/config/robot_bridge.yaml`, pinned by `test_robot_bridge_has_no_clock`).
After the fix: 0 time jumps, 3/3 goals succeeded.
