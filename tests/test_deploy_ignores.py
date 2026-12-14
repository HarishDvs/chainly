from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_ebignore_keeps_local_db_and_ros_out_of_deploy():
    # When .ebignore exists, `eb deploy` ignores .gitignore entirely.
    lines = {line.strip() for line in (ROOT / ".ebignore").read_text().splitlines()}
    assert {"*.db", "ros2_ws/", ".claude/", "tests/"} <= lines
