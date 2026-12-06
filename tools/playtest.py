"""Headless play-test: the bot pilot flies sorties and reports how they went.

    .venv/bin/python -m tools.playtest --levels 1-100 --attempts 5

Campaign mode (the default) plays the levels in order like a new player, banking points and
buying upgrades between sorties, so every level is flown with the kit a real player would have.
"""
from __future__ import annotations

import argparse
import os
import random
import statistics
import sys
import tempfile
from dataclasses import dataclass

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("THUNDERBOLT_SAVE_DIR", tempfile.mkdtemp(prefix="thunderbolt-playtest-"))

import pygame  # noqa: E402

from thunderbolt import config  # noqa: E402
from thunderbolt.app import App, AppOptions  # noqa: E402
from thunderbolt.data.levels import LEVEL_COUNT, get_level  # noqa: E402
from thunderbolt.data.missiles import MISSILE_BY_KEY, STANDARD, loadout_stats, upgrade_has_effect  # noqa: E402
from thunderbolt.data.upgrades import UPGRADE_BY_KEY, next_cost  # noqa: E402
from thunderbolt.save import SaveState  # noqa: E402
from thunderbolt.scenes.play import PHASE_BOOM, PHASE_RELEASE, PlayScene  # noqa: E402
from thunderbolt.world import missile as ms  # noqa: E402
from thunderbolt.world import threats as th
from tools.pilot import Keys, Observation, Pilot  # noqa: E402

MAX_SORTIE_S = 120.0
RELEASE_AFTER_S = 3.2
# What a sensible player buys, in rotation, once the level's hard requirements are met.
SHOPPING_ORDER = ("tank", "control", "blast", "engine", "casing", "tank", "control", "fins", "gyro",
                  "blast", "terminal", "casing", "lock", "radar", "afterburner", "cluster")
RANGE_MARGIN = 1.3
WARHEAD_LOOKAHEAD = 4


@dataclass(frozen=True)
class SortieReport:
    level: int
    success: bool
    outcome: str
    stars: int
    score: int
    seconds: float
    fuel_left: float
    miss_m: float | None
    hits_taken: int
    killed_by: str
    end_z: float


def _keys_to_pygame(keys: Keys) -> set[int]:
    held = set()
    if keys.left:
        held.add(pygame.K_LEFT)
    if keys.right:
        held.add(pygame.K_RIGHT)
    if keys.up:
        held.add(pygame.K_UP)
    if keys.down:
        held.add(pygame.K_DOWN)
    return held


def fly_sortie(app: App, level_number: int, seed: int) -> SortieReport:
    scene = PlayScene(app, level_number)
    pilot = Pilot(scene.level, scene.stats, random.Random(seed))
    dt = config.FIXED_DT
    while scene.phase != PHASE_BOOM and scene.time < MAX_SORTIE_S:
        if scene.phase == PHASE_RELEASE:
            if scene.time >= RELEASE_AFTER_S:
                scene._launch()
        else:
            world = scene.hazards
            under_fire = bool(world.shells) or any(th.nest_in_range(n, scene.missile) for n in world.nests)
            obs = Observation(scene.time, scene.missile, scene.targets, scene._wind(),
                              flak_active=under_fire, rockets=world.rockets)
            scene.keys = _keys_to_pygame(pilot.observe(obs))
        scene.update(dt)
    result, facts = scene.result, scene.facts
    if result is None or facts is None:
        return SortieReport(level_number, False, "TIMEOUT", 0, 0, scene.time, scene.missile.fuel, None,
                            scene.missile.hits_taken, "", scene.missile.z)
    return SortieReport(level_number, result.success, result.outcome, result.stars, result.total, scene.time,
                        facts.fuel_left, facts.primary_distance, scene.missile.hits_taken,
                        scene.hit_kinds[-1] if facts.missile_destroyed and scene.hit_kinds else "",
                        scene.missile.z)


def _reach(stats) -> float:
    return stats.fuel * stats.speed * 0.8 + config.RELEASE_ALTITUDE_M * 0.5 * stats.glide_ratio


def _buy(save: SaveState, key: str) -> SaveState | None:
    cost = next_cost(save.upgrades, key)
    if cost is None or cost > save.balance or not upgrade_has_effect(save.upgrades, save.missile, key):
        return None
    return save.with_purchase(key)


def shop(save: SaveState, level_number: int) -> SaveState:
    """Spend the balance the way a sensible player would before flying `level_number`."""
    level = get_level(level_number)
    while loadout_stats(save.upgrades, save.missile).warhead < level.min_warhead:
        bought = _buy(save, "warhead")
        if bought is None:
            return save                       # saving up for the warhead this level demands
        save = bought
    while _reach(loadout_stats(save.upgrades, save.missile)) < level.length * RANGE_MARGIN:
        bought = _buy(save, "tank") or _buy(save, "engine")
        if bought is None:
            return save
        save = bought
    ahead = max(get_level(n).min_warhead for n in range(level_number, min(LEVEL_COUNT, level_number + WARHEAD_LOOKAHEAD) + 1))
    while loadout_stats(save.upgrades, save.missile).warhead < ahead:
        bought = _buy(save, "warhead")
        if bought is None:
            return save                       # the briefing warned of armour ahead: keep the points
        save = bought
    progressed = True
    while progressed:
        progressed = False
        for key in SHOPPING_ORDER:
            owned = save.upgrades.get(key, 0)
            wanted = SHOPPING_ORDER.count(key) if UPGRADE_BY_KEY[key].max_tier > 1 else 1
            if owned >= min(wanted + level_number // 25, UPGRADE_BY_KEY[key].max_tier):
                continue
            if not upgrade_has_effect(save.upgrades, save.missile, key):
                continue                      # built into this missile, or nothing more to gain from it
            bought = _buy(save, key)
            if bought is not None:
                save, progressed = bought, True
                break
            return save                       # saving up for the next item in the rotation
    return save


def parse_levels(text: str) -> list[int]:
    out: list[int] = []
    for part in text.split(","):
        lo, _, hi = part.partition("-")
        out += list(range(int(lo), int(hi or lo) + 1))
    return out


def _summarise(level: int, reports: list[SortieReport], save: SaveState) -> str:
    wins = [r for r in reports if r.success]
    first = next((i + 1 for i, r in enumerate(reports) if r.success), None)
    causes: dict[str, int] = {}
    for r in reports:
        if not r.success:
            key = r.killed_by or r.outcome
            causes[key] = causes.get(key, 0) + 1
    fuel = statistics.mean(r.fuel_left for r in wins) if wins else 0.0
    stars = max((r.stars for r in reports), default=0)
    ups = " ".join(f"{k}{v}" for k, v in sorted(save.upgrades.items()) if v)
    cause_text = ", ".join(f"{k} x{v}" for k, v in sorted(causes.items(), key=lambda kv: -kv[1]))
    return (f"L{level:3d} {get_level(level).name[:34]:34s} win {len(wins)}/{len(reports)} first={first or '-':>2} "
            f"stars={stars} fuel={fuel:4.1f}s t={statistics.mean(r.seconds for r in reports):4.1f}s  "
            f"fails[{cause_text}]  kit[{ups}]")


def carry(save: SaveState, missile: str) -> SaveState:
    """The save carrying `missile` if it has been earned, otherwise unchanged (the bot flies what it has)."""
    if missile not in MISSILE_BY_KEY:
        raise ValueError(f"no missile called '{missile}'; choose from {', '.join(MISSILE_BY_KEY)}")
    return save.with_missile(missile) if save.missile_unlocked(missile) else save


def run_campaign(app: App, levels: list[int], attempts: int, verbose: bool,
                 missile: str = STANDARD) -> list[tuple[int, list[SortieReport]]]:
    out = []
    for level in levels:
        app.save = shop(carry(app.save, missile), level)
        reports = []
        for attempt in range(attempts):
            report = fly_sortie(app, level, seed=level * 1000 + attempt)
            reports.append(report)
            app.save, _ = app.save.with_level_result(level, report.score, report.stars)
        out.append((level, reports))
        if verbose:
            print(_summarise(level, reports, app.save), flush=True)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--levels", default="1-100")
    parser.add_argument("--attempts", type=int, default=5)
    parser.add_argument("--kit", default="", help="fixed upgrades such as tank=2,control=1 (skips the shop)")
    parser.add_argument("--missile", default=STANDARD, choices=sorted(MISSILE_BY_KEY),
                        help="the missile to carry; in a campaign it is taken up as soon as it unlocks")
    args = parser.parse_args(argv)
    app = App(AppOptions(gpu="off"))
    app.save = SaveState()
    levels = parse_levels(args.levels)
    if args.kit:
        app.save = SaveState(upgrades={k: int(v) for k, v in (kv.split("=") for kv in args.kit.split(","))},
                             missile=args.missile)
        for level in levels:
            reports = [fly_sortie(app, level, seed=level * 1000 + i) for i in range(args.attempts)]
            print(_summarise(level, reports, app.save), flush=True)
        return 0
    results = run_campaign(app, levels, args.attempts, verbose=True, missile=args.missile)
    blocked = [level for level, reports in results if not any(r.success for r in reports)]
    rate = statistics.mean(sum(r.success for r in reports) / len(reports) for _, reports in results)
    print(f"\nmean win rate {rate:.0%}; never beaten: {blocked or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
