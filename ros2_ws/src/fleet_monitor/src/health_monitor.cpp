#include "fleet_monitor/health_monitor.hpp"

#include <cmath>
#include <cstdio>
#include <utility>

namespace fleet_monitor
{

HealthMonitor::HealthMonitor(const std::vector<std::string> & robots, HealthConfig cfg)
: cfg_(cfg)
{
  for (const auto & name : robots) {
    robots_[name] = Robot{};
  }
}

void HealthMonitor::reset_anchor(Robot & r, double t)
{
  r.anchor_x = r.x;
  r.anchor_y = r.y;
  r.anchor_t = t;
}

void HealthMonitor::on_odom(const std::string & robot, double t, double x, double y)
{
  auto it = robots_.find(robot);
  if (it == robots_.end()) {return;}
  Robot & r = it->second;
  r.last_odom_t = t;
  r.x = x;
  r.y = y;
  // The stuck window restarts whenever the robot has really moved, or isn't trying to.
  if (!r.navigating || std::hypot(x - r.anchor_x, y - r.anchor_y) >= cfg_.stuck_min_move_m) {
    reset_anchor(r, t);
  }
}

void HealthMonitor::on_battery(const std::string & robot, double pct)
{
  auto it = robots_.find(robot);
  if (it != robots_.end()) {it->second.battery_pct = pct;}
}

void HealthMonitor::on_navigating(const std::string & robot, bool navigating, double t)
{
  auto it = robots_.find(robot);
  if (it == robots_.end()) {return;}
  Robot & r = it->second;
  if (navigating && !r.navigating) {reset_anchor(r, t);}   // a new goal starts a fresh window
  r.navigating = navigating;
}

std::string HealthMonitor::status_of(const Robot & r, double now) const
{
  if (!r.last_odom_t) {
    // Never heard from: give it stale_s from when monitoring started.
    return (start_t_ && now - *start_t_ >= cfg_.stale_s) ? "DOWN" : "OK";
  }
  if (now - *r.last_odom_t > cfg_.stale_s) {return "DOWN";}
  if (r.navigating && now - r.anchor_t >= cfg_.stuck_window_s) {return "STUCK";}
  return "OK";
}

std::string HealthMonitor::battery_level_of(double pct) const
{
  if (pct < 0.0) {return "UNKNOWN";}
  if (pct < cfg_.battery_critical_pct) {return "CRITICAL";}
  if (pct < cfg_.battery_low_pct) {return "LOW";}
  return "OK";
}

namespace
{
AlertEvent status_alert(const std::string & robot, const std::string & from, const std::string & to,
  const HealthConfig & cfg)
{
  char buf[128];
  if (to == "DOWN") {
    std::snprintf(buf, sizeof(buf), "no odometry for more than %.1f s", cfg.stale_s);
    return {robot, "DOWN", "ERROR", buf};
  }
  if (to == "STUCK") {
    std::snprintf(buf, sizeof(buf), "navigating but moved less than %.2f m in %.0f s",
      cfg.stuck_min_move_m, cfg.stuck_window_s);
    return {robot, "STUCK", "WARN", buf};
  }
  if (from == "DOWN") {return {robot, "RECOVERED", "INFO", "odometry is back"};}
  return {robot, "UNSTUCK", "INFO", "moving again or no longer navigating"};
}

AlertEvent battery_alert(const std::string & robot, const std::string & level, double pct)
{
  char buf[64];
  std::snprintf(buf, sizeof(buf), "battery %.1f %% (simulated)", pct);
  if (level == "CRITICAL") {return {robot, "BATTERY_CRITICAL", "ERROR", buf};}
  if (level == "LOW") {return {robot, "BATTERY_LOW", "WARN", buf};}
  return {robot, "BATTERY_OK", "INFO", buf};
}
}  // namespace

std::vector<AlertEvent> HealthMonitor::evaluate(double now)
{
  if (!start_t_) {start_t_ = now;}
  std::vector<AlertEvent> alerts;
  for (auto & [name, r] : robots_) {
    const std::string status = status_of(r, now);
    if (status != r.status) {
      alerts.push_back(status_alert(name, r.status, status, cfg_));
      r.status = status;
    }
    const std::string level = battery_level_of(r.battery_pct);
    if (level != r.battery_level) {
      const bool first_reading_ok = r.battery_level == "UNKNOWN" && level == "OK";
      if (!first_reading_ok && level != "UNKNOWN") {
        alerts.push_back(battery_alert(name, level, r.battery_pct));
      }
      r.battery_level = level;
    }
  }
  return alerts;
}

std::vector<RobotHealthState> HealthMonitor::health(double now) const
{
  std::vector<RobotHealthState> out;
  for (const auto & [name, r] : robots_) {
    const double age = r.last_odom_t ? now - *r.last_odom_t : -1.0;
    out.push_back({name, r.status, age, r.battery_pct, r.battery_level});
  }
  return out;
}

}  // namespace fleet_monitor
