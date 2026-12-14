from pathlib import Path

import pytest
import yaml

from warehouse_sim.layout import LayoutError, load, parse

PKG = Path(__file__).resolve().parent.parent
LAYOUT = PKG / "config" / "layout.yaml"


def test_load_has_12_slots_and_3_aisles():
    lay = load(LAYOUT)
    slots = [k for k in lay.locations if k.startswith("slot:")]
    assert len(slots) == 12
    assert sorted(lay.aisles) == ["aisle1", "aisle2", "aisle3"]
    assert lay.locations["slot:ITM006"].x == pytest.approx(6.0)
    assert lay.locations["slot:ITM006"].y == pytest.approx(5.3)


def test_slot_in_shelf_raises():
    raw = yaml.safe_load(LAYOUT.read_text())
    raw["slot_x"][0] = 4.5
    raw["shelves"]["A"] = [3.5, 2.0, 10.5, 3.2]  # shelf now covers aisle1's centreline
    with pytest.raises(LayoutError, match="slot:ITM001"):
        parse(raw).validate()


def test_location_outside_floor_raises():
    raw = yaml.safe_load(LAYOUT.read_text())
    raw["locations"]["dock"] = [-1.0, 1.0, 0.0]
    with pytest.raises(LayoutError, match="dock"):
        parse(raw).validate()


def test_committed_layout_is_valid():
    load(LAYOUT).validate()


def test_aisle_of():
    lay = load(LAYOUT)
    assert lay.aisle_of("slot:ITM006") == "aisle2"
    assert lay.aisle_of("slot:ITM012") == "aisle3"
    assert lay.aisle_of("dock") is None


def test_obstacles_are_walls_plus_shelves():
    assert len(load(LAYOUT).obstacles()) == 4 + 4


def test_stations_have_exit_points_clear_of_obstacles():
    layout = load(LAYOUT)
    assert set(layout.stations) == {"dock", "packing"}
    for name, (x, y) in layout.stations.items():
        assert all(ob.distance(x, y) >= 0.3 for ob in layout.obstacles()), name


def test_station_exit_too_close_to_a_shelf_raises():
    import copy
    import yaml
    raw = yaml.safe_load(LAYOUT.read_text())
    raw = copy.deepcopy(raw)
    raw["stations"]["packing"] = [7.0, 2.3]            # inside shelf A's clearance
    with pytest.raises(LayoutError):
        parse(raw).validate()
