"""
launch_testing smoke test: headless sim with 1 robot + fleet_manager + fleet_monitor,
then one pick task through the fleet; passes if fleet_scenario exits 0 (task completed,
never more than one robot in an aisle).

Run on demand, not by `colcon test` (it starts Gazebo and Nav2: ~1-2 GB RAM, ~3 min).
The file name deliberately matches neither test_*.py nor *_test.py, so pytest doesn't collect it:
    launch_test src/warehouse_bringup/test/launch_smoke.py
"""
import os
import unittest

import launch
import launch_testing
import launch_testing.actions
import launch_testing.asserts
import pytest
from ament_index_python.packages import get_package_share_directory
from launch.actions import IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node

SCENARIO_DELAY_S = 45.0       # warehouse.launch starts the fleet 20 s after the sim; Nav2 needs a bit more
SCENARIO_TIMEOUT_S = 300.0

scenario = Node(
    package="fleet_manager", executable="fleet_scenario", output="screen",
    arguments=["--tasks", "pick:ITM003", "--timeout", str(SCENARIO_TIMEOUT_S)],
)


@pytest.mark.launch_test
def generate_test_description():
    warehouse = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(
            get_package_share_directory("warehouse_bringup"), "launch", "warehouse.launch.py")),
        launch_arguments={"robots": "1"}.items(),
    )
    return launch.LaunchDescription([
        warehouse,
        TimerAction(period=SCENARIO_DELAY_S, actions=[scenario]),
        launch_testing.actions.ReadyToTest(),
    ])


class TestOneTask(unittest.TestCase):
    def test_scenario_finishes(self, proc_info):
        proc_info.assertWaitForShutdown(process=scenario, timeout=SCENARIO_DELAY_S + SCENARIO_TIMEOUT_S + 30)


@launch_testing.post_shutdown_test()
class TestResult(unittest.TestCase):
    def test_scenario_exit_code(self, proc_info):
        launch_testing.asserts.assertExitCodes(proc_info, process=scenario)
