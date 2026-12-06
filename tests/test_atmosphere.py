import pytest

from thunderbolt.gpu import atmosphere as A
from thunderbolt.world.level import Weather


def test_clear_weather_sees_several_kilometres():
    assert A.visual_range(Weather(fog=650.0)) > 5000.0


def test_fog_and_snow_close_the_view_in_but_never_to_nothing():
    clear = A.visual_range(Weather(fog=400.0))
    fog = A.visual_range(Weather(fog=400.0, precipitation="fog"))
    snow = A.visual_range(Weather(fog=400.0, precipitation="snow"))

    assert fog < snow < clear
    assert A.visual_range(Weather(fog=50.0, precipitation="fog")) == A.MIN_VISUAL_RANGE_M


def test_haze_grows_with_distance_and_is_nearly_total_at_the_visual_range():
    near = A.haze_amount(200.0, 4000.0)
    far = A.haze_amount(2000.0, 4000.0)
    limit = A.haze_amount(4000.0, 4000.0)

    assert 0.0 < near < far < limit
    assert limit == pytest.approx(0.95, abs=0.01)
    assert A.haze_amount(0.0, 4000.0) == 0.0


def test_peaks_show_through_haze_that_hides_the_valley_floor():
    valley = A.haze_amount(3000.0, 4000.0, eye_y=80.0, point_y=0.0)
    peak = A.haze_amount(3000.0, 4000.0, eye_y=80.0, point_y=600.0)

    assert peak < valley


def test_target_is_reported_hidden_only_when_haze_really_covers_it():
    foggy = Weather(fog=300.0, precipitation="fog")

    assert A.target_visible(300.0, foggy, eye_y=80.0)
    assert not A.target_visible(1400.0, foggy, eye_y=80.0)
    assert A.target_visible(3000.0, Weather(fog=650.0), eye_y=80.0)
