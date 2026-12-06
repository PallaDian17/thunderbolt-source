"""The pacer trades picture lines for a steady frame rate, and must not flap between settings."""
from __future__ import annotations

import pytest

from thunderbolt.gpu import pacing as P

ON_TIME_S = 1.0 / 60.0
LATE_S = 2.0 / 60.0


def _run(pacer: P.Pacer, frames: int, frame_s: float) -> P.Pacer:
    for _ in range(frames):
        pacer = P.observe(pacer, frame_s)
    return pacer


def _run_window(pacer: P.Pacer, late_frames: int) -> P.Pacer:
    pacer = _run(pacer, late_frames, LATE_S)
    return _run(pacer, P.WINDOW_FRAMES - late_frames, ON_TIME_S)


def test_a_new_pacer_draws_the_most_lines():
    # Arrange / Act
    pacer = P.Pacer()

    # Assert
    assert pacer.lines == P.LINE_STEPS[0]


def test_steady_frames_keep_the_full_picture():
    # Arrange
    pacer = P.Pacer()

    # Act
    pacer = _run(pacer, P.WINDOW_FRAMES * 5, ON_TIME_S)

    # Assert
    assert pacer.lines == P.LINE_STEPS[0]


def test_a_window_with_many_late_frames_drops_one_step():
    # Arrange
    pacer = P.Pacer()

    # Act
    pacer = _run_window(pacer, P.LATE_LIMIT)

    # Assert
    assert pacer.lines == P.LINE_STEPS[1]


def test_one_hitch_in_a_window_changes_nothing():
    # Arrange
    pacer = P.Pacer()

    # Act
    pacer = _run_window(pacer, 1)

    # Assert
    assert pacer.lines == P.LINE_STEPS[0]


def _descend_to_the_floor(pacer: P.Pacer) -> P.Pacer:
    for _ in range(len(P.LINE_STEPS) - 1):
        pacer = _run_window(pacer, P.WINDOW_FRAMES)
    return pacer


def test_the_pacer_never_goes_below_the_last_step():
    # Arrange: every step down was needed, and the last one helped without curing it
    pacer = _descend_to_the_floor(P.Pacer())
    still_slow = P.WINDOW_FRAMES // 4

    # Act
    for _ in range(3):
        pacer = _run_window(pacer, still_slow)

    # Assert
    assert pacer.lines == P.LINE_STEPS[-1]


def test_lines_are_given_back_when_fewer_lines_change_nothing():
    # Arrange: frames stay just as late all the way down, so resolution is not what is slow
    pacer = _descend_to_the_floor(P.Pacer())

    # Act
    pacer = _run_window(pacer, P.WINDOW_FRAMES)

    # Assert
    assert pacer.lines == P.LINE_STEPS[0]


def test_after_giving_lines_back_the_pacer_holds_instead_of_sinking_again():
    # Arrange
    pacer = _run_window(_descend_to_the_floor(P.Pacer()), P.WINDOW_FRAMES)

    # Act
    for _ in range(P.HOLD_WINDOWS - 1):
        pacer = _run_window(pacer, P.WINDOW_FRAMES)

    # Assert
    assert pacer.lines == P.LINE_STEPS[0]


def test_the_hold_ends_so_a_machine_that_really_slowed_down_is_helped():
    # Arrange
    pacer = _run_window(_descend_to_the_floor(P.Pacer()), P.WINDOW_FRAMES)
    for _ in range(P.HOLD_WINDOWS):
        pacer = _run_window(pacer, P.WINDOW_FRAMES)

    # Act
    pacer = _run_window(pacer, P.WINDOW_FRAMES)

    # Assert
    assert pacer.lines == P.LINE_STEPS[1]


def test_a_drop_that_cures_the_late_frames_is_kept():
    # Arrange
    pacer = _run_window(P.Pacer(), P.WINDOW_FRAMES)

    # Act
    for _ in range(3):
        pacer = _run_window(pacer, 0)

    # Assert
    assert pacer.lines == P.LINE_STEPS[1]


def test_lines_come_back_after_a_long_clean_spell():
    # Arrange
    pacer = _run_window(P.Pacer(), P.LATE_LIMIT)

    # Act
    for _ in range(P.CLEAN_WINDOWS_TO_RAISE):
        pacer = _run_window(pacer, 0)

    # Assert
    assert pacer.lines == P.LINE_STEPS[0]


def test_a_failed_raise_doubles_the_wait_before_the_next_try():
    # Arrange: drop a step, earn a raise, then fail straight away at the higher setting
    pacer = _run_window(P.Pacer(), P.LATE_LIMIT)
    for _ in range(P.CLEAN_WINDOWS_TO_RAISE):
        pacer = _run_window(pacer, 0)
    pacer = _run_window(pacer, P.LATE_LIMIT)

    # Act
    for _ in range(P.CLEAN_WINDOWS_TO_RAISE):
        pacer = _run_window(pacer, 0)
    still_low = pacer.lines
    for _ in range(P.CLEAN_WINDOWS_TO_RAISE):
        pacer = _run_window(pacer, 0)

    # Assert
    assert still_low == P.LINE_STEPS[1]
    assert pacer.lines == P.LINE_STEPS[0]


def test_observing_returns_a_new_pacer_and_leaves_the_old_one_alone():
    # Arrange
    pacer = P.Pacer()

    # Act
    after = P.observe(pacer, LATE_S)

    # Assert
    assert pacer.frames == 0 and pacer.late == 0
    assert after.frames == 1 and after.late == 1


def test_steps_for_a_small_window_leave_out_settings_it_cannot_show():
    # Arrange
    window_lines = 720

    # Act
    steps = P.steps_for(window_lines)

    # Assert
    assert steps == (720, 640, 540)


def test_steps_for_a_tall_window_are_the_full_ladder():
    # Arrange / Act
    steps = P.steps_for(1440)

    # Assert
    assert steps == P.LINE_STEPS


def test_steps_for_rejects_a_window_with_no_lines():
    # Arrange / Act / Assert
    with pytest.raises(ValueError, match="positive"):
        P.steps_for(0)


def test_a_pacer_with_a_short_ladder_stops_at_its_own_floor():
    # Arrange
    pacer = P.Pacer(steps=(720, 540))
    still_slow = P.WINDOW_FRAMES // 4

    # Act
    pacer = _run_window(pacer, P.WINDOW_FRAMES)
    pacer = _run_window(pacer, still_slow)
    pacer = _run_window(pacer, still_slow)

    # Assert
    assert pacer.lines == 540


def test_a_raise_that_holds_forgets_the_earlier_failed_one():
    # Arrange: fail one raise, so the next takes twice as long to earn
    pacer = _run_window(P.Pacer(), P.LATE_LIMIT)
    for _ in range(P.CLEAN_WINDOWS_TO_RAISE):
        pacer = _run_window(pacer, 0)
    pacer = _run_window(pacer, P.LATE_LIMIT)
    for _ in range(2 * P.CLEAN_WINDOWS_TO_RAISE):
        pacer = _run_window(pacer, 0)

    # Act: this raise survives its probation
    for _ in range(P.PROBATION_WINDOWS):
        pacer = _run_window(pacer, 0)

    # Assert
    assert pacer.lines == P.LINE_STEPS[0]
    assert pacer.raise_after == P.CLEAN_WINDOWS_TO_RAISE


def test_one_better_window_does_not_make_the_pacer_forget_where_it_started():
    # Arrange: a drop, a window that is neither clean nor too slow, then late frames all the way down
    pacer = _run_window(P.Pacer(), P.WINDOW_FRAMES)
    pacer = _run_window(pacer, P.LATE_LIMIT - 1)
    while pacer.lines != P.LINE_STEPS[-1]:
        pacer = _run_window(pacer, P.WINDOW_FRAMES)

    # Act
    pacer = _run_window(pacer, P.WINDOW_FRAMES)

    # Assert
    assert pacer.lines == P.LINE_STEPS[0]


def test_a_drop_that_held_for_a_while_is_where_a_later_descent_starts_from():
    # Arrange: the first drop settles the frame rate for some time, then something else slows it
    pacer = _run_window(P.Pacer(), P.WINDOW_FRAMES)
    for _ in range(P.DESCENT_PATIENCE_WINDOWS):
        pacer = _run_window(pacer, P.LATE_LIMIT - 1)
    while pacer.lines != P.LINE_STEPS[-1]:
        pacer = _run_window(pacer, P.WINDOW_FRAMES)

    # Act
    pacer = _run_window(pacer, P.WINDOW_FRAMES)

    # Assert
    assert pacer.lines == P.LINE_STEPS[1]
