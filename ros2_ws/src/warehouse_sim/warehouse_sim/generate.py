"""
Generate the Gazebo world, the Nav2 map and layout.json from config/layout.yaml.

    python3 -m warehouse_sim.generate            # writes into this package's source tree
                                                 # and backend/data/layout.json in the repo

The outputs are committed; test_generate checks they match the layout.
"""
import argparse
import io
import json
from pathlib import Path

from PIL import Image

from .layout import Layout, Rect, load

PKG_DIR = Path(__file__).resolve().parent.parent
RESOLUTION = 0.05

WORLD_HEADER = """<?xml version="1.0"?>
<!-- GENERATED from config/layout.yaml by warehouse_sim.generate: do not edit by hand -->
<sdf version="1.6">
  <world name="warehouse">
    <physics name="3ms" type="ode">
      <max_step_size>0.003</max_step_size>
      <real_time_factor>1</real_time_factor>
    </physics>
    <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/>
    <plugin filename="gz-sim-user-commands-system" name="gz::sim::systems::UserCommands"/>
    <plugin filename="gz-sim-scene-broadcaster-system" name="gz::sim::systems::SceneBroadcaster"/>
    <plugin filename="gz-sim-sensors-system" name="gz::sim::systems::Sensors">
      <render_engine>ogre2</render_engine>
    </plugin>
    <plugin filename="gz-sim-imu-system" name="gz::sim::systems::Imu"/>
    <scene><shadows>0</shadows><ambient>0.6 0.6 0.6 1</ambient></scene>
    <light name="sun" type="directional">
      <cast_shadows>0</cast_shadows>
      <pose>0 0 10 0 0 0</pose>
      <diffuse>0.9 0.9 0.9 1</diffuse>
      <specular>0.2 0.2 0.2 1</specular>
      <direction>-0.4 0.2 -0.9</direction>
    </light>
    <model name="ground_plane">
      <static>1</static>
      <link name="link">
        <collision name="collision"><geometry><plane><normal>0 0 1</normal><size>100 100</size></plane></geometry></collision>
        <visual name="visual"><geometry><plane><normal>0 0 1</normal><size>100 100</size></plane></geometry>
          <material><ambient>0.75 0.75 0.72 1</ambient><diffuse>0.75 0.75 0.72 1</diffuse></material>
        </visual>
      </link>
    </model>
"""


def _f(v: float) -> str:
    return f"{v:.3f}"


def _box_model(name: str, r: Rect, height: float, rgb: tuple, collide: bool = True) -> str:
    cx, cy = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2
    sx, sy = r.x1 - r.x0, r.y1 - r.y0
    size = f"{_f(sx)} {_f(sy)} {_f(height)}"
    color = " ".join(_f(c) for c in rgb) + " 1"
    collision = (f"        <collision name='collision'><geometry><box><size>{size}</size></box></geometry></collision>\n"
                 if collide else "")
    return (
        f"    <model name='{name}'>\n"
        f"      <static>1</static>\n"
        f"      <pose>{_f(cx)} {_f(cy)} {_f(height / 2)} 0 0 0</pose>\n"
        f"      <link name='link'>\n"
        f"{collision}"
        f"        <visual name='visual'><geometry><box><size>{size}</size></box></geometry>\n"
        f"          <material><ambient>{color}</ambient><diffuse>{color}</diffuse></material>\n"
        f"        </visual>\n"
        f"      </link>\n"
        f"    </model>\n"
    )


def world_sdf(layout: Layout) -> str:
    parts = [WORLD_HEADER]
    for wall in layout.walls():
        parts.append(_box_model(f"wall_{wall.name}", wall, layout.wall_height, (0.55, 0.55, 0.6)))
    for shelf in layout.shelves:
        parts.append(_box_model(shelf.name, shelf, layout.shelf_height, (0.85, 0.45, 0.1)))
    for name, (x0, y0, x1, y1, r, g, b) in layout.markings.items():
        parts.append(_box_model(f"marking_{name}", Rect(name, x0, y0, x1, y1), 0.004, (r, g, b), collide=False))
    parts.append("  </world>\n</sdf>\n")
    return "".join(parts)


def map_image(layout: Layout, resolution: float = RESOLUTION) -> Image.Image:
    """Occupancy image: 0 = occupied, 254 = free. Row 0 is the top (max y), as map_server expects."""
    w, h = round(layout.width / resolution), round(layout.height / resolution)
    img = Image.new("L", (w, h), 254)
    px = img.load()
    obstacles = layout.obstacles()
    for col in range(w):
        x = (col + 0.5) * resolution
        for row in range(h):
            y = (h - row - 0.5) * resolution
            if any(o.contains(x, y) for o in obstacles):
                px[col, row] = 0
    return img


def map_yaml(image_name: str, resolution: float = RESOLUTION) -> str:
    return (
        f"image: {image_name}\n"
        "mode: trinary\n"
        f"resolution: {resolution}\n"
        "origin: [0.0, 0.0, 0.0]\n"
        "negate: 0\n"
        "occupied_thresh: 0.65\n"
        "free_thresh: 0.25\n"
    )


KEEPOUT_AISLE = 128    # mid-grey: ~50% cost in the planner's costmap (not lethal)


def keepout_image(layout: Layout, resolution: float = RESOLUTION) -> Image.Image:
    """
    Keepout filter mask: aisle interiors are costly but NOT forbidden.

    Nav2's planner happily cuts through an aisle as a shortcut while passing by, and
    that would put an unreserved robot in a one-robot-wide aisle. With this mask a
    passing robot prefers the cross-aisles and corridors, and a robot whose goal is
    inside the aisle (it holds the reservation) can still plan into it.
    """
    w, h = round(layout.width / resolution), round(layout.height / resolution)
    img = Image.new("L", (w, h), 255)
    px = img.load()
    aisles = [a.rect for a in layout.aisles.values()]
    for col in range(w):
        x = (col + 0.5) * resolution
        for row in range(h):
            y = (h - row - 0.5) * resolution
            if any(r.contains(x, y) for r in aisles):
                px[col, row] = KEEPOUT_AISLE
    return img


def keepout_yaml(image_name: str, resolution: float = RESOLUTION) -> str:
    # scale mode: occupancy grows linearly with darkness (128 -> ~50), instead of trinary 0/100.
    return (
        f"image: {image_name}\n"
        "mode: scale\n"
        f"resolution: {resolution}\n"
        "origin: [0.0, 0.0, 0.0]\n"
        "negate: 0\n"
        "occupied_thresh: 1.0\n"
        "free_thresh: 0.0\n"
    )


def layout_json(layout: Layout) -> dict:
    return {
        "floor": {"width": layout.width, "height": layout.height},
        "obstacles": [
            {"name": o.name, "kind": "shelf" if o.name.startswith("shelf_") else "wall",
             "rect": [o.x0, o.y0, o.x1, o.y1]}
            for o in layout.obstacles()
        ],
        "aisles": {
            name: {"rect": [a.rect.x0, a.rect.y0, a.rect.x1, a.rect.y1], "west": list(a.west), "east": list(a.east)}
            for name, a in layout.aisles.items()
        },
        "locations": {
            key: {"x": p.x, "y": p.y, "yaw": p.yaw, "aisle": layout.aisle_of(key)}
            for key, p in layout.locations.items()
        },
        "markings": {k: list(v) for k, v in layout.markings.items()},
    }


def _pgm_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PPM")  # L-mode PPM = binary PGM (P5)
    return buf.getvalue()


def write_all(layout: Layout, out_dir: Path, backend_json: Path | None = None) -> None:
    layout.validate()
    out_dir = Path(out_dir)
    for sub in ("worlds", "maps", "config"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    (out_dir / "worlds" / "warehouse.sdf").write_text(world_sdf(layout), newline="\n")
    (out_dir / "maps" / "warehouse.pgm").write_bytes(_pgm_bytes(map_image(layout)))
    (out_dir / "maps" / "warehouse.yaml").write_text(map_yaml("warehouse.pgm"), newline="\n")
    (out_dir / "maps" / "keepout.pgm").write_bytes(_pgm_bytes(keepout_image(layout)))
    (out_dir / "maps" / "keepout.yaml").write_text(keepout_yaml("keepout.pgm"), newline="\n")
    text = json.dumps(layout_json(layout), indent=2) + "\n"
    (out_dir / "config" / "layout.json").write_text(text, newline="\n")
    if backend_json is not None:
        backend_json.write_text(text, newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", type=Path, default=PKG_DIR / "config" / "layout.yaml")
    parser.add_argument("--out", type=Path, default=PKG_DIR)
    args = parser.parse_args()
    repo_backend = PKG_DIR.parents[2] / "backend" / "data"
    backend_json = repo_backend / "layout.json" if repo_backend.is_dir() else None
    write_all(load(args.layout), args.out, backend_json)
    print(f"generated world, map and layout.json in {args.out}" + (f" and {backend_json}" if backend_json else ""))


if __name__ == "__main__":
    main()
