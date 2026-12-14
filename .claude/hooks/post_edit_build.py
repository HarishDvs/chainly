"""
PostToolUse hook (Edit|Write): after Claude edits a file in a ROS package,
colcon-build that package in WSL. A failed build exits 2 so Claude sees the
compiler errors immediately instead of discovering them later.
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hooklib  # noqa: E402

REPO = Path(__file__).resolve().parents[2]


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    path = (payload.get("tool_input") or {}).get("file_path") or ""
    pkg = hooklib.ros_package_for(path)
    if not pkg:
        return 0
    argv = hooklib.colcon_cmd(hooklib.to_wsl_path(str(REPO)), "build", [pkg])
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=300,
                              encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        print(f"colcon build {pkg} timed out after 300 s", file=sys.stderr)
        return 2
    if proc.returncode != 0:
        tail = "\n".join((proc.stdout + proc.stderr).splitlines()[-60:])
        print(f"colcon build failed for {pkg}:\n{tail}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
