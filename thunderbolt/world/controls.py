"""Turns on/off keyboard keys into a smooth stick deflection.

A key is either down or up, which on its own makes fine corrections impossible. Ramping the
deflection means a short tap gives a small nudge and a held key gives full authority.
"""
from __future__ import annotations

STICK_RISE_PER_S = 5.0     # deflection gained per second while a key is held
STICK_FALL_PER_S = 10.0    # deflection lost per second after release, or while reversing


def ramp_axis(current: float, target: float, dt: float) -> float:
    """Move the stick deflection toward the key state (-1, 0 or +1) without overshooting it."""
    building = abs(target) > abs(current) and current * target >= 0.0
    step = (STICK_RISE_PER_S if building else STICK_FALL_PER_S) * dt
    if current < target:
        return min(target, current + step)
    return max(target, current - step)
