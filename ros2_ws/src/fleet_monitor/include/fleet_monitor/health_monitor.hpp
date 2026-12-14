// HealthMonitor: per-robot health decisions, with no ROS in it.
//
// Inputs are plain calls with explicit times (seconds), so tests drive it with a fake clock.
// The node feeds it odometry, the SIMULATED battery and whether each robot is navigating,
// and publishes what evaluate()/health() return.
#pragma once

#include <map>
#include <optional>
#include <string>
#include <vector>

namespace fleet_monitor
{

struct HealthConfig
{
  double stale_s = 2.0;             // no odometry for this long -> DOWN
  double stuck_window_s = 15.0;     // navigating and moved less than stuck_min_move_m in this long -> STUCK
  double stuck_min_move_m = 0.1;
  double battery_low_pct = 25.0;
  double battery_critical_pct = 10.0;
};

struct RobotHealthState
{
  std::string robot;
  std::string status;          // OK | DOWN | STUCK
  double odom_age_s;           // -1 if never received
  double battery_pct;          // -1 if unknown
  std::string battery_level;   // OK | LOW | CRITICAL | UNKNOWN
};

struct AlertEvent
{
  std::string robot;
  std::string kind;      // DOWN | RECOVERED | STUCK | UNSTUCK | BATTERY_LOW | BATTERY_CRITICAL | BATTERY_OK
  std::string severity;  // INFO | WARN | ERROR
  std::string message;
};

class HealthMonitor
{
public:
  HealthMonitor(const std::vector<std::string> & robots, HealthConfig cfg);

  void on_odom(const std::string & robot, double t, double x, double y);
  void on_battery(const std::string & robot, double pct);
  void on_navigating(const std::string & robot, bool navigating, double t);

  // Re-evaluates every robot; returns one alert per *change* (never repeats).
  std::vector<AlertEvent> evaluate(double now);
  std::vector<RobotHealthState> health(double now) const;

private:
  struct Robot
  {
    std::optional<double> last_odom_t;
    double x = 0.0, y = 0.0;
    double anchor_x = 0.0, anchor_y = 0.0, anchor_t = 0.0;   // where the stuck window started
    bool navigating = false;
    double battery_pct = -1.0;
    std::string status = "OK";
    std::string battery_level = "UNKNOWN";
  };

  std::string status_of(const Robot & r, double now) const;
  std::string battery_level_of(double pct) const;
  void reset_anchor(Robot & r, double t);

  HealthConfig cfg_;
  std::map<std::string, Robot> robots_;
  std::optional<double> start_t_;   // first evaluate(): robots never heard from are DOWN after stale_s
};

}  // namespace fleet_monitor
