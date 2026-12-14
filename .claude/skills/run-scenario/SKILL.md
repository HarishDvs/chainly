---
name: run-scenario
description: Use when measuring the warehouse fleet end to end (chainly -> order_bridge -> fleet_manager -> robots): seeding tasks, running the headless sim with an optional robot failure, and writing metrics to docs/fleet/metrics/.
---

# Run a fleet scenario and record its metrics

Measured numbers only: every figure in `docs/fleet/metrics/` and the project notes comes from a run
made this way. Never edit a number by hand.

## Preconditions
- `ros2_ws` is built (`colcon build --symlink-install`).
- WSL can reach Windows localhost: `%UserProfile%\.wslconfig` has `networkingMode=mirrored`.
- Nothing else heavy running: the 3-robot sim needs ~2-3 GB in WSL. Check `free -m` first.

## Steps
1. **Start chainly on a scratch DB** (Windows, repo root). Generate a throwaway token, never reuse a real one:
   ```
   $env:CHAINLY_DB_PATH="$env:TEMP\scenario.db"; $env:WAREHOUSE_MODE="local"
   $env:WAREHOUSE_BRIDGE_TOKEN = .venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(24))"
   .venv\Scripts\python -m uvicorn backend.main:app --port 8000
   ```
   Delete the scratch DB first so the run starts from seeded stock.
2. **Seed tasks**: `.venv\Scripts\python scripts\seed_scenario.py --picks 17` (3 putaways from the demo POs + 17 picks = 20).
3. **Run** (WSL, same token in `WAREHOUSE_BRIDGE_TOKEN`):
   `bash scripts/run_scenario.sh` (defaults: 3 robots, robot2's Gazebo bridge killed at 180 s, restarted 120 s later).
   `KILL_ROBOT= bash scripts/run_scenario.sh` runs without a failure. Run it in the background and wait for it to exit.
4. **Metrics**: `.venv\Scripts\python -m backend.store.metrics "$env:TEMP\scenario.db" "<title>" > docs/fleet/metrics/<name>.md`,
   then add a short "Setup / What happened" section by hand (from the script's log: kill/restart times, alerts).
5. **Stop chainly** (only the uvicorn you started) and check `free -m` in WSL is back to idle.

## Definitions (from `backend/store/metrics.py`)
- Task time: first `queued` -> `completed`. Window: first `queued` -> last recorded event (so work after the last completion counts).
- Utilization: time a robot held an assignment (`assigned` -> requeued/finished) / window.
- Recovery: `requeued` -> reassigned to another robot, and `requeued` -> completed.
- Times are when chainly recorded events, so each carries up to ~2 s of bridge latency. Say so when quoting them.

## Don'ts
- Don't `pkill -f "$var"` with a possibly empty variable (it matches every process). The script guards this.
- Don't run two sims at once, and don't leave one running after the measurement.
