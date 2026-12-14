"""
Task -> robot assignment: greedy nearest idle robot (straight-line distance to the
pickup). Simple and explainable; its known weakness is that taking the nearest robot
now can leave a worse match for the next task. Batch assignment (Hungarian
algorithm over a cost matrix) is the documented next step.
"""
import math


def choose_robot(target_xy: tuple[float, float], candidates: list[tuple[str, tuple[float, float]]]) -> str | None:
    if not candidates:
        return None
    return min(candidates, key=lambda c: (math.hypot(c[1][0] - target_xy[0], c[1][1] - target_xy[1]), c[0]))[0]
