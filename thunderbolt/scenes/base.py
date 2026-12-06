"""Scene protocol. Scenes are pushed onto the App's stack; the top scene gets input."""
from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

if TYPE_CHECKING:
    from thunderbolt.app import App


class Scene:
    """Base scene. Subclasses override handle_event / update / draw."""

    transparent = False  # if True the scene below is drawn first (pause menus)

    def __init__(self, app: "App") -> None:
        self.app = app

    def on_enter(self) -> None:
        """Called when the scene becomes the top of the stack."""

    def on_exit(self) -> None:
        """Called when the scene is removed from the stack."""

    def handle_event(self, event: pygame.event.Event) -> None:
        """Handle one pygame event."""

    def update(self, dt: float) -> None:
        """Advance by a fixed timestep dt (seconds)."""

    def draw(self, surface: pygame.Surface) -> None:
        """Render onto the given surface."""
