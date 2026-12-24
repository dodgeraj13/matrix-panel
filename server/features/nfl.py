"""NFL: your teams' games, the rest of the league on Sundays, and switching to
your game automatically."""

import time
from typing import List, Optional

from fastapi import Depends
from pydantic import BaseModel, Field

from ..auth import current_panel
from ..panel import Panel
from ..providers.nfl import TEAMS, current
from .base import Feature


class Settings(BaseModel):
    teams: Optional[List[int]] = Field(None, max_length=5)
    auto: Optional[bool] = None          # switch to the scoreboard during games
    around: Optional[bool] = None        # flip through other live games when yours aren't on
    standings: Optional[bool] = None     # show the division table between games


class Nfl(Feature):
    name = screen = "nfl"
    defaults = {"teams": [], "auto": False, "around": True, "standings": True, "dismissed": []}

    def _teams(self, panel):
        return [t for t in self.state(panel)["teams"] if t in TEAMS]

    def _mine(self, teams):
        """This week's games involving any of `teams`, from what's been fetched."""
        week = self.hub.providers["nfl"].peek("week") or []
        return [g for g in week if g["away"]["id"] in teams or g["home"]["id"] in teams]

    def _my_live(self, panel):
        return [g for g in self._mine(self._teams(panel)) if g["view"] == "live"]

    def refresh(self, panel):
        provider = self.hub.providers["nfl"]
        provider.week()
        teams = self._teams(panel)
        if not teams:
            return
        if not current(self._mine(teams), time.time()):
            for team in teams:
                if not any(g["view"] == "pre" for g in self._mine([team])):
                    provider.next_game(team)
        if self.state(panel)["standings"]:
            provider.standings(teams[0])

    def _next(self, teams):
        """The soonest game still to come for any of `teams`."""
        provider = self.hub.providers["nfl"]
        coming = [dict(g, view="next") for g in self._mine(teams)
                  if g["view"] == "pre" and g["start"] > time.time()]
        coming += [g for g in (provider.peek(("next", t)) for t in teams)
                   if g and g["start"] > time.time()]
        return min(coming, key=lambda g: g["start"], default=None)

    def data(self, panel):
        """`games` take turns on the panel, followed by `table` if there is one."""
        state, provider = self.state(panel), self.hub.providers["nfl"]
        week = provider.peek("week")
        if week is None:
            return {"games": [], "note": "LOADING"}
        teams, now = self._teams(panel), time.time()
        mine = current(self._mine(teams), now)
        live = [g for g in week if g["view"] == "live"]

        if mine and mine[0]["view"] == "live":
            return {"games": mine}
        if live and (state["around"] or not teams):
            return {"games": live}
        if not teams:                       # nobody to follow: flip through the week
            return {"games": current(week, now) or week, "note": "NO GAMES"}

        games = mine
        if not games:
            upcoming = self._next(teams)
            games = [upcoming] if upcoming else []
        table = provider.peek(("standings", teams[0])) if state["standings"] else None
        return {"games": games, "table": table, "note": "NO GAMES"}

    def watch(self, panel):
        if self.state(panel)["auto"] and self._teams(panel):
            self.hub.providers["nfl"].week()

    def takes_over(self, panel):
        state = self.state(panel)
        if not state["auto"]:
            return None
        if any(g["id"] not in state["dismissed"] for g in self._my_live(panel)):
            return "nfl"
        return None

    def mode_picked(self, panel):
        """Choosing something else during a game keeps it off until the next one."""
        live = self._my_live(panel)
        if live and panel.settings["mode"] != "nfl":
            self.state(panel)["dismissed"] = [g["id"] for g in live]
            panel.save(self.name)

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            state = self.state(panel)
            return {"teams": state["teams"], "auto": state["auto"], "around": state["around"],
                    "standings": state["standings"],
                    "choices": sorted(({"id": i, "name": t[1]} for i, t in TEAMS.items()),
                                      key=lambda c: c["name"])}

        @router.post("")
        async def settings(change: Settings, panel: Panel = Depends(current_panel)):
            return await self.apply(panel, {**change.model_dump(exclude_none=True), "dismissed": []})
