import pytest

from thunderbolt.world.level import LevelError, level_from_dict


def minimal(**over):
    d = {"id": 1, "campaign": 1, "index": 1, "length": 1200,
         "targets": [{"kind": "depot", "x": 0, "z": 1200, "primary": True}]}
    d.update(over)
    return d


def test_minimal_level_round_trips():
    lvl = level_from_dict(minimal())
    assert lvl.primary.kind == "depot" and lvl.length == 1200
    again = level_from_dict(lvl.to_dict())
    assert again == lvl


def test_validation_errors_are_specific():
    with pytest.raises(LevelError, match="primary"):
        level_from_dict(minimal(targets=[{"kind": "depot", "x": 0, "z": 10}]))
    with pytest.raises(LevelError, match="unknown target kind"):
        level_from_dict(minimal(targets=[{"kind": "zeppelin", "x": 0, "z": 10, "primary": True}]))
    with pytest.raises(LevelError, match="length"):
        level_from_dict(minimal(length=-3))
    with pytest.raises(LevelError, match="time_of_day"):
        level_from_dict(minimal(weather={"time_of_day": "midnight"}))
    with pytest.raises(LevelError, match="hazards\\[0\\]"):
        level_from_dict(minimal(hazards=[{"kind": "flak_heavy", "x": 0}]))


def test_moving_target_and_hazards_parse():
    lvl = level_from_dict(minimal(
        targets=[{"kind": "truck", "x": 0, "z": 900, "primary": True, "move": {"speed": 8, "range_x": 30}}],
        hazards=[{"kind": "balloon", "x": 5, "z": 400, "height": 60},
                 {"kind": "flak_heavy", "x": 0, "z": 700, "rate": 1.0, "spread": 8, "radius": 5}],
        props=[{"kind": "palm", "x": 40, "z": 300}]))
    assert lvl.primary.move.speed == 8
    assert lvl.hazards[0].height == 60 and lvl.hazards[1].rate == 1.0
    assert lvl.props[0].kind == "palm"
