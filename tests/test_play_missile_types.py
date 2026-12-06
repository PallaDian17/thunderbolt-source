"""In the air: the missile that is carried is the one drawn, a cluster hit bursts all round, and a new missile is announced."""
from __future__ import annotations

import math

import pytest

from thunderbolt.data.missiles import MISSILES, missile_type
from thunderbolt.save import SaveState, missiles_unlocked_between
from thunderbolt.scenes import play_view
from thunderbolt.scenes.debrief import DebriefScene
from thunderbolt.scenes.play import PlayScene
from thunderbolt.world import collision as col
from thunderbolt.world.scoring import SortieFacts, compute_score


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("THUNDERBOLT_SAVE_DIR", str(tmp_path))
    from thunderbolt.app import App, AppOptions
    return App(AppOptions(gpu="off"))


def _flying(app, missile: str, level: int = 1) -> PlayScene:
    cleared, _ = SaveState().with_level_result(max(1, missile_type(missile).unlock_after), 1500, 2)
    app.save = cleared.with_missile(missile)
    scene = PlayScene(app, level)
    app.push(scene)
    return scene


def _result(success: bool):
    facts = SortieFacts(primary_destroyed=success, primary_distance=2.0, blast_radius=18.0, secondaries_destroyed=0,
                        fuel_left=4.0, close_calls=0, nostrike_hits=0, decoy_hit=False, missile_destroyed=False,
                        armour_blocked=False, par=1000)
    return compute_score(facts), facts


@pytest.mark.parametrize("missile", MISSILES, ids=lambda m: m.key)
def test_the_missile_that_is_carried_is_the_one_drawn(app, missile):
    # Arrange
    scene = _flying(app, missile.key)

    # Act
    drawn = play_view._missile(scene)

    # Assert
    assert [d.key for d in drawn] == [missile.model]


def test_a_cluster_hit_on_the_ground_bursts_once_for_every_bomblet(app):
    # Arrange
    scene = _flying(app, "swarm")
    target = scene.targets[0]

    # Act
    scene._detonate(target.x, 0.0, target.z, air_burst=False)

    # Assert: a ring of small bursts on the ground round the main one
    ring = col.CLUSTER_OFFSET_M * scene.stats.bomblet_spread
    assert len(scene.bomblets) == scene.stats.bomblets == 6
    for burst in scene.bomblets:
        assert math.hypot(burst.x - target.x, burst.z - target.z) == pytest.approx(ring)
        assert burst.y == 0.0 and burst.radius == pytest.approx(scene.burst.radius * col.CLUSTER_RADIUS_MULT)


def test_the_bomblets_go_off_one_after_another_not_all_at_once(app):
    # Arrange
    scene = _flying(app, "swarm")
    scene._detonate(scene.targets[0].x, 0.0, scene.targets[0].z, air_burst=False)

    # Act
    scene.blast_age = play_view.BOMBLET_RIPPLE_S * 0.5
    at_first = len(play_view.blast_rows(scene))
    scene.blast_age = play_view.BOMBLET_RIPPLE_S * 3.5
    part_way = len(play_view.blast_rows(scene))
    scene.blast_age = play_view.BOMBLET_RIPPLE_S * 10.0
    all_off = len(play_view.blast_rows(scene))

    # Assert
    assert at_first < part_way < all_off


def test_the_camera_backs_off_far_enough_to_see_the_whole_ring(app):
    # Arrange
    scene = _flying(app, "swarm")

    # Act
    scene._detonate(scene.targets[0].x, 0.0, scene.targets[0].z, air_burst=False)

    # Assert
    ring = col.CLUSTER_OFFSET_M * scene.stats.bomblet_spread
    assert scene.blast[3] >= ring + scene.bomblets[0].radius


@pytest.mark.parametrize("how", [dict(air_burst=True, shot_down=True), dict(air_burst=True, overshoot=True)])
def test_a_cluster_missile_that_never_reaches_the_ground_throws_no_bomblets(app, how):
    # Arrange
    scene = _flying(app, "swarm")

    # Act
    scene._detonate(0.0, 80.0, 600.0, **how)

    # Assert
    assert scene.bomblets == ()


def test_a_missile_without_bomblets_makes_one_burst(app):
    # Arrange
    scene = _flying(app, "hammer")

    # Act
    scene._detonate(scene.targets[0].x, 0.0, scene.targets[0].z, air_burst=False)

    # Assert
    assert scene.bomblets == () and scene.blast[3] == pytest.approx(scene.burst.radius)


def test_clearing_a_sortie_says_which_missiles_it_opened():
    # Arrange
    gate = missile_type("longbow").unlock_after
    before = SaveState()
    after, _ = before.with_level_result(gate, 1500, 2)

    # Act / Assert
    assert [m.key for m in missiles_unlocked_between(before, after)] == ["longbow"]
    assert missiles_unlocked_between(after, after) == ()


def test_the_debrief_announces_a_missile_the_sortie_unlocked_and_only_the_first_time(app):
    # Arrange
    gate = missile_type("longbow").unlock_after
    result, facts = _result(success=True)

    # Act
    first = DebriefScene(app, gate, result, facts)
    app.push(first)
    again = DebriefScene(app, gate, result, facts)
    app.push(again)

    # Assert
    assert [m.key for m in first.new_missiles] == ["longbow"] and again.new_missiles == ()
    first.draw(app.canvas)


def test_a_failed_sortie_unlocks_nothing(app):
    # Arrange
    result, facts = _result(success=False)

    # Act
    debrief = DebriefScene(app, missile_type("longbow").unlock_after, result, facts)
    app.push(debrief)

    # Assert
    assert debrief.new_missiles == ()
