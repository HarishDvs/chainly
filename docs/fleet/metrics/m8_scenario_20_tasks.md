# M8: 20-task scenario with a robot failure

Setup (both runs): real chainly (FastAPI, Windows, scratch DB) seeded through its API by `scripts/seed_scenario.py`
(3 putaways from approved demo POs + 17 picks), `scripts/run_scenario.sh` in WSL: headless Gazebo, 3 robots with Nav2,
fleet_manager, fleet_monitor, order_bridge. robot2's Gazebo bridge is killed at ~180 s (plus a zero command, emulating a
comms watchdog) and restarted ~120 s later. Numbers below come from `backend/store/metrics.py` over chainly's task_events.

**Headline: these runs are dominated by a localization problem (see "Open issue"). They are honest measurements of the
current state, not the fleet's capability. Don't quote them as throughput.**

## Run A: idle robots stay where they finish (current default)
| Metric | Value |
|---|---|
| Completed / failed / cancelled | 20 / 0 / 0 |
| Window (first queued -> last event) | 2158.0 s |
| Tasks/hour | 33.4 |
| Task time mean / p95 / max (queued -> completed) | 1131.8 / 2114.0 / 2157.0 s |

| Robot | Utilization (assigned time / window) |
|---|---|
| robot1 | 84% |
| robot2 | 60% |
| robot3 | 72% |

| Requeued task | From | To | Reassigned after | Completed after |
|---|---|---|---|---|
| 5 | robot2 | robot1 | 47.0 s | 197.0 s |
| 6 | robot2 | robot1 | 28.0 s | 92.0 s |
| 8 | robot3 | robot2 | 32.0 s | - s |
| 8 | robot2 | robot1 | 19.0 s | 214.0 s |
| 9 | robot3 | robot2 | 768.0 s | - s |
| 9 | robot2 | robot1 | 204.0 s | 294.0 s |
| 10 | robot2 | robot1 | 0.0 s | - s |
| 10 | robot1 | robot3 | 118.0 s | - s |
| 10 | robot3 | robot2 | 5.0 s | - s |
| 10 | robot2 | robot3 | 143.0 s | - s |
| 10 | robot3 | robot1 | 14.0 s | 93.0 s |
| 12 | robot1 | robot3 | 47.0 s | - s |
| 12 | robot3 | robot2 | 31.0 s | - s |
| 12 | robot2 | robot1 | 204.0 s | - s |
| 12 | robot1 | robot3 | 152.0 s | 360.0 s |
| 19 | robot2 | robot3 | 50.0 s | 178.0 s |


Requeues: 16 (15 "navigation aborted", 1 "stuck"). All 20 tasks completed.

## Run B: idle robots park at home (`park_after_s: 10`), same scenario
| Metric | Value |
|---|---|
| Completed / failed / cancelled | 11 / 0 / 0 |
| Window (first queued -> last event) | 2646.0 s |
| Tasks/hour | 15.0 |
| Task time mean / p95 / max (queued -> completed) | 612.7 / 1384.0 / 1384.0 s |

| Robot | Utilization (assigned time / window) |
|---|---|
| robot1 | 65% |
| robot2 | 55% |
| robot3 | 47% |

| Requeued task | From | To | Reassigned after | Completed after |
|---|---|---|---|---|
| 3 | robot3 | robot1 | 590.0 s | - s |
| 3 | robot1 | - | None s | - s |
| 4 | robot3 | robot2 | 0.0 s | - s |
| 4 | robot2 | robot1 | 58.0 s | - s |
| 4 | robot1 | robot1 | 728.0 s | - s |
| 5 | robot3 | robot2 | 20.0 s | - s |
| 5 | robot2 | - | None s | - s |
| 6 | robot3 | robot2 | 34.0 s | - s |
| 6 | robot2 | - | None s | - s |
| 7 | robot3 | robot2 | 498.0 s | - s |
| 7 | robot2 | robot1 | 26.0 s | - s |
| 7 | robot1 | robot1 | 62.0 s | - s |
| 7 | robot1 | - | None s | - s |
| 9 | robot3 | - | None s | - s |
| 10 | robot3 | robot1 | 26.0 s | 112.0 s |
| 13 | robot3 | robot2 | 102.0 s | - s |
| 13 | robot2 | - | None s | - s |
| 14 | robot2 | robot3 | 7.0 s | - s |
| 14 | robot3 | robot1 | 16.0 s | 444.0 s |
| 16 | robot1 | robot2 | 45.0 s | - s |
| 16 | robot2 | robot3 | 6.0 s | 94.0 s |

Requeues: 22. Hit the 2700 s timeout with 9 tasks open. No better than run A, so parking is off by default.

## What these runs found and fixed
- order_bridge sent 20 SubmitTask calls at once; the service's request queue (depth 10) dropped 10 tasks silently. Fixed: at most 5 in flight, re-sent after 10 s.
- A robot cut off from ROS kept driving on its last command (Gazebo's diff-drive has no timeout). The scenario now sends a zero command, like a real comms watchdog.
- Metrics: utilization could exceed 100 % when work continued after the last completed task; the window now ends at the last event.

## Open issue: robots lose localization in long runs (measured, not yet fixed)

How it was measured: every ~20 s the Gazebo ground-truth pose of each robot (`/world/warehouse/dynamic_pose/info`,
sim-stamped) was compared with the pose the fleet manager uses (AMCL, from `/fleet/state`, sim-stamped, < 1.2 s apart).

- At rest and early in a run the two agree (0.00-0.3 m).
- Within minutes, robots drift to **4-9 m** errors: e.g. one robot truly at (12.6, 3.5) in the east corridor while AMCL
  places it at (8.2, 3.4) inside aisle1. Nav2's own TF (`map -> base_footprint`) was checked live and is equally wrong,
  so this is real mislocalization, not a stale topic.
- Consequences seen in the logs: Nav2 "failed to plan" from start points inside shelf rows, "no valid trajectories",
  aborted goals, and tasks requeued many times (but every task still finished).
- It also happens with no robot failure injected (diagnostic run), so it is not caused by the failure test.

Likely mechanism (not proven): robots touch shelves while turning (the costmap models the waffle as a 0.22 m circle,
but its rear reaches ~0.26 m from the axle), the wheels slip, odometry drifts, and inside a 7 m aisle with uniform
shelves on both sides the lidar cannot observe position along the aisle, so AMCL cannot correct it.

Candidate fixes, in the order I'd try them:
1. The real waffle footprint polygon in both costmaps instead of `robot_radius: 0.22`.
2. AMCL motion noise (`alpha1-4`) raised so particles spread along the aisle, plus `recovery_alpha_*` for re-localization.
3. Distinct landmarks inside aisles (pillars / end-of-rack markers). Real warehouse robots solve exactly this with
   fiducials: many warehouse AMRs navigate on floor QR codes.
