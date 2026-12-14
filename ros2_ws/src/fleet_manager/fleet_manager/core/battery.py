"""
SIMULATED battery. The TurtleBot3 model in Gazebo has no battery, so charge is
modelled here: it drains per metre driven (from odometry) plus a small idle drain,
and refills while the robot sits on a charger. Rates are parameters, tuned so a
demo shows a charging cycle within minutes; they are not real TB3 figures.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class BatteryConfig:
    drain_per_m: float = 0.4
    idle_drain_per_s: float = 0.005
    charge_per_s: float = 1.0


class SimBattery:
    def __init__(self, pct: float, cfg: BatteryConfig) -> None:
        self.pct = pct
        self.cfg = cfg

    def update(self, dist_m: float, dt_s: float, charging: bool) -> float:
        if charging:
            self.pct += self.cfg.charge_per_s * dt_s
        else:
            self.pct -= self.cfg.drain_per_m * dist_m + self.cfg.idle_drain_per_s * dt_s
        self.pct = min(100.0, max(0.0, self.pct))
        return self.pct
