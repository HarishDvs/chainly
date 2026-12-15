#!/usr/bin/env bash
# Live demo, ROS side (run inside WSL; scripts/demo.ps1 starts it for you).
# Starts: the warehouse sim + 3 robots + fleet_manager + fleet_monitor, rosbridge (ws://localhost:9090)
# for the /fleet page, and order_bridge (chainly <-> fleet). Ctrl-C stops all of it.
#
# Env: WAREHOUSE_BRIDGE_TOKEN (required, same value as chainly), GUI (false; true opens the Gazebo 3D view),
#      ROBOTS (3), CHAINLY_URL (http://127.0.0.1:8000)
set -u
: "${WAREHOUSE_BRIDGE_TOKEN:?set WAREHOUSE_BRIDGE_TOKEN (same value as chainly)}"
GUI=${GUI:-false}; ROBOTS=${ROBOTS:-3}; CHAINLY_URL=${CHAINLY_URL:-http://127.0.0.1:8000}
WS="$(cd "$(dirname "$0")/../ros2_ws" && pwd)"
LOG_DIR=/tmp/chainly_demo; mkdir -p "$LOG_DIR"

set +u                                           # ROS setup scripts read unset variables
source /opt/ros/jazzy/setup.bash
source "$WS/install/setup.bash"
set -u
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST   # keep DDS discovery off the LAN (mirrored networking)

# Each process gets its own session (setsid), and cleanup stops exactly those sessions.
SESSIONS=()
start() { setsid "$@" & SESSIONS+=("$!"); }
cleanup() {
  echo; echo "Stopping the demo..."
  for sid in "${SESSIONS[@]}"; do pkill -INT -s "$sid" 2>/dev/null; done
  sleep 8
  for sid in "${SESSIONS[@]}"; do pkill -KILL -s "$sid" 2>/dev/null; done
  echo "Stopped."
}
trap cleanup EXIT INT TERM

echo "Starting the warehouse sim with $ROBOTS robots (gui=$GUI). Logs: $LOG_DIR"
start ros2 launch warehouse_bringup warehouse.launch.py robots:="$ROBOTS" gui:="$GUI" > "$LOG_DIR/sim.log" 2>&1
start ros2 launch rosbridge_server rosbridge_websocket_launch.xml > "$LOG_DIR/rosbridge.log" 2>&1
start ros2 run order_bridge order_bridge --ros-args \
  --params-file "$WS/install/order_bridge/share/order_bridge/config/bridge.yaml" \
  -p chainly_url:="$CHAINLY_URL" > "$LOG_DIR/bridge.log" 2>&1

echo "Waiting for the fleet to come up (Nav2 takes ~30-60 s)..."
for _ in $(seq 1 90); do
  if timeout 3 ros2 topic echo /fleet/state --once > /dev/null 2>&1; then break; fi
  sleep 2
done
echo
echo "Ready. Open http://127.0.0.1:8000/fleet"
echo "Leave this window open. Press Ctrl-C here to stop the robots."
wait
