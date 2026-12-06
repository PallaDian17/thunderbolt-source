"""The one thing each missile can do on the action key, besides flying and going off.

What an ability is called, how many times it can be used in a sortie and how long it runs is here.
What it does to the flight, the damage and the blast is in world/abilities.py.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

FLARES, BRACE, WINGS, FUSE, STICK, SPRINT = "flares", "brace", "wings", "fuse", "stick", "sprint"
ACTION_KEY_NAME = "E"


@dataclass(frozen=True)
class Ability:
    key: str
    name: str
    blurb: str                # one short line: what pressing the key does
    charges: int              # uses in a sortie
    duration_s: float         # how long one use runs; 0 means it is set and stays set until the missile goes off

    def __post_init__(self) -> None:
        if self.charges < 1:
            raise ValueError(f"ability '{self.key}' needs at least one use, got {self.charges}")
        if self.duration_s < 0.0:
            raise ValueError(f"ability '{self.key}' cannot run for a negative time, got {self.duration_s}")


ABILITIES: tuple[Ability, ...] = (
    Ability(FLARES, "FLARES", "Rockets in the air go for the flares, and launchers lose their lock.", 2, 2.5),
    Ability(BRACE, "BRACE", "Shutters down: gunfire, flak and rockets do no harm for a moment.", 2, 3.0),
    Ability(WINGS, "WINGS OUT", "Flies on without burning fuel, and glides far flatter after burnout.", 2, 6.0),
    Ability(FUSE, "DELAY FUSE", "Bursts inside the target: cracks heavier armour, in a smaller blast.", 1, 0.0),
    Ability(STICK, "STICK", "Lays the bomblets in a row along the line of flight, not a ring.", 1, 0.0),
    Ability(SPRINT, "SPRINT", "A short burst of far more speed and sharper turning.", 2, 2.5),
)

ABILITY_BY_KEY: Mapping[str, Ability] = {a.key: a for a in ABILITIES}


def ability(key: str) -> Ability:
    try:
        return ABILITY_BY_KEY[key]
    except (KeyError, TypeError) as exc:
        raise ValueError(f"no ability called '{key}'") from exc
