"""Level schema: immutable dataclasses plus validated to/from dict (JSON-friendly)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Mapping

from thunderbolt import config

TARGET_KINDS = frozenset({"depot", "tent", "fuel_dump", "truck", "halftrack", "tank", "ship",
                          "battleship", "carrier", "bunker", "uboat_pen", "dam", "bridge", "train",
                          "v2_bunker", "flak_gun", "building", "church", "hospital"})
HAZARD_KINDS = frozenset({"flak_light", "flak_heavy", "balloon", "wall", "ring", "fighter", "searchlight",
                          "gun_nest", "rocket_site"})
PROP_KINDS = frozenset({"palm", "pine", "building", "ruin", "ridge", "church", "hospital", "tent", "crater"})
TIMES_OF_DAY = ("day", "dawn", "dusk", "night")
PRECIPITATION = ("none", "rain", "snow", "sand", "fog")

# Footprint radius in metres: how far from the target centre still counts as "on target".
TARGET_FOOTPRINT: Mapping[str, float] = {
    "depot": 7.0, "tent": 4.0, "fuel_dump": 6.0, "truck": 3.5, "halftrack": 3.5, "tank": 4.0,
    "ship": 14.0, "battleship": 24.0, "carrier": 26.0, "bunker": 8.0, "uboat_pen": 18.0,
    "dam": 30.0, "bridge": 22.0, "train": 16.0, "v2_bunker": 12.0, "flak_gun": 3.5,
    "building": 7.0, "church": 7.0, "hospital": 9.0,
}


class LevelError(ValueError):
    """Raised when a level dict fails validation."""


@dataclass(frozen=True)
class Weather:
    wind_x: float = 0.0
    gust: float = 0.0              # amplitude of a slow sinusoidal gust added to wind_x
    fog: float = config.DRAW_DISTANCE_M
    time_of_day: str = "day"
    precipitation: str = "none"


@dataclass(frozen=True)
class MoveSpec:
    dir_x: float = 1.0
    speed: float = 0.0
    range_x: float = 40.0           # bounces between x-range_x and x+range_x
    dir_z: float = 0.0


@dataclass(frozen=True)
class TargetSpec:
    kind: str
    x: float
    z: float
    primary: bool = False
    armour: int = 0                 # warhead tier must exceed this
    hp: float = 50.0               # soft target: dies anywhere inside the blast radius
    move: MoveSpec | None = None
    decoy: bool = False
    nostrike: bool = False
    label: str = ""

    @property
    def footprint(self) -> float:
        return TARGET_FOOTPRINT.get(self.kind, 5.0)


@dataclass(frozen=True)
class HazardSpec:
    kind: str
    x: float
    z: float
    y: float = 0.0
    width: float = 0.0
    height: float = 0.0
    radius: float = 0.0
    rate: float = 0.0               # shots per second (flak, fighter) or sweep speed (searchlight)
    speed: float = 0.0
    spread: float = 0.0
    range_x: float = 0.0


@dataclass(frozen=True)
class PropSpec:
    kind: str
    x: float
    z: float
    scale: float = 1.0


@dataclass(frozen=True)
class Level:
    id: int
    campaign: int
    index: int
    name: str
    length: float
    theme: str
    weather: Weather = field(default_factory=Weather)
    targets: tuple[TargetSpec, ...] = ()
    hazards: tuple[HazardSpec, ...] = ()
    props: tuple[PropSpec, ...] = ()
    par: int = 1500
    briefing: str = ""
    debrief: str = ""
    half_width: float = config.LEVEL_HALF_WIDTH_M
    spawn_alt: float = config.RELEASE_ALTITUDE_M
    min_warhead: int = 1
    boss: bool = False

    @property
    def primary(self) -> TargetSpec:
        for t in self.targets:
            if t.primary:
                return t
        raise LevelError(f"Level {self.id} has no primary target")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _num(d: Mapping[str, Any], key: str, default: float | None = None, ctx: str = "") -> float:
    if key not in d:
        if default is None:
            raise LevelError(f"{ctx}: missing '{key}'")
        return float(default)
    try:
        return float(d[key])
    except (TypeError, ValueError) as exc:
        raise LevelError(f"{ctx}: '{key}' must be a number") from exc


def _weather_from(d: Mapping[str, Any] | None) -> Weather:
    d = d or {}
    tod = str(d.get("time_of_day", "day"))
    precip = str(d.get("precipitation", "none"))
    if tod not in TIMES_OF_DAY:
        raise LevelError(f"weather.time_of_day '{tod}' not in {TIMES_OF_DAY}")
    if precip not in PRECIPITATION:
        raise LevelError(f"weather.precipitation '{precip}' not in {PRECIPITATION}")
    return Weather(wind_x=_num(d, "wind_x", 0.0, "weather"), gust=_num(d, "gust", 0.0, "weather"),
                   fog=_num(d, "fog", config.DRAW_DISTANCE_M, "weather"), time_of_day=tod,
                   precipitation=precip)


def _target_from(d: Mapping[str, Any], i: int) -> TargetSpec:
    ctx = f"targets[{i}]"
    kind = str(d.get("kind", ""))
    if kind not in TARGET_KINDS:
        raise LevelError(f"{ctx}: unknown target kind '{kind}'")
    move = None
    if d.get("move"):
        md = d["move"]
        move = MoveSpec(dir_x=_num(md, "dir_x", 1.0, ctx), speed=_num(md, "speed", 0.0, ctx),
                        range_x=_num(md, "range_x", 40.0, ctx), dir_z=_num(md, "dir_z", 0.0, ctx))
    return TargetSpec(kind=kind, x=_num(d, "x", None, ctx), z=_num(d, "z", None, ctx),
                      primary=bool(d.get("primary", False)), armour=int(d.get("armour", 0)),
                      hp=_num(d, "hp", 50.0, ctx), move=move, decoy=bool(d.get("decoy", False)),
                      nostrike=bool(d.get("nostrike", False)), label=str(d.get("label", "")))


def _hazard_from(d: Mapping[str, Any], i: int) -> HazardSpec:
    ctx = f"hazards[{i}]"
    kind = str(d.get("kind", ""))
    if kind not in HAZARD_KINDS:
        raise LevelError(f"{ctx}: unknown hazard kind '{kind}'")
    return HazardSpec(kind=kind, x=_num(d, "x", None, ctx), z=_num(d, "z", None, ctx),
                      y=_num(d, "y", 0.0, ctx), width=_num(d, "width", 0.0, ctx),
                      height=_num(d, "height", 0.0, ctx), radius=_num(d, "radius", 0.0, ctx),
                      rate=_num(d, "rate", 0.0, ctx), speed=_num(d, "speed", 0.0, ctx),
                      spread=_num(d, "spread", 0.0, ctx), range_x=_num(d, "range_x", 0.0, ctx))


def _prop_from(d: Mapping[str, Any], i: int) -> PropSpec:
    ctx = f"props[{i}]"
    kind = str(d.get("kind", ""))
    if kind not in PROP_KINDS:
        raise LevelError(f"{ctx}: unknown prop kind '{kind}'")
    return PropSpec(kind=kind, x=_num(d, "x", None, ctx), z=_num(d, "z", None, ctx),
                    scale=_num(d, "scale", 1.0, ctx))


def level_from_dict(d: Mapping[str, Any]) -> Level:
    """Build a Level from a plain dict, validating every field."""
    try:
        level_id = int(d["id"])
        campaign = int(d["campaign"])
        index = int(d["index"])
    except (KeyError, TypeError, ValueError) as exc:
        raise LevelError(f"level needs integer id, campaign and index: {exc}") from exc
    ctx = f"level {level_id}"
    length = _num(d, "length", None, ctx)
    if length <= 0:
        raise LevelError(f"{ctx}: length must be positive")
    targets = tuple(_target_from(t, i) for i, t in enumerate(d.get("targets", [])))
    if sum(1 for t in targets if t.primary) != 1:
        raise LevelError(f"{ctx}: exactly one primary target required")
    hazards = tuple(_hazard_from(h, i) for i, h in enumerate(d.get("hazards", [])))
    props = tuple(_prop_from(p, i) for i, p in enumerate(d.get("props", [])))
    return Level(
        id=level_id, campaign=campaign, index=index, name=str(d.get("name", f"Sortie {level_id}")),
        length=length, theme=str(d.get("theme", "desert")), weather=_weather_from(d.get("weather")),
        targets=targets, hazards=hazards, props=props, par=int(d.get("par", 1500)),
        briefing=str(d.get("briefing", "")), debrief=str(d.get("debrief", "")),
        half_width=_num(d, "half_width", config.LEVEL_HALF_WIDTH_M, ctx),
        spawn_alt=_num(d, "spawn_alt", config.RELEASE_ALTITUDE_M, ctx),
        min_warhead=int(d.get("min_warhead", 1)), boss=bool(d.get("boss", False)),
    )
