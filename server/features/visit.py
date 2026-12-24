"""Guest links: a private link that lets someone draw on this panel, send it
messages, or both, and do nothing else."""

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
from .base import Feature, read_pixels

MUTE_S = 120          # after you take a drawing down, live strokes stay off this long
MAX_WAITING = 3       # uncleared messages from links, so nobody can flood the inbox
MAX_SAVED = 20        # link drawings in one private gallery, so there's room for yours
KINDS = {"draw": ("draw",), "messages": ("messages",), "both": ("draw", "messages")}
Kind = Literal["draw", "messages", "both"]


class Settings(BaseModel):
    minutes: Literal[0, 1, 5, 30]     # how long a drawing stays up; 0 = until you change it


class NewLink(BaseModel):
    kind: Kind


class Message(BaseModel):
    sender: str = Field("", max_length=16)
    text: str = Field(min_length=1, max_length=200)


class Visit(Feature):
    name = screen = "visit"
    defaults = {"links": {}, "minutes": 5, "image": None, "via": None, "up": False, "at": 0,
                "dismissed": 0}

    def state(self, panel):
        state = super().state(panel)
        old = state.pop("token", None)          # the first drawing links
        if old:
            state["links"] = dict(state["links"], draw=old)
        return state

    def data(self, panel):
        image = self.state(panel)["image"]
        return {"asset": panel.asset(base64.b64decode(image)) if image else None}

    def _fresh(self, panel):
        state = self.state(panel)
        return bool(state["up"] and state["image"]) and (
            not state["minutes"] or time.time() - state["at"] < state["minutes"] * 60)

    def takes_over(self, panel):
        if panel.settings["dnd"] or not self._fresh(panel):
            return None
        # Whichever arrived last wins: a newer message shows over the drawing.
        inbox = self.hub.features["messages"].state(panel)["inbox"]
        if any(m["at"] >= int(self.state(panel)["at"]) for m in inbox):
            return None
        return "visit"

    def take_down(self, panel):
        self.state(panel).update(up=False, dismissed=time.time())
        panel.save(self.name)

    def mode_picked(self, panel):
        """Choosing anything yourself takes the drawing down."""
        if self._fresh(panel):
            self.take_down(panel)

    def _info(self, panel):
        state = self.state(panel)
        return {"links": state["links"], "minutes": state["minutes"],
                "showing": bool(self.takes_over(panel)),
                "base": keys.current(self.hub.config, self.hub.store)["public_url"].rstrip("/")}

    def _guest(self, authorization: str = Header("")):
        """(panel, kind of link). A link's token opens nothing but the routes below."""
        offered = bearer(authorization).encode()
        for panel in list(self.hub.panels.values()):
            for kind, token in self.state(panel)["links"].items():
                if hmac.compare_digest(offered, token.encode()):
                    return panel, kind
        raise HTTPException(401, "This link has been turned off")

    def _allowed(self, what):
        def check(guest=Depends(self._guest)):
            panel, kind = guest
            if what not in KINDS[kind]:
                raise HTTPException(403, "This link can't do that")
            return panel, kind
        return check

    def _where(self, panel, sent):
        """What to tell the person who just sent something."""
        if not panel.online:
            return {"shown": False, "note": sent + " Their panel is offline right now."}
        if self.hub.features["sleep"].asleep(panel):
            return {"shown": False, "note": sent + " Their panel is asleep right now."}
        return {"shown": True, "note": "It's on their panel."}

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            return self._info(panel)

        @router.post("")
        async def settings(change: Settings, panel: Panel = Depends(current_panel)):
            await self.apply(panel, {"minutes": change.minutes})
            return self._info(panel)

        @router.post("/link")
        async def new_link(request: NewLink, panel: Panel = Depends(current_panel)):
            """A fresh link of this kind. An earlier one of the same kind stops working."""
            links = self.state(panel)["links"]
            links[request.kind] = secrets.token_urlsafe(18)
            self.changed(panel)
            return self._info(panel)

        @router.delete("/link/{kind}")
        async def turn_off(kind: Kind, panel: Panel = Depends(current_panel)):
            state = self.state(panel)
            state["links"].pop(kind, None)
            if state["via"] == kind:                    # their drawing goes with it
                state.update(up=False, image=None, via=None)
            self.changed(panel)
            return self._info(panel)

        @router.post("/dismiss")
        async def dismiss(panel: Panel = Depends(current_panel)):
            self.take_down(panel)
            panel.wake()
            return self._info(panel)

        # ── what the person with a link can do ──
        @router.get("/guest")
        def hello(guest=Depends(self._guest)):
            panel, kind = guest
            return {"name": self.hub.features["messages"].display_name(panel), "online": panel.online,
                    "dnd": panel.settings["dnd"], "can": list(KINDS[kind])}

        @router.put("/guest/image")
        async def draw(request: Request, live: bool = False, guest=Depends(self._allowed("draw"))):
            panel, kind = guest
            raw = await read_pixels(request)
            state = self.state(panel)
            if panel.settings["dnd"]:
                return {"shown": False, "note": "They have Do Not Disturb on, so this wasn't sent."}
            if live and not state["up"] and time.time() - state["dismissed"] < MUTE_S:
                return {"shown": False, "note": "They switched to something else. Press Send to show it again."}
            if not live and not any(raw):
                raise HTTPException(400, "Draw something first")
            state.update(image=base64.b64encode(raw).decode(), via=kind, up=True, at=time.time(),
                         dismissed=0)
            panel.wake()                                   # show it first, persist after
            await asyncio.to_thread(panel.save, self.name)
            return self._where(panel, "Sent.")

        @router.post("/guest/save")
        async def save(request: Request, to: Literal["mine", "public"] = "mine",
                       guest=Depends(self._allowed("draw"))):
            """Keep a drawing without putting it on the panel."""
            panel, _ = guest
            raw = await read_pixels(request)
            if not any(raw):
                raise HTTPException(400, "Draw something first")
            gallery = self.hub.features["gallery"]
            if to == "public":
                gallery.limit(request)                  # the same pace as the open guest page
            elif panel.settings["dnd"]:
                raise HTTPException(409, "They have Do Not Disturb on, so this wasn't saved.")
            elif sum(1 for i in gallery.items(panel, "mine") if i["by"] == "Guest") >= MAX_SAVED:
                raise HTTPException(409, "Their gallery can't take any more guest drawings.")
            gallery.add(panel, to, raw, "drawing", "Guest")
            return {"ok": True}

        @router.post("/guest/message")
        async def message(request: Message, guest=Depends(self._allowed("messages"))):
            panel, _ = guest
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
            return dict(self._where(panel, "Sent."), id=number)

        @router.get("/guest/message/{number}")
        def still_there(number: str, guest=Depends(self._allowed("messages"))):
            inbox = self.hub.features["messages"].state(guest[0])["inbox"]
            return {"waiting": any(m["id"] == number for m in inbox)}
