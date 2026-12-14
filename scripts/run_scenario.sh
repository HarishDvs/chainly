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

set +u                                           # ROS setup scripts read unset variables
source /opt/ros/jazzy/setup.bash
source "$WS/install/setup.bash"
set -u
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST   # keep DDS discovery off the LAN (mirrored networking)

open_tasks() {
  python3 - "$CHAINLY_URL" <<'PY'
import json, sys, urllib.request
ts = json.load(urllib.request.urlopen(sys.argv[1] + "/api/warehouse/tasks", timeout=5))["tasks"]
print(sum(t["status"] not in ("completed", "failed", "cancelled") for t in ts),
      " ".join(f'{t["id"]}:{t["status"]}:{t["robot"] or "-"}' for t in ts))
PY
}

# Everything this script starts runs under setsid, so each has its own session id (= its PID).
# Cleanup stops exactly those sessions, never processes matched by name.
SESSIONS=()
start() { setsid "$@" & SESSIONS+=("$!"); }
cleanup() {
  for sid in "${SESSIONS[@]}"; do pkill -INT -s "$sid" 2>/dev/null; done
  sleep 10
  for sid in "${SESSIONS[@]}"; do pkill -9 -s "$sid" 2>/dev/null; done
  sleep 1
  for sid in "${SESSIONS[@]}"; do pgrep -s "$sid" >/dev/null && echo "WARNING: session $sid still has processes"; done
}

trap cleanup EXIT
start ros2 launch warehouse_bringup warehouse.launch.py robots:="$ROBOTS" > "$LOG_DIR/launch.log" 2>&1
sleep 75                                         # sim + Nav2 + fleet (fleet starts 20 s after the sim)
start ros2 run order_bridge order_bridge --ros-args \
  --params-file "$WS/install/order_bridge/share/order_bridge/config/bridge.yaml" \
  -p chainly_url:="$CHAINLY_URL" > "$LOG_DIR/bridge.log" 2>&1
start timeout "$TIMEOUT" ros2 topic echo /fleet/alerts warehouse_interfaces/msg/Alert \
  --qos-durability transient_local --qos-reliability reliable > "$LOG_DIR/alerts.txt" 2>&1
T0=$(date +%s); KILLED=0; RESTARTED=0
echo "start $(date -u +%FT%TZ)"
while :; do
  sleep 5; NOW=$(( $(date +%s) - T0 ))
  read -r OPEN STATES < <(open_tasks)
  echo "[${NOW}s] open=$OPEN $STATES"
  if [ -n "$KILL_ROBOT" ] && [ $KILLED -eq 0 ] && [ $NOW -ge "$KILL_AT" ]; then
    pkill -9 -s "${SESSIONS[0]}" -f "parameter_bridge.*__ns:=/$KILL_ROBOT"   # only inside our launch
    # Gazebo's diff-drive keeps the last velocity forever, so a robot cut off from ROS would drive
    # on blind. A real robot's comms watchdog stops it: emulate that with a zero command in Gazebo.
    for _ in 1 2 3; do gz topic -t "/$KILL_ROBOT/cmd_vel" -m gz.msgs.Twist -p 'linear: {x: 0}' ; sleep 0.3; done
    KILLED=1; echo "KILL $KILL_ROBOT bridge at ${NOW}s ($(date -u +%T))"
  fi
  if [ $KILLED -eq 1 ] && [ $RESTARTED -eq 0 ] && [ $NOW -ge $(( KILL_AT + DOWN_FOR )) ]; then
    start ros2 run ros_gz_bridge parameter_bridge --ros-args -r __ns:=/"$KILL_ROBOT" -r __node:=gz_bridge \
      -p "config_file:=$WS/install/warehouse_bringup/share/warehouse_bringup/config/robot_bridge.yaml" \
      -p expand_gz_topic_names:=true -p use_sim_time:=true > "$LOG_DIR/restart_bridge.log" 2>&1
    RESTARTED=1; echo "RESTART $KILL_ROBOT bridge at ${NOW}s ($(date -u +%T))"
  fi
  [ "$OPEN" = "0" ] && { echo "all tasks finished at ${NOW}s"; break; }
  [ $NOW -ge "$TIMEOUT" ] && { echo "TIMEOUT with $OPEN open tasks"; break; }
done
free -m | awk 'NR==2{print "wsl_mem_used_MB", $3}'
