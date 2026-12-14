// fleet_monitor_node: ROS wiring around fleet_monitor::HealthMonitor.
//
// Threading: a single-threaded executor is enough. Every callback only copies a few numbers
// into the monitor (microseconds) and nothing here calls a service or action, so no callback
// can block another. A MultiThreadedExecutor with callback groups would only add locking
// around the monitor for no benefit at these rates (odom ~20-50 Hz x 3 robots).
#include <chrono>
#include <functional>
#include <memory>
#include <string>
#include <vector>

#include "fleet_monitor/health_monitor.hpp"
#include "nav_msgs/msg/odometry.hpp"
#include "rclcpp/rclcpp.hpp"
#include "sensor_msgs/msg/battery_state.hpp"
#include "warehouse_interfaces/msg/alert.hpp"
#include "warehouse_interfaces/msg/fleet_state.hpp"
#include "warehouse_interfaces/msg/robot_health.hpp"

using warehouse_interfaces::msg::Alert;
using warehouse_interfaces::msg::FleetState;
using warehouse_interfaces::msg::RobotHealth;

class FleetMonitorNode : public rclcpp::Node
{
public:
  FleetMonitorNode()
  : Node("fleet_monitor")
  {
    const auto robots = declare_parameter<std::vector<std::string>>(
      "robots", {"robot1", "robot2", "robot3"});
    fleet_monitor::HealthConfig cfg;
    cfg.stale_s = declare_parameter("stale_s", cfg.stale_s);
    cfg.stuck_window_s = declare_parameter("stuck_window_s", cfg.stuck_window_s);
    cfg.stuck_min_move_m = declare_parameter("stuck_min_move_m", cfg.stuck_min_move_m);
    cfg.battery_low_pct = declare_parameter("battery_low_pct", cfg.battery_low_pct);
    cfg.battery_critical_pct = declare_parameter("battery_critical_pct", cfg.battery_critical_pct);
    const double evaluate_hz = declare_parameter("evaluate_hz", 4.0);
    const double health_hz = declare_parameter("health_hz", 1.0);
    monitor_ = std::make_unique<fleet_monitor::HealthMonitor>(robots, cfg);

    // QoS, stated explicitly:
    //  - odom: sensor-data profile (best effort, keep last 5); compatible with any publisher.
    //  - battery_state: reliable, keep last 10 (fleet_manager publishes reliable).
    //  - /fleet/state: reliable + transient-local depth 1 (latched snapshot).
    //  - /fleet/health: reliable + transient-local, depth = robots, so a late UI gets each robot's last.
    //  - /fleet/alerts: reliable + transient-local depth 50, so a late UI sees recent alerts.
    const auto latched = rclcpp::QoS(rclcpp::KeepLast(1)).reliable().transient_local();
    for (const auto & robot : robots) {
      odom_subs_.push_back(create_subscription<nav_msgs::msg::Odometry>(
          "/" + robot + "/odom", rclcpp::SensorDataQoS(),
          [this, robot](const nav_msgs::msg::Odometry & msg) {
            monitor_->on_odom(robot, now_s(), msg.pose.pose.position.x, msg.pose.pose.position.y);
          }));
      battery_subs_.push_back(create_subscription<sensor_msgs::msg::BatteryState>(
          "/" + robot + "/battery_state", rclcpp::QoS(10).reliable(),
          [this, robot](const sensor_msgs::msg::BatteryState & msg) {
            monitor_->on_battery(robot, msg.percentage * 100.0);
          }));
    }
    state_sub_ = create_subscription<FleetState>(
      "/fleet/state", latched, [this](const FleetState & msg) {
        for (const auto & r : msg.robots) {
          const bool navigating = r.state == "BUSY" && r.step.rfind("NAV", 0) == 0;
          monitor_->on_navigating(r.name, navigating, now_s());
        }
      });
    health_pub_ = create_publisher<RobotHealth>(
      "/fleet/health", rclcpp::QoS(rclcpp::KeepLast(robots.size())).reliable().transient_local());
    alert_pub_ = create_publisher<Alert>(
      "/fleet/alerts", rclcpp::QoS(rclcpp::KeepLast(50)).reliable().transient_local());

    using std::chrono::duration;
    evaluate_timer_ = create_wall_timer(
      duration<double>(1.0 / evaluate_hz), std::bind(&FleetMonitorNode::evaluate, this));
    health_timer_ = create_wall_timer(
      duration<double>(1.0 / health_hz), std::bind(&FleetMonitorNode::publish_health, this));
    RCLCPP_INFO(get_logger(), "fleet monitor up: %zu robots, stale after %.1f s", robots.size(),
      cfg.stale_s);
  }

private:
  double now_s() {return now().seconds();}   // sim time when use_sim_time is set

  void evaluate()
  {
    for (const auto & a : monitor_->evaluate(now_s())) {
      Alert msg;
      msg.stamp = now();
      msg.robot = a.robot;
      msg.kind = a.kind;
      msg.severity = a.severity;
      msg.message = a.message;
      alert_pub_->publish(msg);
      if (a.severity == "ERROR") {
        RCLCPP_ERROR(get_logger(), "%s %s: %s", a.robot.c_str(), a.kind.c_str(), a.message.c_str());
      } else {
        RCLCPP_WARN(get_logger(), "%s %s: %s", a.robot.c_str(), a.kind.c_str(), a.message.c_str());
      }
    }
  }

  void publish_health()
  {
    const double t = now_s();
    for (const auto & h : monitor_->health(t)) {
      RobotHealth msg;
      msg.stamp = now();
      msg.robot = h.robot;
      msg.status = h.status;
      msg.odom_age_s = static_cast<float>(h.odom_age_s);
      msg.battery_pct = static_cast<float>(h.battery_pct);
      msg.battery_level = h.battery_level;
      health_pub_->publish(msg);
    }
  }

  std::unique_ptr<fleet_monitor::HealthMonitor> monitor_;
  std::vector<rclcpp::Subscription<nav_msgs::msg::Odometry>::SharedPtr> odom_subs_;
  std::vector<rclcpp::Subscription<sensor_msgs::msg::BatteryState>::SharedPtr> battery_subs_;
  rclcpp::Subscription<FleetState>::SharedPtr state_sub_;
  rclcpp::Publisher<RobotHealth>::SharedPtr health_pub_;
  rclcpp::Publisher<Alert>::SharedPtr alert_pub_;
  rclcpp::TimerBase::SharedPtr evaluate_timer_, health_timer_;
};

int main(int argc, char ** argv)
{
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<FleetMonitorNode>());
  rclcpp::shutdown();
  return 0;
}
