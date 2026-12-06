"""What covers the ground in each theatre: crops, hedges, forest, towns, and which models stand on it."""
from __future__ import annotations

from dataclasses import dataclass

Colour3 = tuple[float, float, float]


@dataclass(frozen=True)
class Biome:
    fields: float = 0.0                 # 0..1 strength of the field patchwork
    field_size: float = 110.0           # metres across a typical field
    hedges: float = 0.0                 # 0..1 strength of the hedgerows between fields
    forest: float = 0.0                 # fraction of the land under trees
    urban: float = 0.0                  # fraction of the land that is built up
    roads: bool = True
    villages_per_km: float = 0.0
    dunes: float = 0.0                  # 0..1 wind ripples on open ground
    beach: float = 0.0                  # 0..1 sand at the waterline
    field_a: Colour3 = (0.70, 0.64, 0.36)        # ripe crop
    field_b: Colour3 = (0.44, 0.36, 0.26)        # ploughed earth
    forest_floor: Colour3 = (0.13, 0.22, 0.12)
    road_colour: Colour3 = (0.62, 0.56, 0.44)
    town_colour: Colour3 = (0.46, 0.43, 0.39)
    trees: tuple[str, ...] = ("pine",)           # models used close to the flight path
    lone_trees: float = 0.0                      # chance of a tree on open ground, per candidate spot
    houses: tuple[str, ...] = ("house",)
    landmark: str = ""                           # one per village, e.g. the church
    rocks: float = 0.0                           # chance of a boulder on open ground, per candidate spot


BIOMES: dict[str, Biome] = {
    "desert": Biome(forest=0.03, villages_per_km=0.35, dunes=1.0, road_colour=(0.86, 0.76, 0.54),
                    town_colour=(0.74, 0.64, 0.44), forest_floor=(0.62, 0.56, 0.36), trees=("palm",), houses=("adobe", "adobe", "tent"), rocks=0.02),
    "mediterranean": Biome(fields=0.7, field_size=90.0, hedges=0.3, forest=0.2, villages_per_km=1.1,
                           field_a=(0.72, 0.62, 0.36), field_b=(0.42, 0.45, 0.25), forest_floor=(0.24, 0.30, 0.16),
                           road_colour=(0.78, 0.72, 0.58), trees=("pine", "palm", "oak"),
                           lone_trees=0.03, houses=("adobe", "house"), landmark="church", rocks=0.005),
    "atlantic": Biome(roads=False),
    "bocage": Biome(fields=1.0, field_size=105.0, hedges=1.0, forest=0.26, villages_per_km=1.3,
                    trees=("oak", "oak", "pine"), lone_trees=0.04,
                    houses=("house", "house", "barn"), landmark="church"),
    "fjord": Biome(forest=0.5, roads=False, forest_floor=(0.12, 0.19, 0.14), rocks=0.02),
    "ruhr_night": Biome(fields=0.3, hedges=0.2, forest=0.08, urban=0.7, field_a=(0.30, 0.32, 0.24),
                        field_b=(0.24, 0.22, 0.20), road_colour=(0.36, 0.36, 0.38), town_colour=(0.24, 0.24, 0.27),
                        trees=("oak",), houses=("block", "block", "building", "building", "block", "ruin", "building", "chimney")),
    "winter": Biome(fields=0.5, field_size=130.0, hedges=0.7, forest=0.36, villages_per_km=0.9,
                    field_a=(0.80, 0.84, 0.90), field_b=(0.60, 0.64, 0.72), forest_floor=(0.42, 0.48, 0.50),
                    road_colour=(0.44, 0.42, 0.42), town_colour=(0.56, 0.58, 0.62), houses=("house", "barn"),
                    landmark="church"),
    "pacific": Biome(forest=0.85, roads=False, beach=1.0, forest_floor=(0.14, 0.30, 0.14), trees=("palm",)),
    "ardennes": Biome(fields=0.35, field_size=120.0, hedges=0.4, forest=0.58, villages_per_km=0.8,
                      field_a=(0.40, 0.40, 0.28), field_b=(0.30, 0.27, 0.22), forest_floor=(0.10, 0.16, 0.11),
                      road_colour=(0.42, 0.38, 0.32), houses=("house", "barn"), landmark="church"),
    "berlin": Biome(forest=0.03, urban=1.0, road_colour=(0.34, 0.32, 0.31), town_colour=(0.25, 0.23, 0.22),
                    trees=("oak",), houses=("ruin", "ruin", "block", "building")),
}
DEFAULT_BIOME = BIOMES["bocage"]


def biome_for(theme_key: str) -> Biome:
    return BIOMES.get(theme_key, DEFAULT_BIOME)
