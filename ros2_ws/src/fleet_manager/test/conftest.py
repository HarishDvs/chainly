from pathlib import Path

import pytest

from warehouse_sim.layout import load

LAYOUT_PATH = Path(__file__).resolve().parents[2] / "warehouse_sim" / "config" / "layout.yaml"


@pytest.fixture
def layout():
    return load(LAYOUT_PATH)
