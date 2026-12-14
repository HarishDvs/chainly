"""
Stop hook: before Claude ends a turn, run the tests for whatever changed.
- backend/, tests/ or frontend/ changed -> pytest
- a ROS package changed             -> colcon test for that package (in WSL)
Any failure exits 2, which sends Claude back to fix it: a turn can't end red.
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hooklib  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
VENV_PY = REPO / ".venv" / "Scripts" / "python.exe"


def _run(argv: list[str], timeout: int, cwd: Path | None = None) -> tuple[bool, str]:
    try:
        p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return False, f"timed out after {timeout} s: {' '.join(argv[:3])}"
    return p.returncode == 0, "\n".join((p.stdout + p.stderr).splitlines()[-40:])


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        payload = {}
    if payload.get("stop_hook_active"):
        return 0  # already sent back once this turn: don't loop
    changed = hooklib.changed_files(str(REPO))
    failures = []
    if hooklib.touches_python_app(changed) and VENV_PY.exists():
        ok, out = _run([str(VENV_PY), "-m", "pytest", "-q", "-x"], 600, cwd=REPO)
        if not ok:
            failures.append(f"pytest failed:\n{out}")
    pkgs = hooklib.ros_packages(changed)
    if pkgs:
        ok, out = _run(hooklib.colcon_cmd(hooklib.to_wsl_path(str(REPO)), "test", pkgs), 900)
        if not ok:
            failures.append(f"colcon test failed for {', '.join(pkgs)}:\n{out}")
    if failures:
        print("\n\n".join(failures), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
