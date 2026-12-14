cmake_minimum_required(VERSION 3.8)
project(fleet_monitor)

if(NOT CMAKE_CXX_STANDARD)
  set(CMAKE_CXX_STANDARD 17)
endif()
if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

find_package(ament_cmake REQUIRED)
find_package(rclcpp REQUIRED)
find_package(nav_msgs REQUIRED)
find_package(sensor_msgs REQUIRED)
find_package(warehouse_interfaces REQUIRED)

# The decision logic: plain C++, no ROS, unit-tested with gtest.
add_library(health_monitor src/health_monitor.cpp)
target_include_directories(health_monitor PUBLIC
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
  $<INSTALL_INTERFACE:include>)

add_executable(fleet_monitor_node src/fleet_monitor_node.cpp)
target_link_libraries(fleet_monitor_node health_monitor)
ament_target_dependencies(fleet_monitor_node rclcpp nav_msgs sensor_msgs warehouse_interfaces)

install(TARGETS health_monitor fleet_monitor_node
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION lib/${PROJECT_NAME})
install(DIRECTORY config launch DESTINATION share/${PROJECT_NAME})

if(BUILD_TESTING)
  find_package(ament_cmake_gtest REQUIRED)
  ament_add_gtest(test_health_monitor test/test_health_monitor.cpp)
  target_link_libraries(test_health_monitor health_monitor)
endif()

ament_package()
