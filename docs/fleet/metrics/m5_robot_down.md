# M5: live robot-failure scenarios (measured 2026-12-14)

Setup: `warehouse.launch.py robots:=3` (sim + fleet_manager + fleet_monitor), then
`fleet_scenario --tasks pick:ITM005 pick:ITM012 putaway:ITM002`. About 30 s in, robot2's
Gazebo<->ROS bridge process is killed (`kill -9`): its odometry, lidar and cmd_vel stop at once,
like a robot losing power or its network link. Robot2 was inside aisle3 at that moment.

| Run | What happened | Result |
|---|---|---|
| A (before fix) | Nav2 aborted robot2's goal (no scans); the nav-failure path released aisle3; robot1 was later sent in | all 3 completed, but **2 robots in aisle3** (robot1 + dead robot2) |
| B (fix: failure inside an aisle keeps it reserved; robot evacuates when back), robot2 never recovered | robot1 was assigned the requeued task and **waited** for aisle3 | aisle never shared; task 3 could not finish (aisle physically blocked): correct |
| C (same fix, robot2's bridge restarted 120 s after the kill) | DOWN -> requeue -> robot1 waits -> robot2 RECOVERED -> evacuates aisle3 -> robot1 enters | **3/3 completed, max 1 robot in every aisle** |

Run C numbers:
- Detection: bridge killed at t, `DOWN` alert at t + **2.3 s** (stale threshold 2.0 s, evaluated at 4 Hz). Run A measured 2.1 s.
- Fleet manager reacted (requeue) 0.5 s after the alert.
- Recovery: bridge restarted at r, `RECOVERED` at r + 4.3 s (includes the bridge process starting).
- The requeued task completed 338 s after the scenario started (it waited ~108 s for aisle3).
- Robot2 raised one `STUCK` alert while evacuating (15 s without moving 0.1 m after recovering), then `UNSTUCK`.
- WSL memory after shutdown: ~0.64 GB (everything stopped cleanly).
