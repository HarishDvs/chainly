string name
string state        # IDLE | BUSY | CHARGING | PAUSED | ESTOP | FAULT | DOWN
float32 battery_pct # SIMULATED battery (TurtleBot3 in Gazebo has no battery model)
float64 x
float64 y
float64 yaw
uint32 task_id      # 0 when no task
string step         # human-readable current step, e.g. "NAV to aisle1 west entry"
string aisle_held   # aisle this robot has reserved, or empty
string waiting_for  # aisle it is waiting to enter, or empty
