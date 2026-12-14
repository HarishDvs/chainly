"""
Warehouse layout model: loaded from config/layout.yaml, the single source of truth
for the Gazebo world, the Nav2 map, the fleet manager and the control page.

Pure Python (no ROS imports), so it can be unit-tested and reused anywhere.
"""
from dataclasses import dataclass
from pathlib import Path

import yaml

CLEARANCE = 0.3  # a location must be at least this far (m) from any obstacle


class LayoutError(ValueError):
    pass


@dataclass(frozen=True)
class Rect:
    name: str
    x0: float
    y0: float
    x1: float
    y1: float

    def contains(self, x: float, y: float) -> bool:
        return self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1

    def distance(self, x: float, y: float) -> float:
        dx = max(self.x0 - x, 0.0, x - self.x1)
        dy = max(self.y0 - y, 0.0, y - self.y1)
        return (dx * dx + dy * dy) ** 0.5


@dataclass(frozen=True)
class Pose2D:
    x: float
    y: float
    yaw: float


@dataclass(frozen=True)
class Aisle:
    rect: Rect
    west: tuple[float, float]
    east: tuple[float, float]


@dataclass
class Layout:
    width: float
    height: float
    wall_thickness: float
    wall_height: float
    shelf_height: float
    shelves: list[Rect]
    aisles: dict[str, Aisle]
    locations: dict[str, Pose2D]
    markings: dict[str, tuple]
    stations: dict[str, tuple[float, float]]    # station location id -> exit point

    def walls(self) -> list[Rect]:
        t, w, h = self.wall_thickness, self.width, self.height
        return [
            Rect("south", 0.0, 0.0, w, t),
            Rect("north", 0.0, h - t, w, h),
            Rect("west", 0.0, 0.0, t, h),
            Rect("east", w - t, 0.0, w, h),
        ]

    def obstacles(self) -> list[Rect]:
        return self.walls() + self.shelves

    def aisle_of(self, location_id: str) -> str | None:
        loc = self.locations.get(location_id)
        if loc is None:
            return None
        for name, aisle in self.aisles.items():
            if aisle.rect.contains(loc.x, loc.y):
                return name
        return None

    def validate(self) -> None:
        points = {k: (p.x, p.y) for k, p in self.locations.items()}
        for name, aisle in self.aisles.items():
            points[f"{name}.west"] = aisle.west
            points[f"{name}.east"] = aisle.east
        for name, exit_xy in self.stations.items():
            if name not in self.locations:
                raise LayoutError(f"station {name} is not a location")
            points[f"{name}.exit"] = exit_xy
        for key, (x, y) in points.items():
            if not (0.0 < x < self.width and 0.0 < y < self.height):
                raise LayoutError(f"{key} at ({x}, {y}) is outside the floor")
            for ob in self.obstacles():
                if ob.distance(x, y) < CLEARANCE:
                    raise LayoutError(f"{key} at ({x}, {y}) is within {CLEARANCE} m of {ob.name}")


def _rect(name: str, v: list) -> Rect:
    return Rect(name, float(v[0]), float(v[1]), float(v[2]), float(v[3]))


def parse(raw: dict) -> Layout:
    locations = {k: Pose2D(*map(float, v)) for k, v in raw["locations"].items()}
    aisles = {}
    for name, a in raw["aisles"].items():
        rect = _rect(name, a["rect"])
        aisles[name] = Aisle(rect, tuple(map(float, a["west"])), tuple(map(float, a["east"])))
        yc = (rect.y0 + rect.y1) / 2
        for x, item in zip(raw["slot_x"], raw["slots"].get(name, [])):
            locations[f"slot:{item}"] = Pose2D(float(x), round(yc, 4), float(raw["slot_yaw"]))
    return Layout(
        width=float(raw["floor"]["width"]),
        height=float(raw["floor"]["height"]),
        wall_thickness=float(raw["wall_thickness"]),
        wall_height=float(raw["wall_height"]),
        shelf_height=float(raw["shelf_height"]),
        shelves=[_rect(f"shelf_{k}", v) for k, v in raw["shelves"].items()],
        aisles=aisles,
        locations=locations,
        markings={k: tuple(v) for k, v in raw.get("markings", {}).items()},
        stations={k: (float(v[0]), float(v[1])) for k, v in raw.get("stations", {}).items()},
    )


def load(path: str | Path) -> Layout:
    return parse(yaml.safe_load(Path(path).read_text()))
