# chainly: supply-chain agents + ROS 2 warehouse fleet

chainly is a FastAPI + LangGraph supply-chain app (inventory risk → forecast → purchase orders),
being extended into warehouse execution: approved POs and dispatch orders become tasks for
simulated robots (ROS 2 Jazzy, Gazebo, Nav2, 3× TurtleBot3).

- Design (binding): `docs/superpowers/specs/2026-12-14-warehouse-fleet-design.md`
- Milestone plans: `docs/superpowers/plans/`

## Repo map

| Path | What |
|---|---|
| `backend/main.py` | FastAPI app, agent endpoints |
| `backend/agents/`, `graph.py`, `state.py` | LangGraph pipeline (Groq LLM) |
| `backend/store/` | SQLite (stdlib sqlite3): items, POs, tasks, task events, stock moves |
| `backend/routes/` | routers: pages, PO decisions, `/api/warehouse/*`, write guards |
| `frontend/` | static pages; `fleet.html` is the robot control page (rosbridge) |
| `ros2_ws/src/` | ROS 2 packages: `warehouse_interfaces`, `warehouse_sim`, `warehouse_bringup`, `fleet_manager` (rclpy), `fleet_monitor` (rclcpp), `order_bridge` (rclpy) |
| `tests/` | pytest for the web app and the hook helpers |
| `.claude/` | hooks (colcon build after ROS edits, tests on Stop), `ros-reviewer` subagent |

## Running things

Web app (Windows, from the repo root):
```
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m uvicorn backend.main:app --reload       # http://127.0.0.1:8000
```
Env: `CHAINLY_DB_PATH` (default `backend/data/chainly.db`), `WAREHOUSE_MODE=local` (enables
task/stock writes), `WAREHOUSE_BRIDGE_TOKEN` (shared with `order_bridge`), `GROQ_API_KEY`.

ROS (inside WSL Ubuntu, from Windows prefix with `wsl.exe -d Ubuntu -- bash -lc "..."`):
```
source /opt/ros/jazzy/setup.bash
cd "/mnt/c/Users/Haris/Coding/ALL projects/chainly/ros2_ws"
colcon build --symlink-install && source install/setup.bash
colcon test --packages-select <pkg> && colcon test-result --verbose
```
Simulation (headless Gazebo; add `gui:=true` for the 3D view):
```
ros2 launch warehouse_bringup sim.launch.py robots:=3
ros2 run warehouse_bringup smoke_nav --robots robot1 robot2 robot3 --goals slot:ITM003 packing slot:ITM010
ros2 launch warehouse_bringup warehouse.launch.py robots:=3       # sim + fleet_manager
ros2 run fleet_manager fleet_scenario --tasks pick:ITM001 pick:ITM003 putaway:ITM002
ros2 topic echo /fleet/state --once
ros2 launch rosbridge_server rosbridge_websocket_launch.xml    # for the /fleet page (ws://localhost:9090)
WAREHOUSE_BRIDGE_TOKEN=<same as chainly> ros2 launch order_bridge bridge.launch.py   # chainly <-> fleet
```
Frontend logic tests (Windows): `node --test frontend/tests/fleetview.test.mjs frontend/tests/rosbridge.test.mjs`
Sim smoke test (on demand, ~3 min): `launch_test src/warehouse_bringup/test/launch_smoke.py`
Measured scenario (chainly + bridge + robots + a robot failure): see the `run-scenario` skill
(`scripts/seed_scenario.py`, `scripts/run_scenario.sh`, `python -m backend.store.metrics <db>`).
Networking: this machine's WSL uses mirrored networking (`%UserProfile%\.wslconfig`), so the bridge in
WSL reaches chainly on Windows at `http://127.0.0.1:8000`. In WSL shells set
`ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` so DDS discovery stays off the LAN.
```
python3 -m warehouse_sim.generate     # after editing warehouse_sim/config/layout.yaml (run in src/warehouse_sim)
```
Stop a sim: Ctrl-C, then `pkill -f "gz sim"` if Gazebo lingers.

## Rules

- No ROS imports in `backend/`; `requirements.txt` stays ROS-free (the EB deploy must keep working).
- SQL: `?` placeholders only, never string-built values.
- Secrets only from env vars. Writes that move stock or create tasks need `WAREHOUSE_MODE=local`;
  bridge writes need `X-Bridge-Token`.
- Functions/components under 250 lines; files that grow past that get split.
- Test-first. A task isn't done until its tests ran green (the Stop hook enforces this).
- Don't push or open PRs without asking Harish. Local commits per task are fine.
- Claude can't `sudo` in WSL: new apt packages go in `scripts/install_ros_deps.sh` and Harish runs it.

## ROS conventions

- Explainable over clever: every line should be easy to explain and defend.
- Each robot lives in its own namespace: `/robot1`, `/robot2`, `/robot3`. Fleet-wide topics are under `/fleet/`.
- Decision logic lives in plain, ROS-free modules (Python classes / C++ classes) with unit tests;
  nodes are thin wrappers that wire topics, services and timers to that logic.
- Every publisher/subscription states its QoS explicitly. Latched state (fleet state, alerts,
  maps) uses transient-local durability.
- Parameters come from YAML in the package's `config/`, never hardcoded tunables.
- Never block inside a callback. No synchronous service/action call from a callback on a
  single-threaded executor (the classic deadlock); use async futures or a reentrant callback group
  on a multi-threaded executor, and say which in a comment.
- Anything simulated (battery, loading) is labelled simulated in code, UI and docs.
- After each milestone: update the project notes in `docs/private/` (not in git) Part 3 with what was built, why,
  the trade-offs and likely questions. Only claims that match code; only measured numbers.
