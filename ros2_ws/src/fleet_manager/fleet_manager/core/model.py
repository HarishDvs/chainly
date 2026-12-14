"""Plain data types shared by the fleet core and the ROS node."""
from dataclasses import dataclass
from typing import Literal

INTERNAL_TASK_BASE = 2_000_000_000   # charge/manual tasks: never reported to chainly
REPORTABLE_KINDS = ("putaway", "pick")


@dataclass(frozen=True)
class Pose:
    x: float
    y: float
    yaw: float


@dataclass(frozen=True)
class TaskSpec:
    id: int
    kind: str           # putaway | pick | charge | manual
    item_id: str
    qty: int
    from_loc: str
    to_loc: str

    @property
    def reportable(self) -> bool:
        return self.kind in REPORTABLE_KINDS and self.id < INTERNAL_TASK_BASE


@dataclass(frozen=True)
class Step:
    kind: Literal["NAV", "ACQUIRE", "RELEASE", "DWELL"]
    pose: Pose | None = None
    aisle: str | None = None
    seconds: float = 0.0
    label: str = ""

    def describe(self) -> str:
        if self.kind == "NAV":
            return f"NAV to {self.label} ({self.pose.x:.1f}, {self.pose.y:.1f})"
        if self.kind in ("ACQUIRE", "RELEASE"):
            return f"{self.kind} {self.aisle}"
        return f"DWELL {self.label} {self.seconds:.0f}s"


# Commands the core asks the node to carry out -----------------------------------
@dataclass(frozen=True)
class Navigate:
    robot: str
    pose: Pose
    seq: int            # matches the later on_nav_result; stale results are ignored
    label: str = ""


@dataclass(frozen=True)
class CancelNav:
    robot: str


@dataclass(frozen=True)
class StopRobot:
    robot: str          # publish zero velocity


@dataclass(frozen=True)
class TaskEvent:
    task_id: int
    status: str
    robot: str
    detail: str = ""
