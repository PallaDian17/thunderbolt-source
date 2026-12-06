"""Starts the game in a browser page.

A browser cannot be kept in a loop: the page calls the game once for every frame it is about to
show, and must get control back each time. So `boot` builds the game and returns its `step`, and the
page (web/boot.js) calls that. The save file lives in memory there and is lost on reload, so it is
copied to and from the browser's own storage.
"""
from __future__ import annotations

import logging
from typing import Any, Callable
from urllib.parse import parse_qs

from thunderbolt.app import App, AppOptions
from thunderbolt.save import SaveState, save_path

log = logging.getLogger(__name__)

SAVE_KEY = "thunderbolt.save"
WORLD_CANVAS_ID = "world"          # the page's WebGPU canvas, which lies on top of the 2D one
FIRST_LEVEL, LAST_LEVEL = 1, 100


def options_from_query(query: str) -> AppOptions:
    """The command line of the web: ?fps shows the frame rate, ?level=N starts on a briefing, ?2d
    uses the 2D view, ?god cannot be shot down. Anything not understood is ignored."""
    asked = parse_qs(query.lstrip("?"), keep_blank_values=True)
    level = None
    try:
        wanted = int(asked.get("level", [""])[0])
        level = wanted if FIRST_LEVEL <= wanted <= LAST_LEVEL else None
    except ValueError:
        pass                      # no level asked for, or not a number: start on the title screen
    return AppOptions(start_level=level, god_mode="god" in asked, show_fps="fps" in asked,
                      gpu="off" if "2d" in asked else "auto", host_paced=True)


def restore_save(storage: Any) -> None:
    """Write the save the browser kept, if any, where the game looks for its save file."""
    try:
        kept = storage.getItem(SAVE_KEY)
    except Exception as exc:  # the browser raises its own error types when storage is blocked
        log.warning("Could not read the save kept by the browser: %s", exc)
        return
    if not kept:
        return
    path = save_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(kept), encoding="utf-8")
    except OSError as exc:
        log.warning("Could not restore the save kept by the browser: %s", exc)


def persist_save(storage: Any) -> None:
    """Hand the save file to the browser to keep across reloads."""
    try:
        storage.setItem(SAVE_KEY, save_path().read_text(encoding="utf-8"))
    except Exception as exc:  # a full or blocked store, or no save written yet
        log.warning("Could not keep the save in the browser: %s", exc)


class WebApp(App):
    """The game, with every change to the save also kept by the browser."""

    def __init__(self, options: AppOptions, storage: Any) -> None:
        self._storage = storage
        super().__init__(options)

    def update_save(self, new_state: SaveState) -> None:
        super().update_save(new_state)
        persist_save(self._storage)


def uncover_2d_view(document: Any, app: App) -> None:
    """Hide the page's 3D canvas when the game is drawing in 2D after all.

    The page hides it itself when the browser has no WebGPU. But a browser can hand over a device and
    the renderer still fail to build; the game then draws its 2D view underneath an empty 3D canvas."""
    if app.gpu is None:
        document.getElementById(WORLD_CANVAS_ID).hidden = True


def boot() -> Callable[[], bool]:
    """Build the game and return the function the page calls once a frame (False means it is over)."""
    import js  # the browser, as Pyodide shows it to Python

    logging.basicConfig(level=logging.INFO)
    restore_save(js.localStorage)
    app = WebApp(options_from_query(str(js.location.search)), js.localStorage)
    uncover_2d_view(js.document, app)
    app.start()
    return app.step
