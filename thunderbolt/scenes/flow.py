"""Navigation helpers shared by scenes."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from thunderbolt.app import App


def go_to_level_select(app: "App", campaign: int) -> None:
    from thunderbolt.scenes.campaign_map import CampaignMapScene
    from thunderbolt.scenes.level_select import LevelSelectScene
    from thunderbolt.scenes.title import TitleScene
    app.reset_to(TitleScene(app))
    app.push(CampaignMapScene(app, selected=campaign))
    app.push(LevelSelectScene(app, campaign))


def open_hangar(app: "App") -> None:
    from thunderbolt.scenes.hangar import HangarScene
    app.push(HangarScene(app))


def open_armoury(app: "App") -> None:
    from thunderbolt.scenes.armoury import ArmouryScene
    app.push(ArmouryScene(app))
