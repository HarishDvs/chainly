#!/usr/bin/env bash
# One-time install of everything the warehouse fleet needs inside WSL (Ubuntu 24.04, ROS 2 Jazzy).
# Run: bash "/mnt/c/Users/Haris/Coding/ALL projects/chainly/scripts/install_ros_deps.sh"
set -e
sudo apt update
sudo apt install -y \
  ros-jazzy-navigation2 ros-jazzy-nav2-bringup ros-jazzy-nav2-minimal-tb3-sim \
  ros-jazzy-turtlebot3-gazebo ros-jazzy-turtlebot3-msgs ros-jazzy-ros-gz \
  ros-jazzy-rosbridge-suite ros-jazzy-slam-toolbox ros-jazzy-xacro \
  ros-jazzy-launch-testing-ament-cmake ros-jazzy-ament-cmake-gtest \
  python3-colcon-common-extensions python3-pytest python3-yaml python3-pil python3-numpy
echo
echo "===== ALL DONE - you can close this window ====="
