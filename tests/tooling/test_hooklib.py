import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / ".claude" / "hooks"))

import hooklib  # noqa: E402


def test_ros_package_for():
    assert hooklib.ros_package_for(r"C:\x\chainly\ros2_ws\src\fleet_manager\fleet_manager\core.py") == "fleet_manager"
    assert hooklib.ros_package_for("ros2_ws/src/warehouse_sim/config/layout.yaml") == "warehouse_sim"
    assert hooklib.ros_package_for("backend/main.py") is None
    assert hooklib.ros_package_for("ros2_ws/README.md") is None


def test_to_wsl_path_with_spaces():
    assert hooklib.to_wsl_path(r"C:\Users\Haris\Coding\ALL projects\chainly") == \
        "/mnt/c/Users/Haris/Coding/ALL projects/chainly"
    assert hooklib.to_wsl_path("D:/data") == "/mnt/d/data"


def test_colcon_cmd_quotes_path():
    argv = hooklib.colcon_cmd("/mnt/c/Users/Haris/Coding/ALL projects/chainly", "build", ["a", "b"])
    assert argv[:5] == ["wsl.exe", "-d", "Ubuntu", "--", "bash"]
    script = argv[-1]
    assert "source /opt/ros/jazzy/setup.bash" in script
    assert "cd '/mnt/c/Users/Haris/Coding/ALL projects/chainly/ros2_ws'" in script
    assert "colcon build --packages-select a b" in script


def test_colcon_test_cmd_reports_results():
    script = hooklib.colcon_cmd("/mnt/c/repo", "test", ["a"])[-1]
    assert "colcon test --packages-select a" in script
    assert "colcon test-result --verbose" in script


def test_packages_and_backend_from_changes():
    changed = ["backend/main.py", "ros2_ws/src/fleet_manager/x.py", "ros2_ws/src/fleet_manager/y.py",
               "ros2_ws/src/fleet_monitor/src/m.cpp", "docs/x.md"]
    assert hooklib.ros_packages(changed) == ["fleet_manager", "fleet_monitor"]
    assert hooklib.touches_python_app(changed) is True
    assert hooklib.touches_python_app(["docs/x.md"]) is False
