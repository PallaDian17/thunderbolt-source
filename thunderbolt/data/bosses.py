"""Hand-authored boss levels (10, 20, ..., 100). Each builder returns a level dict."""
from __future__ import annotations

from typing import Any, Callable

from thunderbolt.data.campaigns import CAMPAIGN_BY_NUMBER

BOSS_LEVELS = frozenset(range(10, 101, 10))


def _base(n: int, length: float, **extra: Any) -> dict[str, Any]:
    c = CAMPAIGN_BY_NUMBER[n // 10]
    d: dict[str, Any] = {
        "id": n, "campaign": c.number, "index": 10, "name": f"{c.title} 10: {c.boss_name}",
        "length": length, "theme": c.theme.key, "boss": True, "briefing": c.boss_briefing,
        "debrief": c.outro, "par": 1600 + 40 * (n // 10),
        "weather": {"wind_x": 0.0, "gust": 0.0, "fog": c.fog[1], "time_of_day": c.time_of_day,
                    "precipitation": c.precipitation},
    }
    d.update(extra)
    return d


FLAK_SPREAD_SCALE = 1.5     # authored spreads date from when flak could not be dodged; widen them all
FLAK_RADIUS_MAX = 5.0


def _flak(kind: str, x: float, z: float, rate: float, spread: float, radius: float = 5.0) -> dict[str, Any]:
    return {"kind": kind, "x": x, "z": z, "rate": rate, "spread": round(spread * FLAK_SPREAD_SCALE, 1),
            "radius": min(radius, FLAK_RADIUS_MAX)}


def _balloon(x: float, z: float, height: float) -> dict[str, Any]:
    return {"kind": "balloon", "x": x, "z": z, "height": height}


def _wall_pair(z: float, gap_x: float, gap_half: float, height: float, width: float = 120.0) -> list[dict[str, Any]]:
    return [{"kind": "wall", "x": gap_x - gap_half - width / 2, "z": z, "width": width, "height": height, "radius": 3},
            {"kind": "wall", "x": gap_x + gap_half + width / 2, "z": z, "width": width, "height": height, "radius": 3}]


def _props(kind: str, length: float, every: float, side_x: float, scale: float = 1.2) -> list[dict[str, Any]]:
    out = []
    z = 60.0
    i = 0
    while z < length + 100:
        out.append({"kind": kind, "x": side_x * (1 if i % 2 == 0 else -1), "z": z, "scale": scale})
        z += every
        i += 1
    return out


def _panzer_column(n: int) -> dict[str, Any]:
    length = 1500.0
    targets = [{"kind": "tank", "x": -20, "z": length, "primary": True, "label": "Lead Panzer",
                "move": {"dir_x": 1.0, "speed": 8.0, "range_x": 60}}]
    for i, kind in enumerate(("truck", "halftrack", "truck", "fuel_dump")):
        targets.append({"kind": kind, "x": -20 + (i + 1) * 12, "z": length - 50 - i * 30, "label": kind.title(),
                        "move": {"dir_x": 1.0, "speed": 8.0, "range_x": 60} if kind != "fuel_dump" else None})
    return _base(n, length, targets=targets, hazards=[], props=_props("palm", length, 110, 120),
                 weather={"wind_x": 3.5, "gust": 1.5, "fog": 650, "time_of_day": "day", "precipitation": "none"})


def _coastal_battery(n: int) -> dict[str, Any]:
    length = 1700.0
    targets = [{"kind": "bunker", "x": 10, "z": length, "primary": True, "hp": 85, "label": "Gun Casemate"},
               {"kind": "flak_gun", "x": -40, "z": length - 90, "label": "Flak Battery"},
               {"kind": "depot", "x": 60, "z": length - 40, "label": "Shell Store"},
               {"kind": "church", "x": -70, "z": length + 20, "nostrike": True, "label": "Church"}]
    hazards = [_flak("flak_light", -60, 900, 0.9, 16, 4.5), _flak("flak_light", 80, 1150, 0.9, 16, 4.5),
               _flak("flak_light", -40, 1400, 1.1, 14, 4.5), _flak("flak_light", 40, 1600, 1.1, 14, 4.5)]
    return _base(n, length, targets=targets, hazards=hazards, props=_props("building", length, 90, 150),
                 weather={"wind_x": -2.0, "gust": 1.0, "fog": 650, "time_of_day": "day", "precipitation": "none"})


def _uboat_pen(n: int) -> dict[str, Any]:
    length = 1900.0
    targets = [{"kind": "uboat_pen", "x": 0, "z": length, "primary": True, "armour": 1, "hp": 120, "label": "Pen Door"},
               {"kind": "ship", "x": -70, "z": length - 120, "label": "Supply Ship", "move": {"dir_x": 1, "speed": 3, "range_x": 40}},
               {"kind": "fuel_dump", "x": 55, "z": length - 60, "label": "Diesel Store"}]
    hazards = [_balloon(-18, 700, 60), _balloon(14, 900, 75), _balloon(-6, 1100, 50), _balloon(22, 1300, 85),
               _balloon(-24, 1500, 65), _balloon(8, 1560, 70),
               _flak("flak_light", -90, 1000, 1.0, 14, 5), _flak("flak_light", 90, 1300, 1.0, 14, 5),
               _flak("flak_light", 0, 1750, 1.2, 12, 5)]
    return _base(n, length, targets=targets, hazards=hazards, props=[], min_warhead=2,
                 weather={"wind_x": 5.0, "gust": 2.0, "fog": 520, "time_of_day": "day", "precipitation": "rain"})


def _bunker_complex(n: int) -> dict[str, Any]:
    length = 2100.0
    targets = [{"kind": "bunker", "x": 0, "z": length, "primary": True, "armour": 1, "hp": 110, "label": "Command Bunker"}]
    for i, (x, dz) in enumerate(((-45, -40), (45, -40), (-60, 30), (60, 30), (0, -90))):
        targets.append({"kind": "bunker", "x": x, "z": length + dz, "armour": 1, "hp": 90, "label": f"Casemate {i + 1}"})
    targets.append({"kind": "hospital", "x": 110, "z": length - 20, "nostrike": True, "label": "Field Hospital"})
    hazards = [_flak("flak_heavy", -80, 1100, 1.0, 9, 5.5), _flak("flak_heavy", 80, 1300, 1.0, 9, 5.5),
               _flak("flak_heavy", -40, 1600, 1.2, 8, 5.5), _flak("flak_heavy", 40, 1850, 1.2, 8, 5.5),
               _balloon(-20, 1200, 70), _balloon(25, 1450, 60), _balloon(0, 1750, 80)]
    return _base(n, length, targets=targets, hazards=hazards, props=_props("pine", length, 70, 140), min_warhead=2,
                 weather={"wind_x": 1.5, "gust": 0.5, "fog": 600, "time_of_day": "dawn", "precipitation": "none"})


def _tirpitz(n: int) -> dict[str, Any]:
    length = 2300.0
    targets = [{"kind": "battleship", "x": 0, "z": length, "primary": True, "armour": 1, "hp": 130, "label": "Tirpitz",
                "move": {"dir_x": 1, "speed": 2.5, "range_x": 15}},
               {"kind": "ship", "x": -60, "z": length - 150, "label": "Destroyer", "move": {"dir_x": -1, "speed": 6, "range_x": 40}},
               {"kind": "flak_gun", "x": 90, "z": length - 80, "label": "Shore Battery"}]
    hazards = (_wall_pair(500, 0, 60, 70) + _wall_pair(900, -30, 45, 80) + _wall_pair(1300, 30, 40, 90)
               + _wall_pair(1700, -20, 36, 95) + _wall_pair(2050, 10, 42, 90)
               + [_flak("flak_heavy", -70, 1000, 1.1, 8, 5.5), _flak("flak_heavy", 70, 1400, 1.1, 8, 5.5),
                  _flak("flak_heavy", -50, 1800, 1.3, 7, 6), _flak("flak_heavy", 50, 2100, 1.3, 7, 6),
                  _flak("flak_heavy", 0, 2250, 1.4, 7, 6),
                  _balloon(-10, 1550, 55), _balloon(15, 1950, 65), _balloon(-20, 2200, 50)])
    return _base(n, length, targets=targets, hazards=hazards, props=_props("ridge", length, 160, 190, 1.6),
                 half_width=140.0, min_warhead=2,
                 weather={"wind_x": 3.0, "gust": 2.0, "fog": 480, "time_of_day": "day", "precipitation": "none"})


def _sorpe_dam(n: int) -> dict[str, Any]:
    length = 2500.0
    targets = [{"kind": "dam", "x": 0, "z": length, "primary": True, "armour": 1, "hp": 120, "label": "Dam Wall"},
               {"kind": "building", "x": -90, "z": length - 100, "label": "Pump House"},
               {"kind": "flak_gun", "x": 80, "z": length - 120, "label": "Crest Battery"}]
    hazards = [{"kind": "searchlight", "x": -40, "z": 900, "range_x": 60, "rate": 0.6},
               {"kind": "searchlight", "x": 40, "z": 1300, "range_x": 70, "rate": 0.7},
               {"kind": "searchlight", "x": -30, "z": 1800, "range_x": 60, "rate": 0.8},
               {"kind": "searchlight", "x": 20, "z": 2250, "range_x": 50, "rate": 0.9},
               _flak("flak_heavy", -90, 1000, 1.0, 9, 5.5), _flak("flak_heavy", 90, 1400, 1.1, 8, 5.5),
               _flak("flak_heavy", -60, 1900, 1.2, 8, 6), _flak("flak_heavy", 60, 2200, 1.3, 7, 6),
               _flak("flak_heavy", 0, 2400, 1.4, 7, 6),
               _balloon(-15, 1100, 75), _balloon(20, 1600, 60), _balloon(-25, 2000, 80), _balloon(10, 2350, 55)]
    return _base(n, length, targets=targets, hazards=hazards, props=_props("ruin", length, 120, 150), min_warhead=2,
                 weather={"wind_x": 1.0, "gust": 0.5, "fog": 440, "time_of_day": "night", "precipitation": "none"})


def _armoured_train(n: int) -> dict[str, Any]:
    length = 2700.0
    targets = [{"kind": "train", "x": 0, "z": length, "primary": True, "armour": 1, "hp": 110, "label": "Locomotive",
                "move": {"dir_x": 1, "speed": 30, "range_x": 120}},
               {"kind": "halftrack", "x": -80, "z": length - 90, "label": "Escort", "move": {"dir_x": -1, "speed": 12, "range_x": 60}},
               {"kind": "depot", "x": 90, "z": length - 40, "label": "Siding Store"}]
    hazards = (_wall_pair(800, 0, 70, 40) + _wall_pair(1600, 20, 55, 50) + _wall_pair(2300, -20, 60, 60)
               + [_flak("flak_heavy", -70, 1100, 1.1, 9, 5.5), _flak("flak_heavy", 70, 1500, 1.2, 8, 5.5),
                  _flak("flak_heavy", -40, 2000, 1.3, 7, 6), _flak("flak_heavy", 40, 2500, 1.4, 7, 6),
                  _flak("flak_light", 0, 1300, 1.0, 14, 5), _flak("flak_light", -100, 1900, 1.0, 14, 5),
                  _flak("flak_light", 100, 2400, 1.0, 14, 5),
                  _balloon(-30, 1200, 60), _balloon(30, 1750, 70), _balloon(0, 2150, 65)])
    return _base(n, length, targets=targets, hazards=hazards, props=_props("pine", length, 80, 150), min_warhead=2,
                 weather={"wind_x": -6.0, "gust": 3.0, "fog": 360, "time_of_day": "day", "precipitation": "snow"})


def _zuikaku(n: int) -> dict[str, Any]:
    length = 2900.0
    targets = [{"kind": "carrier", "x": 0, "z": length, "primary": True, "armour": 1, "hp": 130, "label": "Zuikaku",
                "move": {"dir_x": 1, "speed": 10, "range_x": 80}},
               {"kind": "ship", "x": -90, "z": length - 200, "label": "Destroyer", "move": {"dir_x": -1, "speed": 9, "range_x": 60}},
               {"kind": "ship", "x": 90, "z": length - 120, "label": "Cruiser", "move": {"dir_x": 1, "speed": 7, "range_x": 60}}]
    hazards = [{"kind": "fighter", "x": -20, "y": 50, "z": 900, "rate": 3.0, "speed": 75, "spread": 3.0},
               {"kind": "fighter", "x": 20, "y": 35, "z": 1500, "rate": 3.0, "speed": 80, "spread": 2.6},
               {"kind": "fighter", "x": 0, "y": 60, "z": 2000, "rate": 3.5, "speed": 85, "spread": 2.4},
               {"kind": "fighter", "x": -30, "y": 45, "z": 2500, "rate": 3.5, "speed": 90, "spread": 2.2},
               _flak("flak_heavy", -100, 1200, 1.1, 8, 5.5), _flak("flak_heavy", 100, 1700, 1.2, 8, 5.5),
               _flak("flak_heavy", -60, 2200, 1.3, 7, 6), _flak("flak_heavy", 60, 2600, 1.4, 7, 6),
               _flak("flak_heavy", 0, 2800, 1.5, 7, 6), _balloon(-20, 1400, 70), _balloon(25, 2300, 60)]
    return _base(n, length, targets=targets, hazards=hazards, props=[], min_warhead=2,
                 weather={"wind_x": 2.5, "gust": 1.0, "fog": 650, "time_of_day": "day", "precipitation": "none"})


def _our_bridge(n: int) -> dict[str, Any]:
    length = 3100.0
    targets = [{"kind": "bridge", "x": 0, "z": length, "primary": True, "armour": 1, "hp": 110, "label": "Central Span"},
               {"kind": "tank", "x": -30, "z": length - 60, "label": "King Tiger", "move": {"dir_x": 1, "speed": 6, "range_x": 30}},
               {"kind": "truck", "x": 30, "z": length - 100, "label": "Fuel Truck", "move": {"dir_x": 1, "speed": 10, "range_x": 40}},
               {"kind": "church", "x": -100, "z": length + 40, "nostrike": True, "label": "Village Church"}]
    hazards = (_wall_pair(1000, 0, 50, 30, 100) + _wall_pair(1700, -25, 40, 35, 100) + _wall_pair(2400, 25, 38, 40, 100)
               + _wall_pair(2900, 0, 45, 35, 100)
               + [{"kind": "searchlight", "x": -50, "z": 1500, "range_x": 60, "rate": 0.7},
                  {"kind": "searchlight", "x": 50, "z": 2600, "range_x": 60, "rate": 0.8},
                  _flak("flak_heavy", -80, 1200, 1.2, 8, 5.5), _flak("flak_heavy", 80, 1800, 1.3, 7.5, 6),
                  _flak("flak_heavy", -50, 2300, 1.4, 7, 6), _flak("flak_heavy", 50, 2750, 1.4, 7, 6),
                  _flak("flak_heavy", 0, 3000, 1.5, 6.5, 6), _flak("flak_light", -120, 1400, 1.1, 13, 5),
                  _flak("flak_light", 120, 2000, 1.1, 13, 5), _flak("flak_light", 0, 2650, 1.2, 12, 5),
                  _balloon(-15, 1300, 65), _balloon(20, 2100, 70), _balloon(-40, 2600, 55)])
    return _base(n, length, targets=targets, hazards=hazards, props=_props("pine", length, 55, 130, 1.4), min_warhead=2,
                 weather={"wind_x": 1.0, "gust": 0.8, "fog": 300, "time_of_day": "dusk", "precipitation": "fog"})


V2_RING_START_M = 900.0
V2_RING_SPACING_M = 240.0      # a little over a second apart at the speed a finished missile flies


def _v2_bunker(n: int) -> dict[str, Any]:
    length = 3400.0
    targets = [{"kind": "v2_bunker", "x": 0, "z": length, "primary": True, "armour": 2, "hp": 140, "label": "Launch Table"},
               {"kind": "fuel_dump", "x": -70, "z": length - 120, "label": "LOX Plant"},
               {"kind": "truck", "x": 60, "z": length - 180, "label": "Meillerwagen", "move": {"dir_x": -1, "speed": 12, "range_x": 40}},
               {"kind": "hospital", "x": 130, "z": length - 60, "nostrike": True, "label": "Hospital"}]
    rings = []
    path = [(0, 45, 19), (15, 42, 19), (25, 38, 18), (10, 36, 18), (-10, 36, 17), (-25, 38, 17), (-20, 44, 16),
            (0, 40, 16), (12, 36, 15), (0, 32, 15)]
    for i, (x, y, r) in enumerate(path):
        rings.append({"kind": "ring", "x": x, "y": y, "z": V2_RING_START_M + i * V2_RING_SPACING_M, "radius": r})
    hazards = (rings + _wall_pair(2000, 0, 45, 90, 160) + _wall_pair(2600, 0, 38, 90, 160) + _wall_pair(3000, 0, 30, 90, 160)
               + [{"kind": "fighter", "x": -20, "y": 50, "z": 800, "rate": 3.5, "speed": 85, "spread": 2.4},
                  {"kind": "fighter", "x": 20, "y": 40, "z": 1300, "rate": 3.5, "speed": 90, "spread": 2.2},
                  {"kind": "fighter", "x": 0, "y": 55, "z": 1700, "rate": 4.0, "speed": 90, "spread": 2.0},
                  {"kind": "searchlight", "x": -40, "z": 1000, "range_x": 60, "rate": 0.8},
                  {"kind": "searchlight", "x": 40, "z": 1500, "range_x": 60, "rate": 0.9},
                  {"kind": "searchlight", "x": 0, "z": 2300, "range_x": 40, "rate": 1.0},
                  _flak("flak_heavy", -90, 600, 1.2, 8, 5.5), _flak("flak_heavy", 90, 1100, 1.3, 7.5, 6),
                  _flak("flak_heavy", -60, 1600, 1.4, 7, 6), _flak("flak_heavy", 60, 2200, 1.5, 6.5, 6),
                  _flak("flak_heavy", -40, 2800, 1.5, 6.5, 6), _flak("flak_heavy", 40, 3250, 1.6, 6, 6),
                  _balloon(-32, 600, 70), _balloon(32, 700, 60)])
    return _base(n, length, targets=targets, hazards=hazards, props=_props("ruin", length, 70, 150, 1.5),
                 half_width=140.0, min_warhead=3,
                 weather={"wind_x": 4.0, "gust": 2.0, "fog": 400, "time_of_day": "dusk", "precipitation": "none"})


_BUILDERS: dict[int, Callable[[int], dict[str, Any]]] = {
    10: _panzer_column, 20: _coastal_battery, 30: _uboat_pen, 40: _bunker_complex, 50: _tirpitz,
    60: _sorpe_dam, 70: _armoured_train, 80: _zuikaku, 90: _our_bridge, 100: _v2_bunker,
}


def is_boss(n: int) -> bool:
    return n in BOSS_LEVELS


def boss_level(n: int) -> dict[str, Any]:
    if n not in _BUILDERS:
        raise ValueError(f"level {n} is not a boss level")
    return _BUILDERS[n](n)
