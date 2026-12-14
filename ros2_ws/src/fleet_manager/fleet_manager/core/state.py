"""Configuration and per-robot runtime state for FleetCore."""
from dataclasses import dataclass, field

from .battery import BatteryConfig, SimBattery
from .model import Pose, Step, TaskSpec


@dataclass(frozen=True)
class FleetConfig:
    dwell_s: float = 3.0              # simulated load/unload time at pickup and dropoff
    low_battery_pct: float = 30.0     # below this: no new tasks, go charge
    charge_until_pct: float = 90.0
    start_battery_pct: float = 100.0
    fault_cooldown_s: float = 60.0    # a robot whose navigation failed rests this long
    nav_retries: int = 1              # re-send a failed NAV this many times before giving up
    nav_speed: float = 0.2            # m/s, for the "stuck" time limit
    nav_slack_s: float = 20.0         # stuck limit = 3 * dist / nav_speed + slack
    drain_per_m: float = 0.4          # SIMULATED battery
    idle_drain_per_s: float = 0.005
    charge_per_s: float = 1.0
    park_after_s: float = 0.0         # >0: an idle robot drives home after this long (off: see fleet.yaml)

    def battery(self) -> BatteryConfig:
        return BatteryConfig(self.drain_per_m, self.idle_drain_per_s, self.charge_per_s)


@dataclass
class RobotRuntime:
    name: str
    battery: SimBattery
    pose: Pose = Pose(0.0, 0.0, 0.0)
    mode: str = "IDLE"                # IDLE | BUSY | CHARGING | FAULT | DOWN
    paused: bool = False
    task: TaskSpec | None = None
    steps: list[Step] = field(default_factory=list)
    idx: int = 0
    step_started: float | None = None
    nav_seq: int = 0
    nav_inflight: bool = False
    nav_limit_s: float = 0.0
    retries: int = 0
    fault_until: float = 0.0
    waiting_for: str = ""
    charger: str | None = None
    sent_active: bool = False
    idle_since: float = 0.0
    park_failed: bool = False         # don't retry parking until it has worked again

    @property
    def step(self) -> Step | None:
        return self.steps[self.idx] if self.task and self.idx < len(self.steps) else None

    def clear_task(self) -> None:
        self.task, self.steps, self.idx = None, [], 0
        self.step_started, self.nav_inflight, self.retries = None, False, 0
        self.waiting_for, self.sent_active = "", False
