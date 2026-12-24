"""Drawing links: a private link that lets someone draw on this panel, and do
nothing else. What they send takes over the screen for a while."""

import asyncio
import base64
import hmac
import secrets
import time
from typing import Literal

from fastapi import Depends, Header, HTTPException, Request
from pydantic import BaseModel

from .. import keys
from ..auth import bearer, current_panel
from ..panel import Panel
from .base import Feature, read_pixels

MUTE_S = 120          # after you take a drawing down, live strokes stay off this long


class Settings(BaseModel):
    minutes: Literal[0, 1, 5, 30]     # how long a drawing stays up; 0 = until you change it


class Visit(Feature):
    name = screen = "visit"
    defaults = {"token": "", "minutes": 5, "image": None, "up": False, "at": 0, "dismissed": 0}

    def data(self, panel):
        image = self.state(panel)["image"]
        return {"asset": panel.asset(base64.b64decode(image)) if image else None}

    def takes_over(self, panel):
        if panel.settings["dnd"]:
            return None
        state = self.state(panel)
        fresh = not state["minutes"] or time.time() - state["at"] < state["minutes"] * 60
        return "visit" if state["up"] and state["image"] and fresh else None

    def take_down(self, panel):
        self.state(panel).update(up=False, dismissed=time.time())
        panel.save(self.name)

    def mode_picked(self, panel):
        """Choosing anything yourself takes the drawing down."""
        if self.takes_over(panel):
            self.take_down(panel)

    def _info(self, panel):
        state = self.state(panel)
        return {"token": state["token"], "minutes": state["minutes"],
                "showing": bool(self.takes_over(panel)),
                "base": keys.current(self.hub.config, self.hub.store)["public_url"].rstrip("/")}

    def _guest(self, authorization: str = Header("")):
        """The panel a drawing link belongs to. A link's token opens nothing else."""
        offered = bearer(authorization).encode()
        for panel in list(self.hub.panels.values()):
            token = self.state(panel)["token"]
            if token and hmac.compare_digest(offered, token.encode()):
                return panel
        raise HTTPException(401, "This link has been turned off")

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            return self._info(panel)

        @router.post("")
        async def settings(change: Settings, panel: Panel = Depends(current_panel)):
            await self.apply(panel, {"minutes": change.minutes})
            return self._info(panel)

        @router.post("/link")
        async def new_link(panel: Panel = Depends(current_panel)):
            """A fresh link. Any earlier one stops working."""
            self.state(panel)["token"] = secrets.token_urlsafe(18)
            self.changed(panel)
            return self._info(panel)

        @router.delete("/link")
        async def turn_off(panel: Panel = Depends(current_panel)):
            self.state(panel).update(token="", up=False, image=None)
            self.changed(panel)
            return self._info(panel)

        @router.post("/dismiss")
        async def dismiss(panel: Panel = Depends(current_panel)):
            self.take_down(panel)
            panel.wake()
            return self._info(panel)

        # ── what the person with the link can do ──
        @router.get("/guest")
        def hello(panel: Panel = Depends(self._guest)):
            return {"name": self.hub.features["messages"].display_name(panel), "online": panel.online,
                    "dnd": panel.settings["dnd"]}

        @router.put("/guest/image")
        async def draw(request: Request, live: bool = False, panel: Panel = Depends(self._guest)):
            raw = await read_pixels(request)
            state = self.state(panel)
            if panel.settings["dnd"]:
                return {"shown": False, "note": "They have Do Not Disturb on, so this wasn't sent."}
            if live and not state["up"] and time.time() - state["dismissed"] < MUTE_S:
                return {"shown": False, "note": "They switched to something else. Press Send to show it again."}
            if not live and not any(raw):
                raise HTTPException(400, "Draw something first")
            state.update(image=base64.b64encode(raw).decode(), up=True, at=time.time(),
                         dismissed=0)
            panel.wake()                                   # show it first, persist after
            await asyncio.to_thread(panel.save, self.name)
            if not panel.online:
                return {"shown": False, "note": "Sent, but their panel is offline right now."}
            if self.hub.features["sleep"].asleep(panel):
                return {"shown": False, "note": "Sent, but their panel is asleep right now."}
            return {"shown": True, "note": "It's on their panel."}
