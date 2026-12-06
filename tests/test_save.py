import json

import pytest

from thunderbolt import config
from thunderbolt.save import PurchaseError, SaveState, load_save, write_save


def test_first_clear_banks_the_whole_score_and_stars_never_go_down():
    state, pts = SaveState().with_level_result(1, 2000, 2)

    replayed, _ = state.with_level_result(1, 1500, 3)

    assert pts == 200 and state.balance == 200 and state.stars_for(1) == 2
    assert replayed.stars_for(1) == 3 and replayed.best_score(1) == 2000


def test_replaying_without_improving_still_banks_a_share():
    state, _ = SaveState().with_level_result(1, 2000, 2)

    state, pts = state.with_level_result(1, 1500, 2)

    assert pts == int(1500 * config.REPLAY_POINTS_FRACTION * config.POINTS_PER_SCORE)
    assert state.balance == 200 + pts


def test_beating_your_best_banks_the_improvement_in_full_plus_the_replay_share():
    state, _ = SaveState().with_level_result(1, 2000, 2)

    state, pts = state.with_level_result(1, 2600, 1)

    assert pts == int((600 + 2000 * config.REPLAY_POINTS_FRACTION) * config.POINTS_PER_SCORE)
    assert state.best_score(1) == 2600


def test_a_failed_sortie_banks_nothing():
    state, _ = SaveState().with_level_result(1, 2000, 2)

    state, pts = state.with_level_result(1, 0, 0)

    assert pts == 0 and state.balance == 200


def test_unlock_progression():
    state = SaveState()
    assert state.level_unlocked(1) and not state.level_unlocked(2)
    assert state.campaign_unlocked(1) and not state.campaign_unlocked(2)
    for level in range(1, 11):
        state, _ = state.with_level_result(level, 1000, 1)
    assert state.highest_unlocked_level() == 11
    assert state.campaign_unlocked(2)


def test_purchase_rules():
    state = SaveState(balance=200)
    state = state.with_purchase("blast")
    assert state.balance == 50 and state.upgrades["blast"] == 1
    with pytest.raises(PurchaseError):
        state.with_purchase("blast")
    with pytest.raises(PurchaseError):
        state.with_purchase("not-a-thing")
    maxed = SaveState(balance=10_000, upgrades={"cluster": 1})
    with pytest.raises(PurchaseError):
        maxed.with_purchase("cluster")


def test_round_trip_and_corrupt_file(tmp_path):
    path = tmp_path / "save.json"
    state = SaveState(balance=321, upgrades={"tank": 2}, best_scores={"3": 900}, stars={"3": 2})
    write_save(state, path)
    assert load_save(path) == state
    path.write_text("{not json", encoding="utf-8")
    assert load_save(path) == SaveState()
    path.write_text(json.dumps({"balance": -5}), encoding="utf-8")
    assert load_save(path) == SaveState()
    assert load_save(tmp_path / "missing.json") == SaveState()


def test_from_dict_drops_unknown_upgrades_and_clamps_stars():
    state = SaveState.from_dict({"balance": 5, "upgrades": {"tank": 1, "bogus": 9}, "stars": {"1": 7}})
    assert state.upgrades == {"tank": 1}
    assert state.stars_for(1) == 3
