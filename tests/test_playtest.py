"""The bot pilot is the game's play-tester: these keep it, and the levels it flies, honest."""
import pytest

from thunderbolt.data.levels import get_level
from thunderbolt.data.upgrades import compute_stats
from thunderbolt.save import SaveState
from tools import playtest as pt
from tools.pilot import plan_gates


@pytest.fixture(scope="module")
def app():
    from thunderbolt.app import App, AppOptions
    return App(AppOptions(gpu="off"))


def test_bot_destroys_the_first_target_with_a_stock_missile(app):
    app.save = SaveState()

    report = pt.fly_sortie(app, 1, seed=1000)

    assert report.success, report


def test_bot_threads_walls_and_balloons_with_a_mid_campaign_kit(app):
    app.save = SaveState(upgrades={"tank": 3, "control": 3, "engine": 2, "casing": 2, "blast": 3})

    reports = [pt.fly_sortie(app, 63, seed=63000 + i) for i in range(3)]

    assert sum(r.success for r in reports) >= 2, reports


def test_route_has_a_gate_for_every_ring_and_wall_row():
    level = get_level(96)
    rings = [h for h in level.hazards if h.kind == "ring"]
    wall_rows = {round(h.z, 1) for h in level.hazards if h.kind == "wall"}

    gates = plan_gates(level, cruise_alt=level.spawn_alt - 8.0)

    assert len([g for g in gates if g.kind == "ring"]) == len(rings)
    assert len([g for g in gates if g.kind in ("gap", "over")]) == len(wall_rows)
    assert [g.z for g in gates] == sorted(g.z for g in gates)


def test_shop_buys_the_warhead_before_the_armoured_sortie_arrives():
    armoured = next(n for n in range(1, 101) if get_level(n).min_warhead > 1)
    rich = SaveState(balance=5000)

    save = pt.shop(rich, armoured - 2)

    assert compute_stats(save.upgrades).warhead >= get_level(armoured).min_warhead


def test_level_ranges_parse():
    assert pt.parse_levels("1-3,10") == [1, 2, 3, 10]


def test_the_bot_takes_up_a_missile_as_soon_as_it_has_earned_it():
    # Arrange
    fresh = SaveState()
    earned, _ = fresh.with_level_result(10, 1500, 2)

    # Act / Assert: the Longbow unlocks after sortie 10
    assert pt.carry(fresh, "longbow").missile == "standard"
    assert pt.carry(earned, "longbow").missile == "longbow"


def test_asking_the_bot_to_carry_a_missile_that_does_not_exist_is_an_error():
    with pytest.raises(ValueError, match="no missile"):
        pt.carry(SaveState(), "death_star")


@pytest.mark.parametrize("missile", ["veteran"])
def test_bot_destroys_the_first_target_with_another_missile(app, missile):
    # Arrange
    app.save = pt.carry(SaveState(), missile)

    # Act
    reports = [pt.fly_sortie(app, 1, seed) for seed in range(3)]

    # Assert
    assert any(r.success for r in reports)
