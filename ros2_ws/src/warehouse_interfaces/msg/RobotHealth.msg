# Published by fleet_monitor for each robot at 1 Hz on /fleet/health.
builtin_interfaces/Time stamp
string robot
string status          # OK | DOWN (no odometry for stale_s) | STUCK (navigating, barely moved)
float32 odom_age_s     # seconds since the last odometry message; -1 if never received
float32 battery_pct    # SIMULATED battery, as published by fleet_manager
string battery_level   # OK | LOW | CRITICAL | UNKNOWN
