#include <gtest/gtest.h>

#include <string>
#include <vector>

#include "fleet_monitor/health_monitor.hpp"

using fleet_monitor::AlertEvent;
using fleet_monitor::HealthConfig;
using fleet_monitor::HealthMonitor;

namespace
{
std::string status(const HealthMonitor & m, const std::string & robot, double now)
{
  for (const auto & h : m.health(now)) {
    if (h.robot == robot) {return h.status;}
  }
  return "missing";
}

std::vector<std::string> kinds(const std::vector<AlertEvent> & alerts)
{
  std::vector<std::string> out;
  for (const auto & a : alerts) {out.push_back(a.robot + ":" + a.kind);}
  return out;
}
}  // namespace

TEST(HealthMonitor, FreshOdomIsOk)
{
  HealthMonitor m({"robot1"}, HealthConfig{});
  m.evaluate(0.0);
  m.on_odom("robot1", 0.5, 1.0, 1.0);
  EXPECT_TRUE(m.evaluate(1.0).empty());
  EXPECT_EQ(status(m, "robot1", 1.0), "OK");
}

TEST(HealthMonitor, StaleOdomGoesDownOnceThenRecovers)
{
  HealthMonitor m({"robot1"}, HealthConfig{});
  m.evaluate(0.0);
  m.on_odom("robot1", 1.0, 0.0, 0.0);
  EXPECT_TRUE(m.evaluate(2.9).empty());                       // 1.9 s old: still OK
  EXPECT_EQ(kinds(m.evaluate(3.1)), std::vector<std::string>{"robot1:DOWN"});
  EXPECT_TRUE(m.evaluate(4.0).empty());                       // no repeat
  EXPECT_EQ(status(m, "robot1", 4.0), "DOWN");
  m.on_odom("robot1", 4.5, 0.0, 0.0);
  EXPECT_EQ(kinds(m.evaluate(4.6)), std::vector<std::string>{"robot1:RECOVERED"});
  EXPECT_EQ(status(m, "robot1", 4.6), "OK");
}

TEST(HealthMonitor, NeverHeardFromGoesDownAfterStaleTime)
{
  HealthMonitor m({"robot1", "robot2"}, HealthConfig{});
  m.evaluate(10.0);                                           // monitor starts at t=10
  m.on_odom("robot1", 11.0, 0.0, 0.0);
  m.on_odom("robot1", 12.0, 0.0, 0.0);
  EXPECT_EQ(kinds(m.evaluate(12.1)), std::vector<std::string>{"robot2:DOWN"});
}

TEST(HealthMonitor, StuckOnlyWhileNavigating)
{
  HealthMonitor m({"robot1"}, HealthConfig{});
  m.evaluate(0.0);
  for (double t = 0.0; t <= 20.0; t += 0.5) {                // parked, not navigating
    m.on_odom("robot1", t, 2.0, 2.0);
    EXPECT_TRUE(m.evaluate(t).empty());
  }
  m.on_navigating("robot1", true, 20.0);
  std::vector<std::string> seen;
  for (double t = 20.5; t <= 36.0; t += 0.5) {               // navigating but not moving
    m.on_odom("robot1", t, 2.02, 2.0);
    for (const auto & k : kinds(m.evaluate(t))) {seen.push_back(k);}
  }
  EXPECT_EQ(seen, std::vector<std::string>{"robot1:STUCK"});
  m.on_navigating("robot1", false, 36.5);
  EXPECT_EQ(kinds(m.evaluate(36.5)), std::vector<std::string>{"robot1:UNSTUCK"});
}

TEST(HealthMonitor, MovingRobotIsNotStuck)
{
  HealthMonitor m({"robot1"}, HealthConfig{});
  m.evaluate(0.0);
  m.on_navigating("robot1", true, 0.0);
  for (double t = 0.0; t <= 60.0; t += 0.5) {
    m.on_odom("robot1", t, 0.05 * t, 0.0);                    // 5 cm/s: slow but moving
    EXPECT_TRUE(m.evaluate(t).empty()) << "t=" << t;
  }
}

TEST(HealthMonitor, BatteryLevelsAlertOnChangeOnly)
{
  HealthMonitor m({"robot1"}, HealthConfig{});
  m.evaluate(0.0);
  m.on_odom("robot1", 0.0, 0.0, 0.0);
  m.on_battery("robot1", 80.0);
  EXPECT_TRUE(m.evaluate(0.1).empty());                       // UNKNOWN -> OK is not an alert
  m.on_battery("robot1", 24.0);
  m.on_odom("robot1", 0.2, 0.0, 0.0);
  EXPECT_EQ(kinds(m.evaluate(0.3)), std::vector<std::string>{"robot1:BATTERY_LOW"});
  m.on_battery("robot1", 23.0);
  EXPECT_TRUE(m.evaluate(0.4).empty());
  m.on_battery("robot1", 9.0);
  auto alerts = m.evaluate(0.5);
  ASSERT_EQ(kinds(alerts), std::vector<std::string>{"robot1:BATTERY_CRITICAL"});
  EXPECT_EQ(alerts[0].severity, "ERROR");
  m.on_battery("robot1", 95.0);
  EXPECT_EQ(kinds(m.evaluate(0.6)), std::vector<std::string>{"robot1:BATTERY_OK"});
}

TEST(HealthMonitor, UnknownRobotInputsAreIgnored)
{
  HealthMonitor m({"robot1"}, HealthConfig{});
  m.on_odom("robot9", 0.0, 0.0, 0.0);
  m.on_battery("robot9", 5.0);
  m.on_navigating("robot9", true, 0.0);
  EXPECT_EQ(m.health(0.0).size(), 1u);
}
