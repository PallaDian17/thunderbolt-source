import pytest

from thunderbolt.config import BASE_STATS
from thunderbolt.data.upgrades import UPGRADES, UPGRADE_BY_KEY, compute_stats, next_cost, upgrades_in_tree


def test_every_tree_has_upgrades_and_costs_rise():
    for tree in ("power", "fuel", "nav"):
        assert upgrades_in_tree(tree)
    for upgrade in UPGRADES:
        assert all(b > a for a, b in zip(upgrade.costs, upgrade.costs[1:]))


def test_no_upgrades_gives_base_stats():
    assert compute_stats({}) == BASE_STATS


def test_tiers_improve_the_right_stats():
    stats = compute_stats({"tank": 5, "control": 5, "gyro": 3, "warhead": 2, "casing": 2})
    assert stats.fuel == pytest.approx(60.0)
    assert stats.turn_rate == pytest.approx(47.0)
    assert stats.climb_rate == pytest.approx(37.0)
    assert stats.wind_mult == pytest.approx(0.3, abs=0.01)
    assert stats.warhead == 3
    assert stats.health == pytest.approx(200.0)


def test_next_cost_follows_tier_and_is_none_when_maxed():
    assert next_cost({}, "blast") == 150
    assert next_cost({"blast": 2}, "blast") == 700
    assert next_cost({"blast": 5}, "blast") is None
    assert UPGRADE_BY_KEY["cluster"].max_tier == 1
