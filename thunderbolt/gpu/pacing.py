"""Chooses how many lines the world is drawn at so the game holds the display's frame rate.

The ground and lighting shaders are paid per pixel, and the same Mac can be twice as slow on
battery in Low Power Mode as it is plugged in. Rather than fix one resolution, the pacer watches
for frames that miss a screen refresh and gives up picture lines until they stop, then tries to
win the lines back when there has been headroom for a while. When even the fewest lines leave
the frames just as late, resolution is not what is slow (a power-saving mode that caps the frame
rate, say), so the lines are given back and the pacer holds still. Pure: no GPU, no clock.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from thunderbolt import config

LINE_STEPS = (900, 760, 640, 540)   # lines the world is drawn at, best first
WINDOW_FRAMES = 120                 # frames judged together (two seconds at 60 fps)
LATE_FACTOR = 1.5                   # a frame this much longer than a refresh has missed one
LATE_LIMIT = 6                      # this many late frames in a window is too slow: draw fewer lines
CLEAN_LIMIT = 1                     # a window with no more late frames than this counts as clean
CLEAN_WINDOWS_TO_RAISE = 15         # clean windows in a row before more lines are tried
MAX_WINDOWS_TO_RAISE = 240          # the wait between tries stops doubling here (eight minutes)
PROBATION_WINDOWS = 3               # failing this soon after a raise means the raise was a mistake
HELPED_SHARE = 0.5                  # going down the steps must leave at most this share of the late frames
DESCENT_PATIENCE_WINDOWS = 3        # so-so windows in a row before a drop counts as having settled things
HOLD_WINDOWS = 300                  # after giving lines back, no drops for this long (ten minutes)


def steps_for(window_lines: int) -> tuple[int, ...]:
    """The ladder for a window this many pixels tall: settings above its own height are all one picture."""
    if window_lines <= 0:
        raise ValueError(f"window height must be positive, got {window_lines}")
    return tuple(dict.fromkeys(min(window_lines, lines) for lines in LINE_STEPS))


@dataclass(frozen=True)
class Pacer:
    steps: tuple[int, ...] = LINE_STEPS             # lines the world may be drawn at, best first
    step: int = 0                                   # index into steps
    frames: int = 0                                 # frames seen in the current window
    late: int = 0                                   # ... of which this many missed a refresh
    clean_windows: int = 0
    raise_after: int = CLEAN_WINDOWS_TO_RAISE       # clean windows needed before the next raise
    probation: int = 0                              # windows left in which a drop doubles raise_after
    descent_step: int = 0                           # step the current run of drops started from
    descent_late: int = 0                           # late frames in the window that started it; 0 = none under way
    descent_quiet: int = 0                          # windows since its last drop that were not too slow
    hold: int = 0                                   # windows left in which no drop is made
    refresh_s: float = 1.0 / config.TARGET_FPS

    @property
    def lines(self) -> int:
        return self.steps[self.step]


def observe(pacer: Pacer, frame_s: float) -> Pacer:
    """The pacer after one more frame that took `frame_s` seconds from present to present."""
    late = pacer.late + (1 if frame_s > pacer.refresh_s * LATE_FACTOR else 0)
    frames = pacer.frames + 1
    if frames < WINDOW_FRAMES:
        return replace(pacer, frames=frames, late=late)
    return _close_window(replace(pacer, frames=0, late=0), late)


def _close_window(pacer: Pacer, late: int) -> Pacer:
    held, pacer = pacer.hold > 0, replace(pacer, hold=max(0, pacer.hold - 1))
    if late >= LATE_LIMIT:
        return _too_slow(pacer, late, held)
    pacer = _past_window(pacer, clean=late <= CLEAN_LIMIT)
    if late > CLEAN_LIMIT:
        return replace(pacer, clean_windows=0)
    clean = pacer.clean_windows + 1
    if pacer.step > 0 and clean >= pacer.raise_after:
        return replace(pacer, step=pacer.step - 1, clean_windows=0, probation=PROBATION_WINDOWS)
    return replace(pacer, clean_windows=clean)


def _past_window(pacer: Pacer, clean: bool) -> Pacer:
    """Bookkeeping for a window that was not too slow.

    A run of drops is over once a window is clean, or after a few so-so windows in a row: one better
    window among late ones must not make the pacer forget where the run began. A raise is one window
    nearer to having held, and a raise that holds clears the longer wait an earlier failure set.
    """
    quiet = pacer.descent_quiet + 1
    settled = clean or quiet >= DESCENT_PATIENCE_WINDOWS
    probation = max(0, pacer.probation - 1)
    wait = CLEAN_WINDOWS_TO_RAISE if pacer.probation == 1 else pacer.raise_after
    return replace(pacer, descent_late=0 if settled else pacer.descent_late,
                   descent_quiet=0 if settled else quiet, probation=probation, raise_after=wait)


def _too_slow(pacer: Pacer, late: int, held: bool) -> Pacer:
    """A window with too many late frames: fewer lines, unless that has just been shown not to help."""
    settled = replace(pacer, clean_windows=0, probation=0)
    if held:
        return settled
    if pacer.step + 1 < len(pacer.steps):
        return _drop(pacer, late)
    if pacer.descent_late and late > pacer.descent_late * HELPED_SHARE:
        return replace(settled, step=pacer.descent_step, descent_late=0, hold=HOLD_WINDOWS)
    return replace(settled, descent_late=0)


def _drop(pacer: Pacer, late: int) -> Pacer:
    """One step fewer lines. Dropping right after a raise makes the next raise wait twice as long."""
    wait = min(pacer.raise_after * 2, MAX_WINDOWS_TO_RAISE) if pacer.probation > 0 else pacer.raise_after
    started = pacer if pacer.descent_late else replace(pacer, descent_step=pacer.step, descent_late=late)
    return replace(started, step=pacer.step + 1, clean_windows=0, raise_after=wait, probation=0, descent_quiet=0)
