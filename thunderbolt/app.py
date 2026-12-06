"""Application shell: window, fixed-timestep loop and the scene stack."""
from __future__ import annotations

import logging
from dataclasses import dataclass

import pygame

from thunderbolt import config
from thunderbolt.assets_loader import AssetLoader
from thunderbolt.save import SaveState, load_save, write_save
from thunderbolt.scenes.base import Scene

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class AppOptions:
    start_level: int | None = None
    god_mode: bool = False
    show_fps: bool = False
    window_scale: float = 1.0
    gpu: str = "auto"            # 'auto' (Metal/wgpu renderer, 2D fallback), 'off', or 'offscreen'
    host_paced: bool = False     # something else calls step() once a display frame (a browser): never wait


class App:
    """Owns the window and the scene stack. Scenes call push/pop/replace to navigate."""

    def __init__(self, options: AppOptions | None = None) -> None:
        self.options = options or AppOptions()
        pygame.init()
        pygame.display.set_caption(config.WINDOW_TITLE)
        size = (int(config.SCREEN_W * self.options.window_scale),
                int(config.SCREEN_H * self.options.window_scale))
        self.window = pygame.display.set_mode(size)
        from thunderbolt.gpu.presenter import create_presenter
        self.gpu = create_presenter(self.options.gpu, size)
        if self.gpu is not None:
            self.canvas = pygame.Surface((config.SCREEN_W, config.SCREEN_H), pygame.SRCALPHA)
        else:
            self.canvas = pygame.Surface((config.SCREEN_W, config.SCREEN_H)).convert()
        self.clock = pygame.time.Clock()
        self.assets = AssetLoader()
        self.save: SaveState = load_save()
        self._scenes: list[Scene] = []
        self._running = False
        self._accumulator = 0.0
        self.frame_ms = 0.0

    # --- scene stack -------------------------------------------------------------------
    @property
    def scene(self) -> Scene | None:
        return self._scenes[-1] if self._scenes else None

    def push(self, scene: Scene) -> None:
        self._scenes.append(scene)
        scene.on_enter()

    def pop(self) -> None:
        if not self._scenes:
            return
        self._scenes.pop().on_exit()
        if self.scene is not None:
            self.scene.on_enter()

    def replace(self, scene: Scene) -> None:
        if self._scenes:
            self._scenes.pop().on_exit()
        self.push(scene)

    def reset_to(self, scene: Scene) -> None:
        while self._scenes:
            self._scenes.pop().on_exit()
        self.push(scene)

    def quit(self) -> None:
        self._running = False

    # --- persistence -------------------------------------------------------------------
    def update_save(self, new_state: SaveState) -> None:
        """Replace the in-memory save and persist it. Errors are logged, not raised."""
        self.save = new_state
        try:
            write_save(new_state)
        except OSError as exc:
            log.error("Could not write save file: %s", exc)

    # --- main loop ---------------------------------------------------------------------
    def start(self) -> None:
        """Open on the title screen, or on a briefing when a level was asked for."""
        from thunderbolt.scenes.title import TitleScene  # local import avoids a cycle
        if self.options.start_level is not None:
            from thunderbolt.scenes.briefing import BriefingScene
            self.push(BriefingScene(self, self.options.start_level))
        else:
            self.push(TitleScene(self))
        self._running = True
        self._accumulator = 0.0

    def step(self) -> bool:
        """One display frame: input, as many fixed steps as the time since the last one calls for, a draw.

        Returns False once the game is over. The desktop calls this in a loop (run); a browser, which
        must be given control back after every frame, calls it from the page.
        """
        if not (self._running and self._scenes):
            return False
        # The GPU swapchain already paces to the display's refresh; capping again would risk
        # slipping a whole refresh when the two clocks drift apart.
        cap = 0 if self.gpu is not None or self.options.host_paced else config.TARGET_FPS
        self._accumulator += min(self.clock.tick(cap) / 1000.0, config.MAX_FRAME_DT)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self._running = False
            elif self.scene is not None:
                self.scene.handle_event(event)
        while self._accumulator >= config.FIXED_DT and self.scene is not None:
            self.scene.update(config.FIXED_DT)
            self._accumulator -= config.FIXED_DT
        self.render_frame()
        return self._running and bool(self._scenes)

    def run(self) -> None:
        self.start()
        while self.step():
            pass
        pygame.quit()

    def render_frame(self) -> None:
        """Draw the visible scenes into the canvas and put the result on screen."""
        if self.scene is None:
            return
        # Draw transparent scenes over whatever lies beneath them.
        visible: list[Scene] = []
        for scene in reversed(self._scenes):
            visible.append(scene)
            if not scene.transparent:
                break
        for scene in reversed(visible):
            scene.draw(self.canvas)
        if self.options.show_fps:
            from thunderbolt.ui.text import draw_text
            draw_text(self.canvas, f"{self.clock.get_fps():5.1f} fps", (config.SCREEN_W - 8, 8),
                      size=16, colour=config.GREEN_HUD, anchor="topright")
        if self.gpu is not None:
            self._present_gpu(visible)
        else:
            self._present_2d()

    def _present_gpu(self, visible: list[Scene]) -> None:
        world = next((s for s in visible if hasattr(s, "gpu_frame")), None)
        frame = world.gpu_frame() if world is not None else None
        self.gpu.present(frame, self.canvas)
        output = getattr(self.gpu, "output", None)
        if output is not None:   # offscreen presenter: show its result in the (possibly dummy) window
            self.window.blit(pygame.transform.smoothscale(output, self.window.get_size()) if
                             output.get_size() != self.window.get_size() else output, (0, 0))
            pygame.display.flip()

    def _present_2d(self) -> None:
        if self.window.get_size() != self.canvas.get_size():
            pygame.transform.smoothscale(self.canvas, self.window.get_size(), self.window)
        else:
            self.window.blit(self.canvas, (0, 0))
        pygame.display.flip()
