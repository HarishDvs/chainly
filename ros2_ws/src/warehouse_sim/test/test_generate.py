import json
from pathlib import Path

from warehouse_sim import generate
from warehouse_sim.layout import load

PKG = Path(__file__).resolve().parent.parent
LAYOUT = load(PKG / "config" / "layout.yaml")


def _px(img, x, y, res=0.05):
    """Map metres -> image pixel (row 0 is the top of the image = max y)."""
    return img.getpixel((int(x / res), img.height - 1 - int(y / res)))


def test_map_pixels():
    img = generate.map_image(LAYOUT)
    assert img.size == (280, 200)
    assert _px(img, 7.0, 2.3) == 0        # inside shelf A
    assert _px(img, 1.5, 1.0) == 254      # dock floor
    assert _px(img, 7.0, 3.3) == 254      # aisle1 centreline
    assert _px(img, 0.05, 5.0) == 0       # west wall


def test_world_has_one_model_per_shelf_and_wall():
    sdf = generate.world_sdf(LAYOUT)
    assert sdf.count("<model name='shelf_") == 4
    assert sdf.count("<model name='wall_") == 4
    assert "gz-sim-sensors-system" in sdf and "gz-sim-scene-broadcaster-system" in sdf


def test_layout_json_has_locations_and_aisles():
    data = generate.layout_json(LAYOUT)
    assert data["locations"]["slot:ITM001"] == {"x": 4.5, "y": 3.3, "yaw": 1.5708, "aisle": "aisle1"}
    assert data["aisles"]["aisle2"]["west"] == [3.0, 5.3]
    json.dumps(data)


def test_committed_files_up_to_date(tmp_path):
    generate.write_all(LAYOUT, tmp_path)
    for rel in ("worlds/warehouse.sdf", "maps/warehouse.pgm", "maps/warehouse.yaml", "config/layout.json",
                "maps/keepout.pgm", "maps/keepout.yaml"):
        assert (tmp_path / rel).read_bytes() == (PKG / rel).read_bytes(), f"{rel} is stale: run the generator"


def test_keepout_mask_makes_aisles_costly_not_forbidden():
    """Aisle interiors get mid-grey (high cost, still plannable) so robots *passing by* route
    around them, while a robot whose goal is inside an aisle can still enter it."""
    img = generate.keepout_image(LAYOUT)
    assert img.size == (280, 200)
    assert _px(img, 7.0, 3.3) == 128      # aisle1 interior
    assert _px(img, 2.0, 5.0) == 255      # west cross-aisle: free
    assert _px(img, 7.0, 1.0) == 255      # bottom corridor: free
    assert _px(img, 7.0, 2.3) == 255      # shelves are handled by the normal map


def test_keepout_yaml_is_scale_mode():
    text = generate.keepout_yaml("keepout.pgm")
    assert "mode: scale" in text and "image: keepout.pgm" in text
