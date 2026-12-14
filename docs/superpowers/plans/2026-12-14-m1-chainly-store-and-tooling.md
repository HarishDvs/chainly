# Milestone 1: chainly SQLite store, warehouse API, Claude Code tooling: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** chainly stores items, POs, decisions, robot tasks and stock moves in SQLite, exposes the `/api/warehouse/*` API the ROS order bridge will use, and the repo carries the Claude Code tooling (CLAUDE.md, build/test hooks, review subagent).

**Architecture:** A small `backend/store/` package wraps stdlib `sqlite3` (parameterized SQL only) with one module per concern. Two FastAPI routers (`routes/purchase_orders.py`, `routes/warehouse.py`) replace the in-memory PO decision dict and add the warehouse API. `main.py` keeps the page routes and agent endpoints. Nothing ROS-related enters `backend/` or `requirements.txt`.

**Tech Stack:** Python 3.11, FastAPI 0.115, sqlite3, pytest + httpx (dev only), Claude Code hooks (Python scripts).

**Spec:** `docs/superpowers/specs/2026-12-14-warehouse-fleet-design.md` (sections 5.6, 5.8, 5.11)

## Global Constraints

- No ROS imports in `backend/`; `requirements.txt` stays ROS-free. Test deps go in `requirements-dev.txt` only.
- Parameterized SQL only: no f-strings or `+` building SQL with values.
- DB path: env `CHAINLY_DB_PATH`, default `backend/data/chainly.db` (`*.db` is already gitignored).
- Writes that create tasks, convert POs to tasks, or change stock work only when env `WAREHOUSE_MODE == "local"`; otherwise **403** `{"detail": "Warehouse writes are disabled on this deployment (WAREHOUSE_MODE != local)"}`.
- Bridge event writes need header `X-Bridge-Token` equal to env `WAREHOUSE_BRIDGE_TOKEN`, compared with `hmac.compare_digest`. Missing or wrong → **401**. Env unset → **503** `"Bridge token not configured"`.
- Existing request/response shapes of `/api/agent1/analyze`, `/api/agent3/*` stay. Adding fields is allowed.
- Error responses carry no stack traces or SQL. Functions stay under 250 lines, no `console.log` in new frontend code.
- No commits are pushed. Commit locally per task only once Harish has OK'd committing (see Execution notes).

## Review Focus

1. **Double completion**: the bridge re-sends `completed` for the same task, and stock must change only once (→ 409 on the second, stock unchanged). Test in Task 3.
2. **Over-picking**: dispatching more than the available stock, where available = current_stock minus qty already reserved by open pick tasks (→ 409). Test in Task 4.
3. **Flip-flopping a PO decision**: approve, then reject (the agent3 UI allows the click). The decision is final once approved, so → 409 and the UI reverts the card. Test in Task 5.
4. **Fresh clone / empty DB**: the first request on a machine with no DB file creates the schema and seeds the 12 items without crashing. Test in Task 2.
5. **Pick completion that would drive stock negative** (stock changed since dispatch): completion is recorded, stock clamps at 0, and the stock_move records the real delta and a `"shortfall"` note. Test in Task 3.

---

### Task 1: Dev environment and test harness

**Files:**
- Create: `requirements-dev.txt`, `pytest.ini`, `tests/__init__.py`, `tests/conftest.py`, `tests/test_health.py`
- Modify: `.gitignore` (replace the `.claude/` line with `.claude/settings.local.json`, so the team tooling is versioned), `.ebignore` (add `tests/`, `ros2_ws/`, `.claude/`, `docs/`)

**Interfaces:**
- Produces: fixture `client` (a `fastapi.testclient.TestClient` on `backend.main.app`, with `CHAINLY_DB_PATH` set to a `tmp_path` file and `WAREHOUSE_MODE=local`, `WAREHOUSE_BRIDGE_TOKEN=test-token`), fixture `conn` (a `sqlite3.Connection` on the same tmp DB, initialised).

- [ ] **Step 1:** Create `.venv` (`python -m venv .venv`) and install `-r requirements.txt -r requirements-dev.txt`. `requirements-dev.txt`: `pytest==8.3.4`, `httpx==0.28.1`.
- [ ] **Step 2:** Write `tests/test_health.py::test_health_ok`: `client.get("/health")` → 200, `json()["status"] == "ok"`.
- [ ] **Step 3:** Run `.venv/Scripts/python -m pytest -q`. Expected: 1 passed (the conftest fixture's env vars are harmless until Task 2).
- [ ] **Step 4:** Commit: `chore: add pytest harness and version .claude tooling`.

### Task 2: Store schema, connection and seed

**Files:**
- Create: `backend/store/__init__.py`, `backend/store/db.py`, `tests/store/test_db.py`
- Modify: `backend/main.py`: call `init_db` at startup (lifespan)

**Interfaces:**
- Produces, in `backend/store/db.py`:
  - `db_path() -> Path`: env `CHAINLY_DB_PATH` or `backend/data/chainly.db`
  - `connect(path: Path | None = None) -> sqlite3.Connection`: `row_factory = sqlite3.Row`, `PRAGMA foreign_keys = ON`
  - `init_db(conn) -> None`: `CREATE TABLE IF NOT EXISTS` for all tables, then seed `items` from `backend/data/sample/inventory.csv` only if `items` is empty
  - `get_conn()`: FastAPI dependency yielding a connection and closing it
  - `utcnow() -> str`: ISO-8601 UTC timestamp
- Schema (exact):
  - `items(item_id TEXT PK, item_name TEXT NOT NULL, category TEXT, unit TEXT, current_stock INTEGER NOT NULL CHECK(current_stock >= 0), reorder_point INTEGER NOT NULL, max_stock INTEGER NOT NULL)`
  - `purchase_orders(po_number TEXT PK, source TEXT NOT NULL CHECK(source IN ('llm','demo')), supplier_id TEXT, supplier_name TEXT, urgency TEXT, total_cost REAL, payload TEXT NOT NULL /* original PO JSON */, status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected')), created_at TEXT NOT NULL, decided_at TEXT)`
  - `po_lines(id INTEGER PK, po_number TEXT NOT NULL REFERENCES purchase_orders, item_id TEXT NOT NULL REFERENCES items, qty INTEGER NOT NULL CHECK(qty > 0), unit_price REAL)`
  - `tasks(id INTEGER PK, kind TEXT NOT NULL CHECK(kind IN ('putaway','pick')), item_id TEXT NOT NULL REFERENCES items, qty INTEGER NOT NULL CHECK(qty > 0), from_loc TEXT NOT NULL, to_loc TEXT NOT NULL, source_ref TEXT, status TEXT NOT NULL, robot TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)`
  - `task_events(id INTEGER PK, task_id INTEGER NOT NULL REFERENCES tasks, status TEXT NOT NULL, robot TEXT, detail TEXT, at TEXT NOT NULL)`
  - `stock_moves(id INTEGER PK, item_id TEXT NOT NULL REFERENCES items, delta INTEGER NOT NULL, reason TEXT NOT NULL, task_id INTEGER REFERENCES tasks, note TEXT, at TEXT NOT NULL)`
  - Decision recorded on `purchase_orders.status` (the spec's separate `po_decisions` table is folded in here; Claude's call, one source of truth). `charge`/`manual` tasks live only inside ROS and never reach chainly.

- [ ] **Step 1:** Write the tests: `test_init_creates_tables_and_seeds_12_items` (fresh tmp path → `SELECT COUNT(*) FROM items` == 12, ITM002 `current_stock == 18`); `test_init_is_idempotent` (init twice → still 12, a changed stock is not overwritten); `test_first_request_on_missing_db_file` (client against a non-existent path → `/health` 200 and the file exists).
- [ ] **Step 2:** Run `pytest tests/store/test_db.py -q`. Expected: FAIL, `backend.store` not found.
- [ ] **Step 3:** Implement `backend/store/db.py` as specified; use a FastAPI `lifespan` in `main.py` that opens, inits, closes.
- [ ] **Step 4:** Run `pytest -q`. Expected: all pass.
- [ ] **Step 5:** Commit: `feat(store): sqlite schema, seed, connection dependency`.

### Task 3: Tasks, events and stock application

**Files:**
- Create: `backend/store/tasks.py`, `backend/store/stock.py`, `tests/store/test_tasks.py`

**Interfaces:**
- Locations are strings: `"dock"`, `"packing"`, `"slot:<item_id>"`. The ROS layout (M2) resolves them to poses.
- Statuses: `OPEN = ("pending","queued","assigned","active","requeued")`, `TERMINAL = ("completed","failed","cancelled")`.
- Allowed transitions (anything else → `InvalidTransition`):
  `pending→queued|cancelled`; `queued→assigned|cancelled|failed`; `assigned→active|requeued|cancelled|failed`; `active→completed|requeued|failed|cancelled`; `requeued→assigned|cancelled|failed`.
- Produces, in `backend/store/tasks.py`:
  - `class InvalidTransition(Exception)`, `class NotFound(Exception)`, `class InsufficientStock(Exception)`
  - `create_putaway(conn, item_id: str, qty: int, source_ref: str) -> dict`: from `dock` to `slot:<item>`, status `pending`, plus a `task_events` row
  - `create_pick(conn, item_id: str, qty: int, source_ref: str | None) -> dict`: from `slot:<item>` to `packing`; raises `NotFound` for an unknown item, `InsufficientStock` if `qty > available_stock(conn, item_id)`
  - `list_tasks(conn, status: str | None = None) -> list[dict]`: newest first
  - `get_task(conn, task_id: int) -> dict` (raises `NotFound`)
  - `apply_event(conn, task_id: int, status: str, robot: str | None, detail: str | None) -> dict`: validates the transition, updates the task, writes an event, and on `completed` calls `stock.apply_completion` in the **same transaction** (`with conn:`)
  - Task dict keys: `id, kind, item_id, qty, from_loc, to_loc, source_ref, status, robot, created_at, updated_at`
- Produces, in `backend/store/stock.py`:
  - `list_stock(conn) -> list[dict]`: keys `item_id, item_name, category, unit, current_stock, reorder_point, max_stock, reserved, available`
  - `available_stock(conn, item_id: str) -> int`: `current_stock - SUM(qty of OPEN pick tasks)`
  - `apply_completion(conn, task: dict) -> None`: putaway `+qty`; pick `-qty` clamped at 0, with `note="shortfall: wanted <qty>, had <n>"` when clamped. Writes a `stock_moves` row with the real delta and reason = task kind.

- [ ] **Step 1:** Write the tests: `test_putaway_completion_adds_stock` (walk pending→queued→assigned→active→completed; ITM002 18 → 18+qty; one stock_moves row); `test_double_completion_rejected_stock_once` (second `completed` raises `InvalidTransition`; stock unchanged); `test_illegal_transition` (pending→completed raises); `test_pick_reserves_and_blocks_overpick` (ITM002 stock 18: pick 10 OK, then pick 9 raises `InsufficientStock`, `available_stock == 8`); `test_pick_shortfall_clamps_at_zero` (pick 10, set stock to 4 directly, complete → stock 0, move delta −4, note starts `"shortfall"`); `test_events_logged_per_transition` (4 transitions → 5 events incl. creation).
- [ ] **Step 2:** Run `pytest tests/store/test_tasks.py -q`. Expected: FAIL, import error.
- [ ] **Step 3:** Implement both modules.
- [ ] **Step 4:** Run `pytest -q`. Expected: all pass.
- [ ] **Step 5:** Commit: `feat(store): task state machine and stock moves`.

### Task 4: Warehouse API router

**Files:**
- Create: `backend/routes/__init__.py`, `backend/routes/guards.py`, `backend/routes/warehouse.py`, `tests/api/test_warehouse_api.py`
- Modify: `backend/main.py` (`app.include_router`), add `GET /fleet` serving `frontend/fleet.html` only if the file exists (404 otherwise; the page arrives in M7)

**Interfaces:**
- Consumes: Task 3 functions and exceptions; `get_conn`.
- Produces, in `guards.py`: `require_local_mode()` (dependency → 403 per Global Constraints), `require_bridge_token(x_bridge_token: str | None = Header(None))` (401/503 per Global Constraints).
- Endpoints (prefix `/api/warehouse`):
  - `GET /stock` → `{"items": list_stock(...)}`
  - `GET /tasks?status=<one of OPEN+TERMINAL>` → `{"tasks": [...]}`; an unknown status → 422
  - `POST /tasks` body `DispatchOrder{item_id: str (pattern ^ITM\d{3}$), qty: int (1..10000)}`, guard local → 201 task; `NotFound` → 404, `InsufficientStock` → 409 `{"detail": "Only <n> available"}`
  - `POST /tasks/{task_id}/events` body `TaskEvent{status: Literal[...all statuses except pending], robot: str | None (max 32, ^robot\d+$), detail: str | None (max 500)}`, guard bridge token → 200 task; `NotFound` → 404, `InvalidTransition` → 409
  - Pydantic models live in `warehouse.py`.

- [ ] **Step 1:** Write the tests: `test_stock_lists_12`; `test_dispatch_creates_pick_201`; `test_dispatch_overpick_409`; `test_dispatch_unknown_item_404`; `test_dispatch_bad_qty_422` (0 and 10001); `test_dispatch_forbidden_when_not_local` (monkeypatch `WAREHOUSE_MODE=eb` → 403); `test_event_requires_token` (no header → 401, wrong → 401); `test_event_token_unconfigured_503`; `test_event_flow_completes_and_updates_stock` (via API: dispatch pick of 5 for ITM001 (450) → queued, assigned robot1, active, completed → `/stock` ITM001 445); `test_event_illegal_409`; `test_tasks_filter_by_status`.
- [ ] **Step 2:** Run `pytest tests/api -q`. Expected: FAIL (404s).
- [ ] **Step 3:** Implement the guards and router.
- [ ] **Step 4:** Run `pytest -q`. Expected: all pass.
- [ ] **Step 5:** Commit: `feat(api): warehouse stock, dispatch and bridge event endpoints`.

### Task 5: Persisted POs, decisions → putaway tasks, demo POs

**Files:**
- Create: `backend/store/purchase_orders.py`, `backend/routes/purchase_orders.py`, `backend/data/sample/demo_pos.json`, `tests/store/test_purchase_orders.py`, `tests/api/test_po_api.py`
- Modify: `backend/main.py`: remove `PODecision`, `_po_decisions` and the two `/api/agent3/decisions` handlers (moved); after the pipeline runs in `agent1_analyze`, call `save_pos(conn, result["purchase_orders"], source="llm")`. `frontend/agent3.html` `setPOStatus`: if the response is not ok, revert the card to its previous state and show the response `detail` in the existing status badge (no `console.warn` on the success path).

**Interfaces:**
- Produces, in `store/purchase_orders.py`:
  - `save_pos(conn, pos: list[dict], source: str) -> list[str]`: inserts each PO plus one `po_lines` row (`item_id`, `order_qty`, `unit_price`), stores the original dict as JSON in `payload`, and skips (no error) a PO whose `item_id` isn't in `items` or whose `order_qty` isn't a positive int. Returns the saved po_numbers. A po_number that already exists is ignored (`INSERT OR IGNORE`).
  - `decide(conn, po_number: str, status: Literal["approved","rejected"], create_tasks: bool) -> dict`: returns `{"po_number","status","task_ids": [...]}`. Unknown → `NotFound`. The same decision repeated → idempotent, returns the existing task_ids. Already `approved` and now `rejected`, or already `rejected` and now `approved` → `InvalidTransition`. On approve with `create_tasks`, one `create_putaway(item, qty, source_ref=po_number)` per line, in one transaction.
  - `list_decisions(conn) -> dict[str, str]`: only decided POs
  - `load_demo_pos(conn) -> list[dict]`: reads `demo_pos.json` (fixed po_numbers `PO-DEMO-001..003` for ITM002, ITM005, ITM009; qty 120, 40, 60; same keys as the LLM PO format) and `save_pos(..., source="demo")`. Returns the PO dicts.
- Endpoints:
  - `POST /api/agent3/decisions`: same body `{po_number, status}`. Response keeps `ok, po_number, status` and adds `task_ids`. `create_tasks = (WAREHOUSE_MODE == "local")`. 404 unknown, 409 flip, 400 bad status (existing behaviour).
  - `GET /api/agent3/decisions`: unchanged shape `{"decisions": {...}}`
  - `POST /api/warehouse/demo-pos` (guard local) → `{"purchase_orders": [...]}`. The demo POs show on the agent3 page because they share the pipeline's PO format. The page "Load demo POs" button is added in M7 with the fleet page.

- [ ] **Step 1:** Write the tests: `test_save_pos_skips_unknown_item_and_bad_qty`; `test_approve_creates_one_putaway_per_line` (demo POs → approve PO-DEMO-001 → 1 pending putaway ITM002 qty 120, from `dock`, to `slot:ITM002`, source_ref `PO-DEMO-001`); `test_repeat_approve_idempotent`; `test_flip_decision_409` (API); `test_unknown_po_404` (API); `test_approve_not_local_records_no_tasks` (WAREHOUSE_MODE=eb → 200, `task_ids == []`, decision stored); `test_get_decisions_shape`; `test_analyze_persists_llm_pos` (monkeypatch `backend.main.logistics_graph.invoke` to return one PO for ITM002 → after `POST /api/agent1/analyze` with the sample CSV, the PO exists in the DB with source `llm`; set `GROQ_API_KEY` via monkeypatch of `backend.main.GROQ_KEY`).
- [ ] **Step 2:** Run `pytest -q`. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement the store module, the router, the main.py changes and the agent3.html revert-on-error.
- [ ] **Step 4:** Run `pytest -q`. Expected: all pass. `wc -l backend/main.py` must be < 250.
- [ ] **Step 5:** Commit: `feat: persist POs, approved POs become putaway tasks, demo POs`.

### Task 6: Analyze current warehouse stock (Agent 1)

**Files:**
- Modify: `backend/main.py` (extract `_run_pipeline(csv_text: str, conn) -> dict` used by both endpoints, and add `POST /api/agent1/analyze-stock` with no body), `frontend/agent1.html` (add an "Analyze current warehouse stock" button beside Run Analysis that calls the new endpoint and renders through the same result function)
- Modify: `backend/store/stock.py`: add `stock_as_csv(conn) -> str` (header exactly `item_id,item_name,category,current_stock,reorder_point,max_stock,unit`)
- Create: `tests/api/test_analyze_stock.py`

- [ ] **Step 1:** Write the tests: `test_stock_as_csv_round_trips` (parse with `csv.DictReader` → 12 rows, ITM002 `current_stock == "18"`); `test_analyze_stock_uses_db_numbers` (set ITM001 stock to 7 in the DB, monkeypatch `logistics_graph.invoke` to capture `state["inventory_csv"]`, then assert `"ITM001,Cardboard Boxes (Large),Packaging,7,"` is in it, and the response has keys `agent1, agent2, agent3`); `test_analyze_stock_no_groq_key_500`.
- [ ] **Step 2:** Run `pytest -q`. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `pytest -q`. Expected: all pass. Start `uvicorn backend.main:app` locally, open `/agent1`, and check that both buttons render.
- [ ] **Step 5:** Commit: `feat(agent1): analyze live warehouse stock from SQLite`.

### Task 7: Claude Code tooling

**Files:**
- Create: `CLAUDE.md`, `.claude/settings.json`, `.claude/hooks/hooklib.py`, `.claude/hooks/post_edit_build.py`, `.claude/hooks/stop_tests.py`, `.claude/agents/ros-reviewer.md`, `tests/tooling/test_hooklib.py`

**Interfaces:**
- `hooklib.py` (pure, testable):
  - `ros_package_for(path: str) -> str | None`: the package name for any path under `ros2_ws/src/<pkg>/` (Windows or POSIX separators, absolute or relative), else `None`
  - `to_wsl_path(win_path: str) -> str`: `C:\Users\...\chainly` → `/mnt/c/Users/.../chainly` (spaces preserved; callers quote it)
  - `changed_files(repo: str) -> list[str]`: `git status --porcelain` paths (modified, added, untracked)
  - `colcon_cmd(repo_wsl: str, verb: Literal["build","test"], packages: list[str]) -> list[str]`: argv for `wsl.exe -d Ubuntu -- bash -lc "<script>"`, where the script sources `/opt/ros/jazzy/setup.bash`, `cd`s to the quoted `<repo>/ros2_ws` and runs `colcon <verb> --packages-select <pkgs>` (for `test` also `&& colcon test-result --verbose`)
- `post_edit_build.py`: PostToolUse on `Edit|Write`. Reads the hook JSON from stdin (`tool_input.file_path`). If `ros_package_for` returns a package, run the colcon build (timeout 300 s). On failure, print the last 60 lines to stderr and exit 2 (Claude sees it). Otherwise exit 0. It does nothing for non-ROS paths.
- `stop_tests.py`: Stop hook. If stdin `stop_hook_active` is true, exit 0 (no loop). If `changed_files` touches `backend/` or `tests/`, run `.venv/Scripts/python -m pytest -q -x`. If it touches ROS packages, run colcon test for those packages. Any failure prints a summary to stderr and exits 2 so the turn can't end red.
- `.claude/settings.json`: registers both hooks with commands `python .claude/hooks/post_edit_build.py` and `python .claude/hooks/stop_tests.py` (timeouts 300 and 600).
- `CLAUDE.md` (≤ 120 lines): the repo map (`backend/`, `frontend/`, `ros2_ws/src/*` per spec 5.2, `docs/fleet/`); how to run (uvicorn, `.venv` pytest, the WSL colcon commands, the launch commands added in later milestones); the rules from Global Constraints; the ROS conventions from spec 5.3/5.4 (robots namespaced `/robotN`, logic in ROS-free modules with unit tests, params in YAML, QoS stated explicitly on every pub/sub, transient-local for latched state); "explainable over clever"; "after each milestone update the project notes in `docs/private/` (not in git)".
- `ros-reviewer.md`: a subagent (tools Read, Grep, Glob, Bash) that reviews a diff for: missing or wrong QoS, hardcoded params, blocking calls in callbacks, the executor/callback-group deadlock (a sync service call inside a callback on a single-threaded executor), missing namespacing, logic not unit-tested, and simulated things that aren't labelled. It reports findings ranked, with file:line.
- The skills `ros2-new-node` and `ros2-add-interface` are written in M4 when the first node and interface exist; `run-scenario` in M8 (Claude's call: a skill is written against real code it automates).

- [ ] **Step 1:** Write the tests: `test_ros_package_for` (`C:\x\chainly\ros2_ws\src\fleet_manager\fleet_manager\core.py` → `fleet_manager`; `ros2_ws/src/warehouse_sim/config/layout.yaml` → `warehouse_sim`; `backend/main.py` → None); `test_to_wsl_path_with_spaces` (`C:\Users\Haris\Coding\ALL projects\chainly` → `/mnt/c/Users/Haris/Coding/ALL projects/chainly`); `test_colcon_cmd_quotes_path` (the script contains `cd '/mnt/c/.../ALL projects/chainly/ros2_ws'` and `--packages-select a b`).
- [ ] **Step 2:** Run `pytest tests/tooling -q`. Expected: FAIL.
- [ ] **Step 3:** Implement hooklib, both hook scripts, settings.json, CLAUDE.md and ros-reviewer.md.
- [ ] **Step 4:** Run `pytest -q`. Expected: all pass. Manually: `echo '{"tool_input":{"file_path":"backend/main.py"}}' | python .claude/hooks/post_edit_build.py; echo $?` → `0`. `echo '{"stop_hook_active":false}' | python .claude/hooks/stop_tests.py; echo $?` → `0` with the suite green.
- [ ] **Step 5:** Commit: `chore(claude): CLAUDE.md, colcon/pytest hooks, ros-reviewer subagent`.

### Task 8: Milestone docs

**Files:**
- Modify: the project notes in `docs/private/` (not in git) Part 3 (add "Milestone 1: built": the SQLite schema and why no ORM, the task state machine and why terminal states are final, stock reservation for picks, polling vs push for the bridge, the local-mode/token guards, how the hooks keep Claude honest. Also 4 likely questions with answers, e.g. "what happens if the bridge sends completed twice?"), `README.md` (a short "Warehouse fleet (in progress)" section: env vars `CHAINLY_DB_PATH`, `WAREHOUSE_MODE`, `WAREHOUSE_BRIDGE_TOKEN`; how to run the tests)

- [ ] **Step 1:** Write both. Every claim must match code that exists. No numbers that weren't measured.
- [ ] **Step 2:** Run `pytest -q` one final time. Expected: all pass. Note the test count for the doc.
- [ ] **Step 3:** Commit: `docs: milestone 1 project notes and README`.

## Execution notes

- Git: Harish hasn't said yet whether Claude may commit. Ask once before the first commit. Until then, skip the Commit steps and keep the work in the tree.
- Spec 5.6's `GET /api/warehouse/layout` and item→slot coordinates move to M2, where `layout.yaml` and its JSON export are created.
- Later milestones get their own plans (M2–M8). M2 starts once the apt packages are installed and the 12 GB WSL limit is active.
