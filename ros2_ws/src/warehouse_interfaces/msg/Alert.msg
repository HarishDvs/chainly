# Published by fleet_monitor on /fleet/alerts when a robot's health changes.
builtin_interfaces/Time stamp
string robot
string kind        # DOWN | RECOVERED | STUCK | UNSTUCK | BATTERY_LOW | BATTERY_CRITICAL | BATTERY_OK
string severity    # INFO | WARN | ERROR
string message
