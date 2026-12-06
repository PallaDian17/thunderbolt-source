"""World-space sprite widths in metres, by sprite key."""
from __future__ import annotations

from typing import Mapping

WIDTH_M: Mapping[str, float] = {
    "missile": 2.4, "bomber": 30.0,
    "depot": 14.0, "tent": 8.0, "fuel_dump": 12.0, "truck": 7.0, "halftrack": 7.0, "tank": 8.0,
    "ship": 28.0, "battleship": 48.0, "carrier": 52.0, "bunker": 16.0, "uboat_pen": 36.0, "dam": 60.0,
    "bridge": 44.0, "train": 32.0, "v2_bunker": 24.0, "flak_gun": 7.0, "building": 14.0, "church": 16.0,
    "hospital": 18.0, "palm": 7.0, "pine": 6.0, "ruin": 16.0, "ridge": 70.0, "crater": 10.0,
    "balloon": 9.0, "fighter": 12.0, "searchlight": 5.0, "explosion": 20.0, "flak_puff": 8.0,
}


def width_m(key: str, scale: float = 1.0) -> float:
    return WIDTH_M.get(key, 8.0) * scale
