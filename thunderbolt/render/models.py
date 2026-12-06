"""Registry of procedural low-poly models keyed like the old sprite keys, plus the GPU atlas."""
from __future__ import annotations

from functools import lru_cache
from typing import Callable

from thunderbolt.gpu.geometry import MeshAtlas
from thunderbolt.render import models_bomber as mb
from thunderbolt.render import models_buildings as bd
from thunderbolt.render import models_missiles as mm
from thunderbolt.render import models_nature as nature
from thunderbolt.render import models_structures as st
from thunderbolt.render import models_threats as tr
from thunderbolt.render import models_vehicles as vh
from thunderbolt.render import models_wreckage as wk
from thunderbolt.render import palette as P
from thunderbolt.render.mesh import Mesh

Builder = Callable[[bool], Mesh]

BUILDERS: dict[str, Builder] = {
    "missile_veteran": lambda snow: mm.veteran(), "missile_longbow": lambda snow: mm.longbow(),
    "missile_hammer": lambda snow: mm.hammer(), "missile_swarm": lambda snow: mm.swarm(),
    "missile_arrow": lambda snow: mm.arrow(),
    "missile": lambda snow: vh.missile(), "bomber": lambda snow: mb.bomber(),
    "propeller": lambda snow: mb.propeller(), "fighter": lambda snow: vh.fighter(),
    "truck": lambda snow: vh.truck(), "halftrack": lambda snow: vh.halftrack(),
    "tank": lambda snow: vh.tank(P.WHITE if snow else P.DUNKELGELB), "train": lambda snow: vh.train(),
    "ship": lambda snow: vh.ship(), "battleship": lambda snow: vh.battleship(), "carrier": lambda snow: vh.carrier(),
    "balloon": lambda snow: vh.balloon(), "flak_gun": lambda snow: vh.flak_gun(),
    "searchlight": lambda snow: vh.searchlight(), "tracer": lambda snow: vh.tracer(),
    "depot": bd.depot, "tent": lambda snow: bd.tent(), "fuel_dump": lambda snow: bd.fuel_dump(),
    "bunker": lambda snow: st.bunker(), "uboat_pen": lambda snow: st.uboat_pen(), "dam": lambda snow: st.dam(),
    "bridge": lambda snow: st.bridge(), "v2_bunker": lambda snow: st.v2_bunker(), "building": bd.building,
    "ruin": lambda snow: st.ruin(), "church": bd.church, "hospital": lambda snow: bd.hospital(),
    "wall": lambda snow: st.wall(), "ring": lambda snow: st.ring(), "scorch": lambda snow: wk.scorch(),
    "wreck": lambda snow: wk.wreck(),
    "boundary": lambda snow: st.boundary(), "cable": lambda snow: st.cable(),
    "palm": lambda snow: nature.palm(), "pine": nature.pine, "ridge": lambda snow: nature.ridge(),
    "oak": lambda snow: nature.oak(), "conifer_far": nature.conifer_far, "broadleaf_far": lambda snow: nature.broadleaf_far(),
    "palm_far": lambda snow: nature.palm_far(), "rock": lambda snow: nature.rock(), "islet": lambda snow: nature.islet(),
    "house": bd.house, "barn": bd.barn, "adobe": lambda snow: bd.adobe(), "block": lambda snow: st.block(),
    "chimney": lambda snow: st.chimney(),
    "gun_nest": lambda snow: tr.gun_nest(), "rocket_site": lambda snow: tr.rocket_site(), "rocket": lambda snow: tr.rocket(),
}
MODEL_KEYS = tuple(BUILDERS)

# (specular, emissive) per key; anything missing is a matte 0.25 / 0.
MATERIALS: dict[str, tuple[float, float]] = {
    "missile_veteran": (0.3, 0.0), "missile_longbow": (0.6, 0.0), "missile_hammer": (0.45, 0.0),
    "missile_swarm": (0.4, 0.0), "missile_arrow": (0.9, 0.0),
    "missile": (0.7, 0.0), "bomber": (0.45, 0.0), "propeller": (0.5, 0.0), "fighter": (0.55, 0.0), "truck": (0.3, 0.0), "halftrack": (0.35, 0.0),
    "tank": (0.35, 0.0), "train": (0.45, 0.0), "ship": (0.4, 0.0), "battleship": (0.45, 0.0), "carrier": (0.4, 0.0),
    "balloon": (0.2, 0.0), "flak_gun": (0.35, 0.0), "searchlight": (0.6, 0.3), "tracer": (0.0, 1.6),
    "ring": (0.2, 0.7), "boundary": (0.0, 0.9), "palm": (0.05, 0.0), "pine": (0.05, 0.0),
    "ridge": (0.02, 0.0), "scorch": (0.0, 0.0), "wreck": (0.03, 0.0), "hospital": (0.15, 0.0), "wall": (0.1, 0.0),
    "oak": (0.05, 0.0), "conifer_far": (0.05, 0.0), "broadleaf_far": (0.05, 0.0), "palm_far": (0.05, 0.0),
    "rock": (0.04, 0.0), "islet": (0.04, 0.0), "house": (0.12, 0.0), "barn": (0.08, 0.0), "adobe": (0.06, 0.0), "block": (0.2, 0.0),
    "chimney": (0.1, 0.0), "gun_nest": (0.08, 0.0), "rocket_site": (0.35, 0.0), "rocket": (0.4, 0.5),
}
SNOW_THEMES = frozenset({"winter"})


def build_model(key: str, snow: bool = False) -> Mesh:
    try:
        builder = BUILDERS[key]
    except KeyError as exc:
        raise KeyError(f"no model for '{key}'") from exc
    return builder(snow)


@lru_cache(maxsize=4)
def build_atlas(theme_key: str) -> MeshAtlas:
    snow = theme_key in SNOW_THEMES
    return MeshAtlas.build({key: build_model(key, snow) for key in MODEL_KEYS}, MATERIALS)
