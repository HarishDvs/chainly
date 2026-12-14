# M8: end-to-end run, chainly to robots (3 tasks)

Computed by `backend/store/metrics.py` from chainly's `task_events` (times are when chainly recorded each event; up to ~2 s bridge latency).

| Metric | Value |
|---|---|
| Completed / failed / cancelled | 3 / 0 / 0 |
| Window (first queued -> last finished) | 109.0 s |
| Tasks/hour | 99.1 |
| Task time mean / p95 / max (queued -> completed) | 96.7 / 109.0 / 109.0 s |

| Robot | Utilization (assigned time / window) |
|---|---|
| robot1 | 86% |
| robot2 | 80% |
| robot3 | 100% |


## Setup
- chainly: the real FastAPI app (`uvicorn backend.main:app`) on Windows, scratch DB, `WAREHOUSE_MODE=local`,
  a throwaway bridge token. Tasks created through chainly's API: 3 demo POs loaded, PO-DEMO-001 and
  PO-DEMO-002 approved (2 putaway tasks), one dispatch order for 5 x ITM010 (1 pick task).
- WSL2 with mirrored networking: `warehouse.launch.py robots:=3` (headless Gazebo, Nav2 x3, fleet_manager,
  fleet_monitor) and `order_bridge` polling `http://127.0.0.1:8000`.

## What happened (chainly's own task_events)
- All 3 tasks went pending -> queued -> assigned (robot1/2/3) in the same second the bridge started, active 2 s later.
- Completed at +87 s (robot2), +94 s (robot1), +109 s (robot3).
- Stock moves written by chainly on completion, in the same transaction as the status change:
  ITM002 +120 (putaway), ITM005 +40 (putaway), ITM010 -5 (pick). Final stock 138 / 48 / 135.
- WSL memory: 1808 MB used at the end of the run (8 GB cap), 614 MB after shutdown.

Three tasks is a smoke-sized sample: the tasks/hour figure above is not a throughput claim.
See `m8_scenario_20_tasks.md` for the 20-task run.
