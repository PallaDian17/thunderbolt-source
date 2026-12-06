"""The sortie's last seconds: what the scene records when the missile goes off, and how it watches the blast."""
import pytest

import math

from thunderbolt import config
from thunderbolt.render import camera
from thunderbolt.scenes import play_view
from thunderbolt.scenes.play import PHASE_BOOM, PlayScene


@pytest.fixture()
def scene(tmp_path, monkeypatch):
    monkeypatch.setenv("THUNDERBOLT_SAVE_DIR", str(tmp_path))
    from thunderbolt.app import App, AppOptions
    app = App(AppOptions(gpu="off"))
    play = PlayScene(app, 1)
    app.push(play)
    return play


def test_a_hit_records_the_explosion_the_renderer_draws(scene):
    # Arrange
    target = scene.targets[0]

    # Act
    scene._detonate(target.x, 0.0, target.z, air_burst=False)

    # Assert
    assert scene.phase == PHASE_BOOM and target.kind and scene.targets[0].destroyed
    assert scene.burst is not None and scene.blast_age == 0.0
    assert scene.blast == (target.x, 0.0, target.z, scene.burst.radius)
    assert scene.burst.radius == pytest.approx(scene.stats.blast_radius)


def test_a_missile_shot_down_is_framed_by_its_own_small_burst_not_a_full_warhead(scene):
    # Act
    scene._detonate(0.0, 80.0, 600.0, air_burst=True, shot_down=True)

    # Assert: the camera and the 2D billboard go by the burst that is drawn
    assert scene.burst.radius == pytest.approx(scene.stats.blast_radius * play_view.SHOT_DOWN_BLAST_SCALE)
    assert scene.blast[3] == pytest.approx(scene.burst.radius)


def test_the_blast_ages_and_the_camera_backs_away_while_it_burns(scene):
    # Arrange
    target = scene.targets[0]
    scene._detonate(target.x, 0.0, target.z, air_burst=False)
    vantage = camera.blast_vantage(scene.cam.yaw, scene.blast[:3], scene.blast[3], turns=False)
    off = lambda cam: math.dist((cam.x, cam.y, cam.z), (vantage.x, vantage.y, vantage.z))   # noqa: E731
    before = off(scene.cam)

    # Act
    for _ in range(60):
        scene._update_boom(config.FIXED_DT)

    # Assert: half a second in, the camera has covered most of the way to where it watches from
    assert scene.blast_age == pytest.approx(60 * config.FIXED_DT)
    assert off(scene.cam) < before * 0.5
