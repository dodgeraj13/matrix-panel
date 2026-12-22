"""MLB: your teams' games, and switching to them automatically."""

from typing import List, Optional

from fastapi import Depends
from pydantic import BaseModel, Field

from ..auth import current_panel
from ..panel import Panel
from ..providers.mlb import TEAMS
from .base import Feature


class Settings(BaseModel):
    teams: Optional[List[int]] = Field(None, max_length=5)
    auto: Optional[bool] = None          # switch to the scoreboard during games
    standings: Optional[bool] = None     # show the division table between games


class Mlb(Feature):
    name = screen = "mlb"
    defaults = {"teams": [119], "auto": False, "standings": True, "dismissed": None}

    def _teams(self, panel):
        return [t for t in self.state(panel)["teams"] if t in TEAMS]

    def refresh(self, panel):
        teams = self._teams(panel)
        if not teams:
            return
        provider = self.hub.providers["mlb"]
        game = provider.game(teams)
        if self.state(panel)["standings"] and (not game or game["view"] == "next"):
            provider.standings(teams[0])

    def _cached(self, teams):
        cache = self.hub.providers["mlb"].cache
        key = tuple(sorted(teams))
        return (cache.get(("now", key), (None, 0))[0] or cache.get(("next", key), (None, 0))[0])

    def data(self, panel):
        teams = self._teams(panel)
        if not teams:
            return {"view": "none", "note": "PICK A TEAM"}
        game = self._cached(teams)
        if game and game["view"] != "next":
            return game
        cache = self.hub.providers["mlb"].cache
        rows = cache.get(("standings", teams[0]), (None, 0))[0] if self.state(panel)["standings"] else None
        if game:
            return dict(game, table=rows or [])
        return {"view": "none", "note": "NO GAMES", "table": rows or []}

    def watch(self, panel):
        if self.state(panel)["auto"] and self._teams(panel):
            self.hub.providers["mlb"].game(self._teams(panel))

    def takes_over(self, panel):
        state = self.state(panel)
        teams = self._teams(panel)
        if not state["auto"] or not teams:
            return None
        game = self._cached(teams)
        if game and game["view"] == "live" and game["id"] != state["dismissed"]:
            return "mlb"
        return None

    def mode_picked(self, panel):
        """Choosing something else during a game keeps it off until the next one."""
        game = self._cached(self._teams(panel))
        if game and game["view"] == "live" and panel.settings["mode"] != "mlb":
            self.state(panel)["dismissed"] = game["id"]
            panel.save(self.name)

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            state = self.state(panel)
            return {"teams": state["teams"], "auto": state["auto"], "standings": state["standings"],
                    "choices": sorted(({"id": i, "name": t[1]} for i, t in TEAMS.items()),
                                      key=lambda c: c["name"])}

        @router.post("")
        async def settings(change: Settings, panel: Panel = Depends(current_panel)):
            return await self.apply(panel, {**change.model_dump(exclude_none=True), "dismissed": None})
