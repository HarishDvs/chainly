# Milestones 2+3: warehouse world, map and 3 namespaced Nav2 robots: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** `ros2 launch warehouse_bringup sim.launch.py robots:=3` brings up a Gazebo Harmonic warehouse with 3 TurtleBot3 waffles (`/robot1..3`), each with its own Nav2 stack that localises itself at its charger and can navigate to any shelf slot, the dock and the packing station.

**Architecture:** A single `layout.yaml` is the source of truth. A pure-Python generator (`warehouse_sim.layout`, `warehouse_sim.generate`) writes the Gazebo world SDF, the Nav2 map (PGM + YAML) and a JSON copy for chainly and the control page; all are committed. `warehouse_bringup` starts one Gazebo server and includes Nav2's own `tb3_simulation_launch.py` once per robot (`use_simulator:=False`), passing a per-robot params file generated at launch time so AMCL starts at the robot's spawn pose (fixing the "no map→odom TF" failure the spike showed).

**Tech Stack:** ROS 2 Jazzy, Gazebo Harmonic (gz sim 8), ros_gz, nav2_bringup, nav2_minimal_tb3_sim (TB3 waffle), Python 3.12 (WSL), PyYAML, Pillow.

**Spec:** `docs/superpowers/specs/2026-12-14-warehouse-fleet-design.md` (5.1, 5.2, 7)

## Global Constraints

- Packages live in `ros2_ws/src/`; build with `colcon build --symlink-install --parallel-workers 4` (the laptop also runs other work).
- Gazebo runs headless (`-s`, server only) by default; `gui:=true` adds the client. RViz off by default.
- Robots are namespaced `robot1..robotN`; per-robot topics are relative (`scan`, `odom`, `cmd_vel`, `amcl_pose`).
- Nothing in `backend/` changes in this milestone except `GET /api/warehouse/layout` reading the committed JSON.
- Spike facts (2026-12-14): 1 robot + Gazebo + Nav2 ≈ 480 MB RAM, 24 nodes; without an initial pose AMCL never publishes map→odom and the planner fails to activate.

## Layout (Claude's call, recorded in layout.yaml)

- Floor 14 m × 10 m, walls on the boundary, map origin (0,0) at the bottom-left corner.
- 4 shelf rows A–D, each x 3.5→10.5 (7 m) × 0.6 m deep, at y = 2.0, 4.0, 6.0, 8.0 (lower edge). Three aisles 1.4 m wide between them (aisle1 y 2.6–4.0, aisle2 4.6–6.0, aisle3 6.6–8.0), open at both ends to 3.5 m cross-aisles.
- 12 slots, 4 per aisle at x = 4.5, 6.0, 7.5, 9.0, on the aisle centreline: aisle1 ITM001–004, aisle2 ITM005–008, aisle3 ITM009–012. Slot pose faces +y (the upper shelf).
- Each aisle has two entry waypoints just outside it: west (3.0, yc) and east (11.0, yc). Used for reservations in M4.
- Dock (1.5, 1.0), packing station (12.5, 1.0), chargers (0.8, 9.2), (1.8, 9.2), (2.8, 9.2); robots spawn on chargers facing −y (yaw −π/2).
- Aisle width 1.4 m vs TB3 waffle radius 0.22 m: the costmap inflation radius drops 0.55 → 0.35 so the aisle centre stays low-cost (tuned and measured in Task 3).

## Review Focus

1. A layout edit that puts a slot or waypoint inside an obstacle: the generator must fail loudly, not emit a map Nav2 can't plan on. Test in Task 1.
2. Generated files drifting from `layout.yaml`: a test regenerates into a temp dir and compares with the committed files. Test in Task 1.
3. `robots:=0` or `robots:=4` (more robots than chargers): the launch fails with a clear message. Test in Task 2 (pure function).
4. Robots spawning on top of each other: spawn poses come from distinct chargers. Test in Task 2.
5. Windows checkout: generated and launch files keep LF (`.gitattributes` already covers `ros2_ws/**`).

---

### Task 1: `warehouse_sim`: layout model, generator, committed world/map/JSON

**Files:** `ros2_ws/src/warehouse_sim/{package.xml, setup.py, setup.cfg, resource/warehouse_sim, warehouse_sim/__init__.py, warehouse_sim/layout.py, warehouse_sim/generate.py, config/layout.yaml, worlds/warehouse.sdf, maps/warehouse.pgm, maps/warehouse.yaml, config/layout.json, test/test_layout.py, test/test_generate.py}`; `backend/routes/warehouse.py` (+ `GET /layout`), `tests/api/test_layout_api.py`, `backend/data/layout.json` (copy written by the generator).

**Interfaces (produced):**
- `layout.load(path) -> Layout` (dataclass: `size: (w,h)`, `walls`, `shelves: list[Rect]`, `aisles: dict[str, Aisle(rect, west, east)]`, `locations: dict[str, Pose2D]` with keys `dock`, `packing`, `charger1..3`, `slot:ITM001..012`)
- `Layout.obstacles() -> list[Rect]` (walls + shelves), `Layout.validate() -> None` (raises `LayoutError` if any location/waypoint is within 0.3 m of an obstacle or outside the floor)
- `Layout.aisle_of(location_id: str) -> str | None`
- `generate.world_sdf(layout) -> str`, `generate.map_image(layout, resolution=0.05) -> PIL.Image` (L mode, 0 occupied, 254 free, origin bottom-left → image row 0 is the top), `generate.map_yaml(image_name, resolution) -> str`, `generate.layout_json(layout) -> dict`
- CLI: `ros2 run warehouse_sim generate` (= `python -m warehouse_sim.generate --out <pkg src dir>`) writes all files plus `backend/data/layout.json`.

- [ ] Tests: `test_load_has_12_slots_and_3_aisles`; `test_slot_in_shelf_raises` (move `slot:ITM001` to (4.5, 2.3) → `LayoutError`); `test_aisle_of` (`slot:ITM006` → `aisle2`, `dock` → None); `test_map_pixels` (pixel at a shelf centre is 0, at the dock is 254, image size 280×200); `test_committed_files_up_to_date` (regenerate to tmp and byte-compare SDF, PGM, YAML, JSON); `test_world_has_one_model_per_shelf_and_wall`. Backend: `test_layout_endpoint` (`GET /api/warehouse/layout` → 200, 12 slot locations).
- [ ] Run in WSL: `colcon build --packages-select warehouse_sim && colcon test --packages-select warehouse_sim` → expect failures; implement; rerun → pass. Backend pytest → pass.
- [ ] Commit: `feat(sim): warehouse layout, generator, world and map`.

### Task 2: `warehouse_bringup`: one Gazebo, N namespaced Nav2 robots

**Files:** `ros2_ws/src/warehouse_bringup/{package.xml, setup.py, setup.cfg, resource/warehouse_bringup, warehouse_bringup/__init__.py, warehouse_bringup/robots.py, launch/sim.launch.py, config/nav2_params.yaml, test/test_robots.py}`

**Interfaces:**
- `robots.robot_specs(layout, count: int) -> list[RobotSpec(name, x, y, yaw)]`: `robot1..N` on `charger1..N`; `ValueError("robots must be 1..3")` otherwise.
- `robots.robot_params(base: dict, spec) -> dict`: deep copy of base with `amcl.ros__parameters.set_initial_pose = True`, `initial_pose = {x, y, z: 0.0, yaw}`.
- `sim.launch.py` args: `robots` (default 3), `gui` (false), `rviz` (false), `autostart` (true). It runs `gz sim -r -s <world>`, `gz sim -g` if gui, and for each spec writes the params YAML to a temp file and includes `nav2_bringup/launch/tb3_simulation_launch.py` with `namespace=<name>, use_namespace=True, use_simulator=False, headless=True, use_rviz=False, map=<our map>, params_file=<temp>, robot_name=<name>, x_pose.., yaw..`. It sets `GZ_SIM_RESOURCE_PATH` as Nav2's cloned launch does.
- `config/nav2_params.yaml`: copy of Nav2's `nav2_multirobot_params_all.yaml` with inflation_radius 0.35 (both costmaps), the rest unchanged until Task 3 measures otherwise.

- [ ] Tests: `test_specs_on_distinct_chargers`; `test_specs_bounds` (0 and 4 raise); `test_params_initial_pose` (yaw kept, base dict not mutated).
- [ ] Build + test in WSL → pass. Commit: `feat(bringup): multi-robot warehouse sim launch`.

### Task 3: Prove it runs: 1 robot, then 3

**Files:** `ros2_ws/src/warehouse_bringup/warehouse_bringup/smoke_nav.py` (console script `smoke_nav`), `docs/fleet/metrics/m2_sim_resources.md`

- `smoke_nav --robots robot1 robot2 robot3 --goals slot:ITM003 packing dock` waits for each `/robotN/navigate_to_pose` action server, sends one goal per robot (poses from layout.json), and prints per robot: result (SUCCEEDED/ABORTED), wall time and the distance from the goal of the final `amcl_pose`. It exits non-zero unless all succeeded.
- [ ] Launch `robots:=1` headless, run `smoke_nav --robots robot1 --goals slot:ITM001`: expect SUCCEEDED. Tune params if not (record each change and why).
- [ ] Launch `robots:=3`, run 3 simultaneous goals in different aisles: expect 3× SUCCEEDED. Record RAM (free -m), CPU (top) and real-time factor (`gz topic -e -t /stats -n 1`) in `m2_sim_resources.md`.
- [ ] Stop everything (`pkill -f "gz sim"`, `pkill -f ros2`). Commit: `test(sim): 3-robot navigation smoke run and resource numbers`.

### Task 4: Docs

- [ ] `CLAUDE.md`: launch and smoke commands. the project notes Part 3: a "Milestones 2–3, built" section (single-source layout, why a hand-drawn map, namespacing + per-robot TF, why AMCL needs an initial pose and how it's set, inflation vs aisle width, measured resources) and likely questions.
- [ ] Commit: `docs: milestones 2-3 project notes`.
