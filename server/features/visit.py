"""The guest link: one private link per panel that lets someone send it drawings,
pictures, GIFs and messages, and do nothing else."""

import asyncio
import base64
import hmac
import secrets
import time
import uuid
from typing import Literal

from fastapi import Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from .. import keys
from ..auth import bearer, current_panel
from ..panel import Panel
from .art import GIF_MAX_UPLOAD, decode_gif
from .base import Feature, read_body, read_pixels

MUTE_S = 120          # after you take a drawing down, live strokes stay off this long
MAX_WAITING = 3       # uncleared messages from the link, so nobody can flood the inbox
MAX_SAVED = 20        # guest saves in one private gallery, so there's room for yours


class Settings(BaseModel):
    minutes: Literal[0, 1, 5, 30]     # how long a picture stays up; 0 = until you change it


class Message(BaseModel):
    sender: str = Field("", max_length=16)
    text: str = Field(min_length=1, max_length=200)


class Visit(Feature):
    name = screen = "visit"
    defaults = {"link": "", "minutes": 5, "image": None, "durations": [], "up": False, "at": 0,
                "dismissed": 0}

    def __init__(self, hub):
        super().__init__(hub)
        self.decoding = asyncio.Lock()          # one guest GIF at a time

    def state(self, panel):
        state = super().state(panel)
        # Earlier versions had a token per kind of link. Keep the fullest one.
        links, token = state.pop("links", None) or {}, state.pop("token", None)
        old = links.get("both") or links.get("draw") or links.get("messages") or token
        if old:
            state["link"] = old
        return state

    def data(self, panel):
        state = self.state(panel)
        if not state["image"]:
            return {"asset": None}
        return {"asset": panel.asset(base64.b64decode(state["image"])), "durations": state["durations"]}

    def _fresh(self, panel):
        state = self.state(panel)
        return bool(state["up"] and state["image"]) and (
            not state["minutes"] or time.time() - state["at"] < state["minutes"] * 60)

    def takes_over(self, panel):
        if panel.settings["dnd"] or not self._fresh(panel):
            return None
        # Whichever arrived last wins: a newer message shows over the picture.
        inbox = self.hub.features["messages"].state(panel)["inbox"]
        if any(m["at"] >= int(self.state(panel)["at"]) for m in inbox):
            return None
        return "visit"

    def take_down(self, panel):
        self.state(panel).update(up=False, dismissed=time.time())
        panel.save(self.name)

    def mode_picked(self, panel):
        """Choosing anything yourself takes their picture down."""
        if self._fresh(panel):
            self.take_down(panel)

    def _info(self, panel):
        state = self.state(panel)
        return {"link": state["link"], "minutes": state["minutes"],
                "showing": bool(self.takes_over(panel)),
                "base": keys.current(self.hub.config, self.hub.store)["public_url"].rstrip("/")}

    def _guest(self, authorization: str = Header("")):
        """The panel a link belongs to. Its token opens nothing but the routes below."""
        offered = bearer(authorization).encode()
        for panel in list(self.hub.panels.values()):
            token = self.state(panel)["link"]
            if token and hmac.compare_digest(offered, token.encode()):
                return panel
        raise HTTPException(401, "This link has been turned off")

    def _where(self, panel):
        """What to tell the person who just sent something."""
        if not panel.online:
            return {"shown": False, "note": "Sent. Their panel is offline right now."}
        if self.hub.features["sleep"].asleep(panel):
            return {"shown": False, "note": "Sent. Their panel is asleep right now."}
        return {"shown": True, "note": "It's on their panel."}

    async def _show(self, panel, raw, durations):
        self.state(panel).update(image=base64.b64encode(raw).decode(), durations=durations,
                                 up=True, at=time.time(), dismissed=0)
        panel.wake()                                   # show it first, persist after
        await asyncio.to_thread(panel.save, self.name)
        return self._where(panel)

    def _check_save(self, request, panel, to):
        gallery = self.hub.features["gallery"]
        if to == "public":
            gallery.limit(request)                     # the same pace as the open guest page
        elif panel.settings["dnd"]:
            raise HTTPException(409, "They have Do Not Disturb on, so this wasn't saved.")
        elif sum(1 for i in gallery.items(panel, "mine") if i["by"] == "Guest") >= MAX_SAVED:
            raise HTTPException(409, "Their gallery can't take any more from guests.")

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
            """A fresh link. The earlier one stops working."""
            self.state(panel)["link"] = secrets.token_urlsafe(18)
            self.changed(panel)
            return self._info(panel)

        @router.delete("/link")
        async def turn_off(panel: Panel = Depends(current_panel)):
            self.state(panel).update(link="", up=False, image=None, durations=[])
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
        async def image(request: Request, live: bool = False, panel: Panel = Depends(self._guest)):
            """Show a drawing or a framed photo."""
            raw = await read_pixels(request)
            state = self.state(panel)
            if panel.settings["dnd"]:
                return {"shown": False, "note": "They have Do Not Disturb on, so this wasn't sent."}
            if live and not state["up"] and time.time() - state["dismissed"] < MUTE_S:
                return {"shown": False, "note": "They switched to something else. Press Send to show it again."}
            if not live and not any(raw):
                raise HTTPException(400, "Draw something first")
            return await self._show(panel, raw, [])

        @router.post("/guest/save")
        async def save(request: Request, to: Literal["mine", "public"] = "mine",
                       kind: Literal["drawing", "picture"] = "drawing",
                       panel: Panel = Depends(self._guest)):
            """Keep a drawing or photo without putting it on the panel."""
            raw = await read_pixels(request)
            if not any(raw):
                raise HTTPException(400, "Draw something first")
            self._check_save(request, panel, to)
            self.hub.features["gallery"].add(panel, to, raw, kind, "Guest")
            return {"ok": True}

        @router.post("/guest/gif")
        async def gif(request: Request, to: Literal["show", "mine", "public"] = "show",
                      panel: Panel = Depends(self._guest)):
            """Show a GIF, or keep it in a gallery."""
            body = await read_body(request, GIF_MAX_UPLOAD, 413, "Choose a GIF under 6 MB")
            if to == "show" and panel.settings["dnd"]:
                return {"shown": False, "note": "They have Do Not Disturb on, so this wasn't sent."}
            async with self.decoding:
                try:
                    frames, durations = await asyncio.to_thread(decode_gif, body)
                except Exception:
                    raise HTTPException(400, "That file couldn't be read as a GIF")
            if to == "show":
                return await self._show(panel, frames, durations)
            self._check_save(request, panel, to)
            self.hub.features["gallery"].add(panel, to, frames, "gif", "Guest", durations)
            return {"ok": True}

        @router.post("/guest/message")
        async def message(request: Message, panel: Panel = Depends(self._guest)):
            text = request.text.strip()
            if not text:
                raise HTTPException(400, "Write something first")
            if panel.settings["dnd"]:
                raise HTTPException(409, "They have Do Not Disturb on, so this wasn't sent.")
            messages = self.hub.features["messages"]
            if sum(1 for m in messages.state(panel)["inbox"] if not m["from_panel"]) >= MAX_WAITING:
                raise HTTPException(429, "They haven't cleared your last messages yet.")
            number = uuid.uuid4().hex
            messages.deliver(panel, {"id": number, "from": request.sender.strip() or "Guest",
                                     "from_panel": "", "text": text, "image": None,
                                     "at": int(time.time())})
            return dict(self._where(panel), id=number)

        @router.get("/guest/message/{number}")
        def still_there(number: str, panel: Panel = Depends(self._guest)):
            inbox = self.hub.features["messages"].state(panel)["inbox"]
            return {"waiting": any(m["id"] == number for m in inbox)}
