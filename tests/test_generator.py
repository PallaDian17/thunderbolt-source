import pytest

from thunderbolt import config
from thunderbolt.config import BASE_STATS
from thunderbolt.data import curves
from thunderbolt.data.bosses import BOSS_LEVELS
from thunderbolt.data.campaigns import CAMPAIGNS, campaign_for_level
from thunderbolt.data.generator import generate_level
from thunderbolt.data.levels import all_levels, get_level
from thunderbolt.data.upgrades import compute_stats

THREAT_KINDS = frozenset({"gun_nest", "rocket_site", "fighter"})   # these arrive in every campaign from level 6

# Tank tier a player is expected to own by each campaign (used for the reachability check).
EXPECTED_TANK_TIER = {1: 0, 2: 0, 3: 1, 4: 1, 5: 2, 6: 2, 7: 3, 8: 3, 9: 4, 10: 4}


def reach(stats) -> float:
    thrust = stats.fuel * stats.speed * 0.78          # allow for steering burn
    glide = config.RELEASE_ALTITUDE_M * 0.6 * stats.glide_ratio
    return thrust + glide + config.RELEASE_FALL_TIME_S * stats.speed * 0.65


def test_all_100_levels_validate_and_are_deterministic():
    levels = all_levels()
    assert len(levels) == 100
    assert [lv.id for lv in levels] == list(range(1, 101))
    assert generate_level(37) == generate_level(37)
    assert generate_level(37) != generate_level(38)


def test_difficulty_rises_monotonically():
    idx = [curves.difficulty_index(d) for d in range(1, 101)]
    assert all(b >= a for a, b in zip(idx, idx[1:]))
    assert curves.flak_count(10) == 0 and curves.flak_count(11) >= 1
    assert curves.mover_speed(10) == 0 and curves.mover_speed(100) == 35.0


def test_every_level_is_reachable_with_the_expected_upgrades():
    for lv in all_levels():
        stats = compute_stats({"tank": EXPECTED_TANK_TIER[lv.campaign]})
        assert lv.length < reach(stats), f"level {lv.id}: {lv.length} m beyond reach {reach(stats):.0f}"


def test_first_levels_have_one_static_target_and_only_the_threats_that_shoot_back():
    for n in range(1, 10):
        lv = get_level(n)
        assert {h.kind for h in lv.hazards} <= THREAT_KINDS
        assert lv.primary.move is None
        assert sum(1 for t in lv.targets if t.primary) == 1


def test_campaign_hazard_whitelist_is_respected():
    for lv in all_levels():
        c = campaign_for_level(lv.id)
        for h in lv.hazards:
            assert h.kind in c.hazards or h.kind in THREAT_KINDS, f"level {lv.id} uses {h.kind} outside campaign {c.number}"


def test_bosses_are_flagged_and_gated_correctly():
    for n in BOSS_LEVELS:
        lv = get_level(n)
        assert lv.boss and lv.index == 10
        assert lv.briefing and lv.debrief
        assert lv.min_warhead > lv.primary.armour
    assert get_level(50).primary.kind == "battleship" and get_level(50).min_warhead == 2
    assert get_level(100).primary.armour == 2 and get_level(100).min_warhead == 3
    rings = [h for h in get_level(100).hazards if h.kind == "ring"]
    assert len(rings) >= 10 and rings[0].radius > rings[-1].radius


def test_every_level_has_briefing_text_and_primary_label():
    for lv in all_levels():
        assert lv.briefing.strip(), f"level {lv.id} has no briefing"
        assert lv.primary.label
    assert len(CAMPAIGNS) == 10 and all(c.intro for c in CAMPAIGNS)


def test_hazards_sit_inside_the_level():
    for lv in all_levels():
        for h in lv.hazards:
            assert 0 < h.z <= lv.length + 10, f"level {lv.id}: {h.kind} at z={h.z}"
            assert abs(h.x) <= lv.half_width + 200


# --- fairness of obstacle placement ----------------------------------------------------------
def wall_rows(lv):
    rows = {}
    for h in lv.hazards:
        if h.kind == "wall":
            rows.setdefault(h.z, []).append(h)
    out = []
    for z, row in sorted(rows.items()):
        row = sorted(row, key=lambda w: w.x)
        gap_left, gap_right = row[0].x + row[0].width / 2, row[1].x - row[1].width / 2
        out.append((z, (gap_left + gap_right) / 2, gap_right - gap_left))
    return out


def generated_levels():
    return [lv for lv in all_levels() if not lv.boss]


def test_final_approach_is_clear_of_walls_and_balloons():
    for lv in generated_levels():
        for h in lv.hazards:
            if h.kind == "wall":
                assert h.z <= lv.length - 440, f"level {lv.id}: wall {lv.length - h.z:.0f} m before the target"
            if h.kind == "balloon":
                assert h.z <= lv.length - 340, f"level {lv.id}: balloon {lv.length - h.z:.0f} m before the target"


def test_consecutive_wall_gaps_can_be_threaded():
    for lv in generated_levels():
        rows = wall_rows(lv)
        for (z0, x0, _), (z1, x1, _) in zip(rows, rows[1:]):
            assert z1 - z0 >= 200, f"level {lv.id}: wall rows only {z1 - z0:.0f} m apart"
            assert abs(x1 - x0) <= 0.16 * (z1 - z0), f"level {lv.id}: gap jumps {abs(x1 - x0):.0f} m in {z1 - z0:.0f} m"
        for _, _, width in rows:
            assert width >= 30


def test_rings_are_spaced_to_fly_and_kept_clear_of_other_obstacles():
    for lv in generated_levels():
        rings = sorted((h for h in lv.hazards if h.kind == "ring"), key=lambda h: h.z)
        if not rings:
            continue
        for a, b in zip(rings, rings[1:]):
            assert b.z - a.z >= 220
            assert abs(b.x - a.x) <= 18 and abs(b.y - a.y) <= 12
        assert all(r.y - r.radius >= 14 for r in rings), f"level {lv.id}: ring scrapes the ground"
        assert lv.length - rings[-1].z >= 280
        zone = (rings[0].z - 150, rings[-1].z + 50)
        for h in lv.hazards:
            if h.kind in ("wall", "balloon"):
                assert not zone[0] <= h.z <= zone[1], f"level {lv.id}: {h.kind} inside the ring run"


def test_no_strike_buildings_can_be_spared_by_an_accurate_hit():
    for lv in generated_levels():
        primary = lv.primary
        for t in lv.targets:
            if t.nostrike:
                assert abs(t.x - primary.x) >= 50, f"level {lv.id}: {t.kind} only {abs(t.x - primary.x):.0f} m away"


def test_flak_never_becomes_a_sniper():
    assert curves.flak_spread(100) >= 10.0
    assert curves.flak_spread(11) > curves.flak_spread(100)
    for lv in all_levels():
        for h in lv.hazards:
            if h.kind.startswith("flak"):
                assert h.spread >= 9.0, f"level {lv.id}: flak spread {h.spread}"


def test_no_balloon_sits_in_the_lane_through_a_wall_gap():
    from thunderbolt.data import generator as gen

    for level in all_levels():
        n = level.id
        walls = [{"x": h.x, "z": h.z, "width": h.width} for h in level.hazards if h.kind == "wall"]
        if level.boss or not walls:
            continue
        gaps = gen._gap_spans(walls)

        plugged = [h for h in level.hazards if h.kind == "balloon" and gen._plugs_a_gap(h.x, h.z, gaps)]

        assert not plugged, f"level {n}: balloon in a gap lane {plugged}"


def test_balloons_never_form_a_clump_and_rings_vary_in_height():
    from thunderbolt.data import generator as gen

    for level in all_levels():
        if level.boss:
            continue
        balloons = [h for h in level.hazards if h.kind == "balloon"]
        for i, a in enumerate(balloons):
            for b in balloons[i + 1:]:
                assert abs(a.z - b.z) >= gen.BALLOON_CLUMP_Z_M or abs(a.x - b.x) >= gen.BALLOON_CLUMP_X_M, \
                    f"level {level.id}: balloons clump at z={a.z:.0f}"
        rings = [h for h in level.hazards if h.kind == "ring"]
        if len(rings) >= 4:
            assert len({round(r.y) for r in rings}) > 1, f"level {level.id}: every ring at the same height"
