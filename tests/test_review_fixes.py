"""Edges the review of the missile types found: wasted upgrades, cluster scoring, planes near the ground, loose ends."""
from __future__ import annotations

import logging
import math
import random
from dataclasses import replace

import pygame
import pytest

from thunderbolt import config
from thunderbolt.data import missiles as mt
from thunderbolt.data.upgrades import UPGRADE_BY_KEY, compute_stats
from thunderbolt.save import PurchaseError, SaveState
from thunderbolt.scenes import release
from thunderbolt.scenes.armoury import ArmouryScene
from thunderbolt.scenes.play import PlayScene
from thunderbolt.world import collision as col
from thunderbolt.world import hazards as hz
from thunderbolt.world import missile as ms
from thunderbolt.world.level import HazardSpec, TargetSpec
from thunderbolt.world.scoring import OUTCOME_DIRECT, SortieFacts, compute_score
from thunderbolt.world.targets import Target
from tools import playtest as pt

DT = config.FIXED_DT
DIVE_DEG = -31.0
RICH = 100_000


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("THUNDERBOLT_SAVE_DIR", str(tmp_path))
    from thunderbolt.app import App, AppOptions
    return App(AppOptions(gpu="off"))


def _earned(missile: str, **fields) -> SaveState:
    cleared, _ = SaveState().with_level_result(max(1, mt.missile_type(missile).unlock_after), 1500, 2)
    return replace(cleared.with_missile(missile), **fields)


# --- upgrades that would do nothing ------------------------------------------------------------
def test_a_warhead_tier_past_armour_piercing_adds_no_power_either():
    # Arrange: the Hammer starts with a SAP warhead, so one tier takes it to AP
    hammer = mt.missile_type("hammer").base

    # Act
    one, two = compute_stats({"warhead": 1}, hammer), compute_stats({"warhead": 2}, hammer)

    # Assert
    assert one.warhead == 3 and one.damage > hammer.damage
    assert two == one


@pytest.mark.parametrize("missile, owned, upgrade, useful", [
    ("standard", {}, "lock", True), ("arrow", {}, "lock", False), ("arrow", {}, "radar", False),
    ("arrow", {"gyro": 1}, "gyro", True), ("arrow", {"gyro": 2}, "gyro", False),
    ("hammer", {}, "warhead", True), ("hammer", {"warhead": 1}, "warhead", False),
    ("standard", {"warhead": 1}, "warhead", True), ("swarm", {}, "cluster", True), ("standard", {}, "terminal", True),
])
def test_an_upgrade_is_only_worth_buying_if_it_changes_the_missile_carried(missile, owned, upgrade, useful):
    assert mt.upgrade_has_effect(owned, missile, upgrade) is useful


def test_an_upgrade_already_at_its_top_tier_has_nothing_left_to_give():
    top = UPGRADE_BY_KEY["tank"].max_tier

    assert not mt.upgrade_has_effect({"tank": top}, "standard", "tank")


def test_the_hangar_will_not_sell_what_the_missile_already_has_built_in():
    # Arrange
    save = _earned("arrow", balance=RICH)

    # Act / Assert: no points are taken for nothing
    with pytest.raises(PurchaseError, match="Mk VI Arrow"):
        save.with_purchase("radar")
    assert save.with_purchase("tank").balance < RICH


def test_the_bot_skips_upgrades_that_do_nothing_and_goes_on_shopping():
    # Arrange
    save = _earned("arrow", balance=RICH)

    # Act
    kitted = pt.shop(save, 60)

    # Assert
    assert "lock" not in kitted.upgrades and "radar" not in kitted.upgrades
    assert kitted.upgrades.get("afterburner") == 1 and kitted.upgrades.get("cluster") == 1


# --- a cluster is scored by its nearest charge ---------------------------------------------------
def _truck(x: float, z: float, primary: bool) -> Target:
    spec = TargetSpec(kind="truck", x=x, z=z, primary=primary)
    return Target(spec, x, z, hp=50.0)


TRUCK_M = _truck(0.0, 0.0, primary=False).footprint


def test_a_bomblet_that_lands_on_the_target_counts_as_close_as_it_landed():
    # Arrange: the main charge falls wide, but one bomblet of the ring comes down on the primary
    swarm = mt.loadout_stats({}, "swarm")
    dx, dz = col.bomblet_offsets(swarm.bomblets, swarm.bomblet_spread)[0]
    primary = _truck(dx, 500.0 + dz, primary=True)

    # Act
    result = col.apply_cluster((primary,), 0.0, 500.0, swarm.blast_radius, swarm)
    facts = SortieFacts(primary_destroyed=True, primary_distance=result.primary_distance, blast_radius=swarm.blast_radius,
                        secondaries_destroyed=0, fuel_left=0.0, close_calls=0, nostrike_hits=0, decoy_hit=False,
                        missile_destroyed=False, armour_blocked=False, par=1000)

    # Assert
    assert result.targets[0].destroyed and result.primary_distance == pytest.approx(0.0)
    assert compute_score(facts).outcome == OUTCOME_DIRECT and compute_score(facts).accuracy == config.SCORE_ACCURACY_MAX


def test_a_bomblet_is_judged_against_its_own_smaller_blast():
    # Arrange: a bomblet lands half its own blast radius from the primary's edge, the main charge far off
    swarm = mt.loadout_stats({}, "swarm")
    dx, dz = col.bomblet_offsets(swarm.bomblets, swarm.bomblet_spread)[0]
    off = TRUCK_M + 0.5 * swarm.blast_radius * col.CLUSTER_RADIUS_MULT
    primary = _truck(dx + off, 500.0 + dz, primary=True)

    # Act
    result = col.apply_cluster((primary,), 0.0, 500.0, swarm.blast_radius, swarm)

    # Assert: half way out of the main blast, in the terms the score is worked out in
    assert result.primary_distance == pytest.approx(0.5 * swarm.blast_radius)


def test_the_main_charge_still_counts_when_it_is_the_nearest():
    swarm = mt.loadout_stats({}, "swarm")

    result = col.apply_cluster((_truck(0.0, 502.0 + TRUCK_M, primary=True),), 0.0, 500.0, swarm.blast_radius, swarm)

    assert result.primary_distance == pytest.approx(2.0)


# --- planes near the ground, and planes in two minds ---------------------------------------------
def test_a_plane_breaking_away_over_a_steeply_diving_missile_stays_above_its_lowest_height():
    # Arrange: a fast missile coming down hard from well above a low plane
    spec = HazardSpec(kind="fighter", x=0.0, z=700.0, y=40.0, speed=90.0)
    world = hz.HazardWorld(fighters=(hz.Fighter(spec, x=0.0),))
    m, rng, lowest = ms.MissileState(x=0.0, y=140.0, z=100.0, speed=195.0, fuel=30.0, phase=ms.PHASE_THRUST), \
        random.Random(5), math.inf

    # Act
    for _ in range(int(4.0 / DT)):
        plane = world.fighters[0]
        m = replace(m, pitch=DIVE_DEG if plane.active and plane.z - m.z < 230.0 and m.y > 20.0 else 0.0)
        m = replace(m, x=m.x + m.vx * DT, y=m.y + m.vy * DT, z=m.z + m.vz * DT)
        world = hz.step_world(world, m, DT, rng)
        if world.fighters[0].active:
            lowest = min(lowest, world.fighters[0].y)

    # Assert
    assert lowest >= hz.FIGHTER_MIN_ALT_M - 1e-6


def test_a_plane_going_over_a_missile_headed_for_the_ground_does_not_follow_it_down():
    # Arrange: the missile will be far below ground level by the time they would pass
    plane = hz.Fighter(HazardSpec(kind="fighter", x=0.0, z=700.0), x=0.0, y=14.0, z=300.0, active=True, above=True)
    diving = ms.MissileState(x=0.0, y=30.0, z=100.0, speed=195.0, pitch=DIVE_DEG, phase=ms.PHASE_THRUST)
    assert diving.vy < -90.0

    # Act
    _, height, over = hz._break_line(plane, diving, 2.0)

    # Assert
    assert over and height == hz.FIGHTER_MIN_ALT_M


@pytest.mark.parametrize("was_over, plane_y, missile_y, now_over", [
    (True, 60.0, 61.0, True),        # the missile's line is barely past it: it keeps going the way it was
    (False, 60.0, 59.0, False),
    (True, 60.0, 70.0, False),       # the line has clearly moved to the other side: it changes its mind
    (False, 60.0, 50.0, True),
])
def test_a_plane_only_changes_sides_when_the_missile_is_clearly_on_the_other_side(was_over, plane_y, missile_y, now_over):
    assert hz.break_side(was_over, plane_y, missile_y) is now_over


# --- loose ends ----------------------------------------------------------------------------------
@pytest.mark.parametrize("stored, kept", [(-5, 0), (99, UPGRADE_BY_KEY["tank"].max_tier), (2, 2)])
def test_upgrade_tiers_read_from_a_save_file_are_kept_within_what_exists(stored, kept):
    assert SaveState.from_dict({"upgrades": {"tank": stored}}).upgrades["tank"] == kept


def test_a_save_naming_a_missile_it_cannot_carry_says_so_in_the_log(caplog):
    with caplog.at_level(logging.WARNING):
        state = SaveState.from_dict({"missile": "arrow"})

    assert state.missile == mt.STANDARD and "arrow" in caplog.text


def test_the_bomber_flies_on_while_a_missile_shot_down_early_burns(app):
    # Arrange
    scene = PlayScene(app, 1)
    app.push(scene)
    scene._launch()
    for _ in range(60):
        scene.update(DT)
    scene._detonate(scene.missile.x, scene.missile.y, scene.missile.z, air_burst=True, shot_down=True)
    z, age = scene.bomber_z, scene.release_age

    # Act
    for _ in range(120):
        scene.update(DT)

    # Assert
    assert scene.bomber_z > z + 50.0 and scene.release_age == pytest.approx(age + 1.0, abs=0.02)
    assert release.bomber_pose(scene.level.spawn_alt, scene.bomber_z, scene.release_age).y > scene.level.spawn_alt + 3.0


def test_the_2d_view_shows_a_burst_for_every_bomblet_too(app):
    # Arrange
    app.save = _earned("swarm")
    scene = PlayScene(app, 1)
    app.push(scene)
    scene._detonate(scene.targets[0].x, 0.0, scene.targets[0].z, air_burst=False)

    # Act
    for _ in range(int(0.3 / DT)):
        scene.update(DT)
    bursts = [b for b in scene._billboards() if b.key == "explosion"]

    # Assert: the main one and at least the first bomblets, which have gone off by now
    assert len(bursts) >= 3


def test_moving_to_another_missile_clears_what_was_said_about_the_last_one(app):
    # Arrange
    scene = ArmouryScene(app)
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert scene.message

    # Act
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT))

    # Assert
    assert scene.message == ""
