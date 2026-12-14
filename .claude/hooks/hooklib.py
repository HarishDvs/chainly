"""
Pure helpers for this repo's Claude Code hooks (tested in tests/tooling).

The ROS 2 workspace builds inside WSL (Ubuntu, ROS 2 Jazzy). Claude Code runs on
Windows, so the hooks shell out through wsl.exe.
"""
import re
import shlex
import subprocess
from typing import Literal

_ROS_PKG = re.compile(r"(?:^|/)ros2_ws/src/([^/]+)/")
APP_PREFIXES = ("backend/", "tests/", "frontend/")


def _norm(path: str) -> str:
    return path.replace("\\", "/")


def ros_package_for(path: str) -> str | None:
    m = _ROS_PKG.search(_norm(path))
    return m.group(1) if m else None


def ros_packages(paths: list[str]) -> list[str]:
    return sorted({p for p in (ros_package_for(x) for x in paths) if p})


def touches_python_app(paths: list[str]) -> bool:
    return any(_norm(p).startswith(APP_PREFIXES) for p in paths)


def to_wsl_path(win_path: str) -> str:
    p = _norm(win_path)
    m = re.match(r"^([A-Za-z]):/?(.*)$", p)
    if not m:
        return p
    return f"/mnt/{m.group(1).lower()}/{m.group(2)}".rstrip("/")


def changed_files(repo: str) -> list[str]:
    out = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=repo, capture_output=True, text=True, check=False,
    ).stdout
    return [line[3:].split(" -> ")[-1].strip('"') for line in out.splitlines() if len(line) > 3]


def colcon_cmd(repo_wsl: str, verb: Literal["build", "test"], packages: list[str]) -> list[str]:
    ws = shlex.quote(f"{repo_wsl}/ros2_ws")
    pkgs = " ".join(shlex.quote(p) for p in packages)
    script = f"source /opt/ros/jazzy/setup.bash && cd {ws} && colcon {verb} --packages-select {pkgs}"
    if verb == "build":
        script += " --symlink-install"
    else:
        script = (f"source /opt/ros/jazzy/setup.bash && cd {ws} && source install/setup.bash && "
                  f"colcon test --packages-select {pkgs} && colcon test-result --verbose")
    return ["wsl.exe", "-d", "Ubuntu", "--", "bash", "-lc", script]
