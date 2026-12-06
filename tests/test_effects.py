"""Full-screen effects drawn over the picture."""
from __future__ import annotations

import pygame
import pytest

from thunderbolt.render.effects import draw_flash

FLASH = (255, 240, 200)


def test_a_flash_over_the_gpu_picture_is_see_through_not_a_dark_sheet():
    # Arrange: the GPU renderer lays the HUD canvas over the world, so the canvas starts fully transparent
    canvas = pygame.Surface((8, 8), pygame.SRCALPHA)
    canvas.fill((0, 0, 0, 0))

    # Act
    draw_flash(canvas, 60)

    # Assert: the flash keeps its own colour and lets the world show through by its strength
    r, g, b, a = canvas.get_at((4, 4))
    assert (r, g, b) == FLASH
    assert a == 60


def test_a_flash_over_the_2d_picture_brightens_it():
    # Arrange
    frame = pygame.Surface((8, 8))
    frame.fill((40, 40, 40))

    # Act
    draw_flash(frame, 128)

    # Assert
    r, g, b, _ = frame.get_at((4, 4))
    assert r == pytest.approx(148, abs=3) and g == pytest.approx(140, abs=3) and b == pytest.approx(120, abs=3)


@pytest.mark.parametrize("alpha", [0, -5])
def test_no_flash_leaves_the_picture_alone(alpha):
    # Arrange
    frame = pygame.Surface((8, 8))
    frame.fill((40, 40, 40))

    # Act
    draw_flash(frame, alpha)

    # Assert
    assert frame.get_at((4, 4))[:3] == (40, 40, 40)


def test_a_flash_is_never_stronger_than_solid():
    # Arrange
    canvas = pygame.Surface((8, 8), pygame.SRCALPHA)
    canvas.fill((0, 0, 0, 0))

    # Act
    draw_flash(canvas, 900)

    # Assert
    assert canvas.get_at((4, 4)) == (*FLASH, 255)
