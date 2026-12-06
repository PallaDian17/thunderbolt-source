from thunderbolt.data.levels import LEVEL_COUNT, get_level
from thunderbolt.data.upgrades import UPGRADE_BY_KEY
from thunderbolt.scenes.briefing import WARHEAD_LOOKAHEAD, upcoming_armour, warhead_cost


def first_armoured_level() -> int:
    return next(n for n in range(1, LEVEL_COUNT + 1) if get_level(n).min_warhead > 1)


def test_warns_a_few_sorties_before_armour_the_player_cannot_crack():
    armoured = first_armoured_level()

    warning = upcoming_armour(armoured - 2, warhead=1)

    assert warning == (armoured, get_level(armoured).min_warhead)


def test_no_armour_warning_when_the_warhead_is_already_good_enough():
    armoured = first_armoured_level()

    assert upcoming_armour(armoured - 2, warhead=3) is None


def test_no_armour_warning_when_the_armour_is_still_far_off():
    armoured = first_armoured_level()

    assert upcoming_armour(armoured - WARHEAD_LOOKAHEAD - 1, warhead=1) is None


def test_armour_warning_never_looks_past_the_last_sortie():
    assert upcoming_armour(LEVEL_COUNT, warhead=1) is None


def test_warhead_cost_covers_every_tier_still_to_buy():
    costs = UPGRADE_BY_KEY["warhead"].costs

    assert warhead_cost({}, 2) == costs[0]
    assert warhead_cost({}, 3) == costs[0] + costs[1]
    assert warhead_cost({"warhead": 1}, 3) == costs[1]
    assert warhead_cost({"warhead": 2}, 3) == 0
