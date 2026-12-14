#!/usr/bin/env bash
# Scripted fleet scenario (run inside WSL): headless sim + fleet + monitor + order_bridge against a
# running chainly, optionally killing one robot's Gazebo bridge mid-run (robot goes DOWN) and
# restarting it later (robot recovers). Ends when chainly has no open tasks, or after TIMEOUT.
#
# Before: start chainly with WAREHOUSE_MODE=local, a scratch CHAINLY_DB_PATH and WAREHOUSE_BRIDGE_TOKEN,
#         seed tasks (scripts/seed_scenario.py). WSL must reach it (WSL mirrored networking).
# After:  python -m backend.store.metrics <db> "<title>" > docs/fleet/metrics/<name>.md
#
# Env: WAREHOUSE_BRIDGE_TOKEN (required), CHAINLY_URL (http://127.0.0.1:8000), ROBOTS (3),
#      KILL_ROBOT (robot2; empty = no failure), KILL_AT (180 s), DOWN_FOR (120 s), TIMEOUT (2400 s), LOG_DIR
set -u
: "${WAREHOUSE_BRIDGE_TOKEN:?set WAREHOUSE_BRIDGE_TOKEN (same value as chainly)}"
CHAINLY_URL=${CHAINLY_URL:-http://127.0.0.1:8000}
ROBOTS=${ROBOTS:-3}; KILL_ROBOT=${KILL_ROBOT-robot2}; KILL_AT=${KILL_AT:-180}
DOWN_FOR=${DOWN_FOR:-120}; TIMEOUT=${TIMEOUT:-2400}
LOG_DIR=${LOG_DIR:-/tmp/fleet_scenario}; mkdir -p "$LOG_DIR"
WS="$(cd "$(dirname "$0")/../ros2_ws" && pwd)"

source /opt/ros/jazzy/setup.bash
source "$WS/install/setup.bash"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST   # keep DDS discovery off the LAN (mirrored networking)

open_tasks() {
  python3 - "$CHAINLY_URL" <<'PY'
import json, sys, urllib.request
ts = json.load(urllib.request.urlopen(sys.argv[1] + "/api/warehouse/tasks", timeout=5))["tasks"]
print(sum(t["status"] not in ("completed", "failed", "cancelled") for t in ts),
      " ".join(f'{t["id"]}:{t["status"]}:{t["robot"] or "-"}' for t in ts))
PY
}

cleanup() {
  kill -INT -"$BPID" -"$LPID" 2>/dev/null; sleep 8
  for p in "gz sim" "ros2 launch" component_container parameter_bridge robot_state_publisher \
           fleet_manager fleet_monitor_node map_server costmap_filter_info lifecycle_manager order_bridge \
           "topic echo /fleet/alerts"; do
    [ -n "$p" ] && pkill -9 -u "$USER" -f "$p"     # never with an empty pattern
  done
}

setsid ros2 launch warehouse_bringup warehouse.launch.py robots:="$ROBOTS" > "$LOG_DIR/launch.log" 2>&1 &
LPID=$!
BPID=$LPID
trap cleanup EXIT
sleep 75                                         # sim + Nav2 + fleet (fleet starts 20 s after the sim)
setsid ros2 run order_bridge order_bridge --ros-args \
  --params-file "$WS/install/order_bridge/share/order_bridge/config/bridge.yaml" \
  -p chainly_url:="$CHAINLY_URL" > "$LOG_DIR/bridge.log" 2>&1 &
BPID=$!
timeout "$TIMEOUT" ros2 topic echo /fleet/alerts warehouse_interfaces/msg/Alert \
  --qos-durability transient_local --qos-reliability reliable > "$LOG_DIR/alerts.txt" 2>&1 &
T0=$(date +%s); KILLED=0; RESTARTED=0
echo "start $(date -u +%FT%TZ)"
while :; do
  sleep 5; NOW=$(( $(date +%s) - T0 ))
  read -r OPEN STATES < <(open_tasks)
  echo "[${NOW}s] open=$OPEN $STATES"
  if [ -n "$KILL_ROBOT" ] && [ $KILLED -eq 0 ] && [ $NOW -ge "$KILL_AT" ]; then
    pgrep -f "parameter_bridge.*__ns:=/$KILL_ROBOT" | xargs -r kill -9
    KILLED=1; echo "KILL $KILL_ROBOT bridge at ${NOW}s ($(date -u +%T))"
  fi
  if [ $KILLED -eq 1 ] && [ $RESTARTED -eq 0 ] && [ $NOW -ge $(( KILL_AT + DOWN_FOR )) ]; then
    setsid ros2 run ros_gz_bridge parameter_bridge --ros-args -r __ns:=/"$KILL_ROBOT" -r __node:=gz_bridge \
      -p "config_file:=$WS/install/warehouse_bringup/share/warehouse_bringup/config/robot_bridge.yaml" \
      -p expand_gz_topic_names:=true -p use_sim_time:=true > "$LOG_DIR/restart_bridge.log" 2>&1 &
    RESTARTED=1; echo "RESTART $KILL_ROBOT bridge at ${NOW}s ($(date -u +%T))"
  fi
  [ "$OPEN" = "0" ] && { echo "all tasks finished at ${NOW}s"; break; }
  [ $NOW -ge "$TIMEOUT" ] && { echo "TIMEOUT with $OPEN open tasks"; break; }
done
free -m | awk 'NR==2{print "wsl_mem_used_MB", $3}'
