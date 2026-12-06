"""The missiles to choose from: what each is for, when it is unlocked, and how upgrades sit on top of it."""
from __future__ import annotations

import pytest

from thunderbolt.config import BASE_STATS
from thunderbolt.data import missiles as mt
from thunderbolt.data.upgrades import compute_stats
from thunderbolt.save import LockedMissileError, SaveState
from thunderbolt.world import collision as col
from thunderbolt.world.level import level_from_dict
from thunderbolt.world.targets import build_targets

OTHERS = [m for m in mt.MISSILES if m.key != mt.STANDARD]


def _base(key: str):
    return mt.missile_type(key).base


def _reach(stats) -> float:
    return stats.fuel * stats.speed


# --- the set ------------------------------------------------------------------------------
def test_there_are_several_missiles_each_with_a_name_and_a_reason_to_pick_it():
    assert len(mt.MISSILES) >= 5
    assert len({m.key for m in mt.MISSILES}) == len(mt.MISSILES)
    assert all(m.name and m.role and m.blurb for m in mt.MISSILES)


def test_the_standard_missile_is_the_one_the_game_always_had():
    assert _base(mt.STANDARD) == BASE_STATS and mt.missile_type(mt.STANDARD).unlock_after == 0


@pytest.mark.parametrize("missile", OTHERS, ids=lambda m: m.key)
def test_no_missile_is_better_than_the_standard_one_at_everything(missile):
    # Arrange
    b, s = missile.base, BASE_STATS
    better = [b.speed > s.speed, _reach(b) > _reach(s), b.turn_rate > s.turn_rate, b.blast_radius > s.blast_radius,
              b.damage > s.damage, b.health > s.health, b.bomblets > s.bomblets]
    worse = [b.speed < s.speed, _reach(b) < _reach(s), b.turn_rate < s.turn_rate, b.blast_radius < s.blast_radius,
             b.damage < s.damage, b.health < s.health]

    # Assert: something to gain and something to give up
    assert any(better) and any(worse)


def test_the_old_missile_is_the_slowest_and_the_toughest():
    assert _base("veteran").speed == min(m.base.speed for m in mt.MISSILES)
    assert _base("veteran").health == max(m.base.health for m in mt.MISSILES)


def test_the_long_range_missile_flies_furthest_and_glides_best():
    assert _reach(_base("longbow")) == max(_reach(m.base) for m in mt.MISSILES)
    assert _reach(_base("longbow")) > _reach(BASE_STATS) * 1.5
    assert _base("longbow").glide_ratio == max(m.base.glide_ratio for m in mt.MISSILES)


def test_the_heavy_missile_hits_hardest_and_cracks_armour_as_it_comes():
    hammer = _base("hammer")
    assert hammer.blast_radius == max(m.base.blast_radius for m in mt.MISSILES)
    assert hammer.damage == max(m.base.damage for m in mt.MISSILES)
    assert hammer.warhead == 2


def test_only_the_cluster_missile_carries_bomblets_as_it_comes():
    assert [m.key for m in mt.MISSILES if m.base.bomblets > 0] == ["swarm"]
    assert _base("swarm").bomblets >= 5 and _base("swarm").bomblet_spread > 1.5


def test_the_new_generation_missile_is_the_fastest_and_sharpest_and_has_its_electronics_built_in():
    arrow = _base("arrow")
    assert arrow.speed == max(m.base.speed for m in mt.MISSILES)
    assert arrow.turn_rate == max(m.base.turn_rate for m in mt.MISSILES)
    assert arrow.target_lock and arrow.radar and arrow.wind_mult < 1.0


def test_asking_for_a_missile_that_does_not_exist_is_an_error():
    with pytest.raises(ValueError, match="no missile"):
        mt.missile_type("death_star")


# --- upgrades on top ------------------------------------------------------------------------
def test_with_no_missile_named_upgrades_build_on_the_standard_one():
    assert compute_stats({}) == BASE_STATS
    assert mt.loadout_stats({"tank": 2}) == compute_stats({"tank": 2})


def test_upgrades_add_to_whichever_missile_is_carried():
    # Arrange / Act
    plain, tanked = mt.loadout_stats({}, "longbow"), mt.loadout_stats({"tank": 2, "control": 1}, "longbow")

    # Assert
    assert tanked.fuel == pytest.approx(plain.fuel + 17.6)
    assert tanked.turn_rate == pytest.approx(plain.turn_rate + 4.6)
    assert tanked.blast_radius == plain.blast_radius


def test_a_warhead_is_never_better_than_armour_piercing():
    assert mt.loadout_stats({"warhead": 2}, "hammer").warhead == 3
    assert mt.loadout_stats({"warhead": 2}, "standard").warhead == 3


def test_what_a_missile_has_built_in_does_not_need_buying_again():
    # Arrange / Act
    arrow = mt.loadout_stats({}, "arrow")
    swarm, more = mt.loadout_stats({}, "swarm"), mt.loadout_stats({"cluster": 1}, "swarm")

    # Assert
    assert arrow.target_lock and arrow.radar
    assert more.bomblets == swarm.bomblets + 2 and mt.loadout_stats({"cluster": 1}).bomblets == 2


# --- unlocking and choosing -------------------------------------------------------------------
def test_a_new_player_already_has_a_choice():
    # Arrange / Act
    open_now = [m.key for m in mt.MISSILES if SaveState().missile_unlocked(m.key)]

    # Assert
    assert mt.STANDARD in open_now and 2 <= len(open_now) < len(mt.MISSILES)


def test_missiles_unlock_as_the_campaign_goes_on():
    # Arrange
    gates = sorted({m.unlock_after for m in mt.MISSILES})
    longbow = mt.missile_type("longbow")
    cleared = SaveState(stars={str(n): 1 for n in range(1, longbow.unlock_after + 1)})

    # Assert: several different gates, each a level that exists, and clearing it opens the missile
    assert len(gates) >= 4 and gates[0] == 0 and gates[-1] <= 100
    assert not SaveState().missile_unlocked("longbow") and cleared.missile_unlocked("longbow")


def test_the_save_remembers_which_missile_is_carried():
    # Arrange
    save = SaveState()

    # Act
    chosen = save.with_missile("veteran")

    # Assert: a new state, the old one left alone, and it survives being written and read
    assert save.missile == mt.STANDARD and chosen.missile == "veteran"
    assert SaveState.from_dict(chosen.to_dict()).missile == "veteran"


def test_a_locked_missile_cannot_be_carried():
    with pytest.raises(LockedMissileError, match="sortie"):
        SaveState().with_missile("arrow")
    with pytest.raises(ValueError, match="no missile"):
        SaveState().with_missile("death_star")


@pytest.mark.parametrize("stored", [{}, {"missile": "death_star"}, {"missile": 7}])
def test_an_old_or_odd_save_file_falls_back_to_the_standard_missile(stored):
    assert SaveState.from_dict({"balance": 10, **stored}).missile == mt.STANDARD


def test_a_save_that_names_a_missile_not_yet_earned_falls_back_too():
    assert SaveState.from_dict({"missile": "arrow"}).missile == mt.STANDARD


# --- bomblets ---------------------------------------------------------------------------------
def _field(points: list[tuple[float, float]]):
    targets = [{"kind": "depot", "x": 0, "z": 1000, "primary": True, "hp": 50.0}]
    targets += [{"kind": "truck", "x": x, "z": z, "hp": 50.0} for x, z in points]
    return build_targets(level_from_dict({"id": 1, "campaign": 1, "index": 1, "length": 1000, "targets": targets}))


def test_two_bomblets_land_either_side_of_the_main_charge():
    right, left = col.bomblet_offsets(2, 1.0)
    assert right == pytest.approx((col.CLUSTER_OFFSET_M, 0.0)) and left == pytest.approx((-col.CLUSTER_OFFSET_M, 0.0))
    assert col.bomblet_offsets(0, 1.0) == ()


def test_many_bomblets_land_in_a_ring_as_wide_as_their_spread():
    # Arrange / Act
    ring = col.bomblet_offsets(6, 2.0)

    # Assert
    assert len(ring) == 6 and len({(round(x, 3), round(z, 3)) for x, z in ring}) == 6
    assert all((x * x + z * z) ** 0.5 == pytest.approx(col.CLUSTER_OFFSET_M * 2.0) for x, z in ring)


def test_a_bomblet_count_or_spread_that_makes_no_sense_is_an_error():
    with pytest.raises(ValueError):
        col.bomblet_offsets(-1, 1.0)
    with pytest.raises(ValueError):
        col.bomblet_offsets(3, 0.0)


def test_the_cluster_missile_wrecks_things_spread_far_wider_than_its_own_blast():
    # Arrange: trucks standing where the bomblets of the cluster missile come down
    swarm = _base("swarm")
    trucks = [(x, 1000.0 + z) for x, z in col.bomblet_offsets(swarm.bomblets, swarm.bomblet_spread)]
    targets = _field(trucks)
    single = col.apply_blast(targets, 0.0, 1000.0, swarm.blast_radius, swarm.damage, swarm.warhead)

    # Act
    cluster = col.apply_cluster(targets, 0.0, 1000.0, swarm.blast_radius, swarm)

    # Assert: the main charge alone gets the depot; with the bomblets, every truck too
    assert [t.kind for t in single.destroyed] == ["depot"]
    assert len(cluster.destroyed) == 1 + len(trucks)
    assert all(t.destroyed for t in cluster.targets)
    assert cluster.primary_distance == single.primary_distance


def test_a_missile_without_bomblets_makes_one_blast():
    # Arrange
    targets = _field([(20.0, 1000.0)])

    # Act / Assert
    assert col.apply_cluster(targets, 0.0, 1000.0, 18.0, BASE_STATS) == col.apply_blast(targets, 0.0, 1000.0, 18.0,
                                                                                         BASE_STATS.damage, 1)


def test_nothing_is_counted_twice_when_two_bomblets_reach_the_same_thing():
    # Arrange: one truck between two bomblets, and a protected building in reach of both
    stats = mt.loadout_stats({"cluster": 1})
    targets = build_targets(level_from_dict({"id": 1, "campaign": 1, "index": 1, "length": 1000, "targets": [
        {"kind": "depot", "x": 0, "z": 1000, "primary": True, "hp": 50.0},
        {"kind": "hospital", "x": 0, "z": 1012, "nostrike": True, "hp": 500.0}]}))

    # Act
    result = col.apply_cluster(targets, 0.0, 1000.0, 18.0, stats)

    # Assert
    assert len(result.nostrike_hit) == 1 and len(result.destroyed) == 1
