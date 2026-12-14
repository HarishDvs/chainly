cmake_minimum_required(VERSION 3.8)
project(warehouse_interfaces)

find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(builtin_interfaces REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/Task.msg"
  "msg/RobotState.msg"
  "msg/FleetState.msg"
  "msg/TaskEvent.msg"
  "msg/RobotHealth.msg"
  "msg/Alert.msg"
  "srv/SubmitTask.srv"
  "srv/CancelTask.srv"
  "srv/SetEStop.srv"
  "srv/PauseRobot.srv"
  "srv/SendGoal.srv"
  DEPENDENCIES builtin_interfaces
)

ament_export_dependencies(rosidl_default_runtime)
ament_package()
