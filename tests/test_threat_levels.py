"""From level 6 on, every sortie has things that shoot back: gun nests, rocket launchers and planes."""
from __future__ import annotations

from thunderbolt.data import curves, threat_gen
from thunderbolt.data.bosses import BOSS_LEVELS, boss_level
from thunderbolt.data.generator import generate_level
from thunderbolt.data.levels import all_levels, get_level



def _count(level, kind: str) -> int:
    return sum(1 for h in level.hazards if h.kind == kind)


def test_the_first_five_levels_have_nothing_that_shoots_back():
    for n in range(1, curves.THREATS_FROM_LEVEL):
        assert get_level(n).hazards == (), f"level {n}"


def test_from_level_six_every_level_has_guns_and_a_plane():
    for level in all_levels():
        if level.id < curves.THREATS_FROM_LEVEL:
            continue
        for kind in ("gun_nest", "fighter"):
            assert _count(level, kind) >= 1, f"level {level.id} has no {kind}"


def test_only_a_level_that_is_all_rings_goes_without_a_rocket_launcher():
    # Arrange / Act
    without = [level for level in all_levels()
               if level.id >= curves.THREATS_FROM_LEVEL and _count(level, "rocket_site") == 0]

    # Assert: a few ring galleries at most, and never an open level
    assert len(without) <= 5
    assert all(_count(level, "ring") >= 4 for level in without)


def test_boss_levels_get_them_too_and_keep_what_they_had():
    for n in BOSS_LEVELS:
        authored = [h for h in boss_level(n)["hazards"]]
        level = get_level(n)
        assert len(level.hazards) > len(authored)
        assert [h.kind for h in level.hazards[:len(authored)]] == [h["kind"] for h in authored]


def test_there_are_never_fewer_of_them_on_a_later_level():
    for count in (curves.gun_nest_count, curves.rocket_site_count, curves.plane_count):
        numbers = [count(d) for d in range(1, 101)]
        assert all(later >= earlier for earlier, later in zip(numbers, numbers[1:]))
        assert numbers[4] == 0 and numbers[5] >= 1 and numbers[-1] > numbers[5]


def test_the_guns_shoot_straighter_on_later_levels_but_never_like_snipers():
    assert curves.gun_spread(6) > curves.gun_spread(100) >= 3.0


def test_the_same_level_always_has_the_same_threats():
    assert generate_level(37) == generate_level(37)
    assert threat_gen.with_threats(boss_level(40), 40) == threat_gen.with_threats(boss_level(40), 40)


def test_adding_threats_leaves_the_level_it_was_given_alone():
    # Arrange
    authored = boss_level(20)
    before = list(authored["hazards"])

    # Act
    threat_gen.with_threats(authored, 20)

    # Assert
    assert authored["hazards"] == before


def test_nests_and_launchers_stand_inside_the_level_near_the_run_in():
    for level in all_levels():
        for h in level.hazards:
            if h.kind == "gun_nest":
                assert threat_gen.NEST_START_M <= h.z <= level.length - threat_gen.NEST_END_CLEAR_M, f"level {level.id}"
                assert abs(h.x) <= threat_gen.NEST_SIDE_M and h.rate > 0 and h.spread >= 3.0
            if h.kind == "rocket_site":
                assert h.z <= level.length - threat_gen.SITE_END_CLEAR_M, f"level {level.id}"
                assert abs(h.x) <= threat_gen.SITE_SIDE_M


def test_a_rocket_never_arrives_where_the_missile_is_threading_a_wall_or_a_ring():
    for level in all_levels():
        gates = [h.z for h in level.hazards if h.kind in ("wall", "ring")]
        for site in (h for h in level.hazards if h.kind == "rocket_site"):
            lo, hi = site.z - threat_gen.MEETING_FROM_M, site.z - threat_gen.MEETING_TO_M
            assert not any(lo <= z <= hi for z in gates), f"level {level.id}: launcher at {site.z}"


def test_after_dodging_a_rocket_there_is_room_to_line_up_the_next_ring():
    for level in all_levels():
        rings = [h.z for h in level.hazards if h.kind == "ring"]
        for site in (h for h in level.hazards if h.kind == "rocket_site"):
            lo, hi = site.z - threat_gen.MEETING_FROM_M, site.z + threat_gen.RING_RECOVER_M
            assert not any(lo <= z <= hi for z in rings), f"level {level.id}: launcher at {site.z}"


def test_two_launchers_never_stand_so_close_that_their_rockets_arrive_together():
    for level in all_levels():
        sites = sorted(h.z for h in level.hazards if h.kind == "rocket_site")
        assert all(b - a >= threat_gen.SITE_SPACING_M for a, b in zip(sites, sites[1:])), f"level {level.id}"


def test_a_campaign_that_already_had_fighters_keeps_its_own():
    # Level 75 is in the Pacific campaign, whose fighters were there before
    assert _count(get_level(75), "fighter") == curves.fighter_count(75)


def test_a_level_too_short_to_stand_them_in_gets_none():
    # Arrange: shorter than the clear run every level starts with
    stub = {"length": 500.0, "hazards": []}

    # Act / Assert
    assert threat_gen.threats_for(stub, 60) == []
