# M4: live aisle-contention scenario (measured 2026-12-14)

Setup: `warehouse.launch.py robots:=3` (headless Gazebo, 3x TB3 waffle, Nav2 per robot,
fleet_manager), then
`ros2 run fleet_manager fleet_scenario --tasks pick:ITM001 pick:ITM003 putaway:ITM002`.
All three tasks need aisle1 (ITM001-004 live there), submitted at the same instant.
Aisle occupancy is measured from the robots' AMCL poses in /fleet/state (2 Hz), not from
the reservation table, so it checks what the robots physically did.

| Run | Change | Result |
|---|---|---|
| 1 | first live run | all completed, but **2 robots inside aisle1 at once**; one goal failed instantly ("navigate_to_pose not ready" -> counted as failure -> requeued) |
| 2 | goals deferred until Nav2 is ready; aisle keepout costmap filter (per robot) | all completed, still **2 in aisle1**; robot3's filter never got its mask (3 mask servers timed out starting); 2 "stuck" requeues: robots waiting at the aisle mouth jammed the robot leaving |
| 3 | one fleet-wide mask server; reserve the aisle **before** driving to the entry; exit to a point 0.7 m past the entry before releasing | **3/3 completed, 0 requeues, max 1 robot in aisle1**; robot1 and robot3 both waited for aisle1 |

Run 3 timings (wall clock, RTF ~1): task 900002 (robot2) 123.0 s, 900003 (robot1) 177.0 s,
900001 (robot3) 179.5 s; robot3 waited 73 s for the aisle before its first move.
WSL memory in use while running: ~1.75 GB (sim + Nav2 x3 + fleet manager), ~0.67 GB after shutdown.

Why run 1 had two robots in the aisle although the reservation was correct: Nav2's planner
cut through aisle1 as a shortcut while a robot *without* the reservation was driving past
it. Reservations only constrain where we send goals, not the path the planner picks. The
keepout mask (aisles at 50% cost, not lethal) makes passing robots prefer the corridors while
a robot whose goal is inside the aisle can still plan into it.
