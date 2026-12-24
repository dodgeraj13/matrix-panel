"""Messages between paired panels. A message stays on the recipient's panel
until they dismiss it; the sender sees whether that has happened."""

import base64
import secrets
import time
import uuid
from typing import Literal

from fastapi import Depends, HTTPException, Response
from pydantic import BaseModel, Field

from ..auth import current_panel
from ..panel import Panel
from .base import Feature

CODE_TTL_S = 600
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"     # no 0/O or 1/I
MAX_INBOX, MAX_SENT = 10, 30


class Name(BaseModel):
    name: str = Field(max_length=16)


class Code(BaseModel):
    code: str = Field(max_length=6)


class Send(BaseModel):
    to: str
    text: str = Field("", max_length=200)
    picture: Literal["none", "draw", "picture", "mine", "public"] = "none"
    gallery_id: str = ""


class Messages(Feature):
    name = "messages"
    screen = "message"
    defaults = {"name": "", "contacts": [], "inbox": [], "sent": []}

    def __init__(self, hub):
        super().__init__(hub)
        self.codes = {}           # code -> (panel name, expires)

    def display_name(self, panel):
        return self.state(panel)["name"] or panel.name.title()

    def takes_over(self, panel):
        # Anything already waiting stays in the inbox until Do Not Disturb is off.
        return "message" if self.state(panel)["inbox"] and not panel.settings["dnd"] else None

    def forget(self, gone):
        self.codes = {c: v for c, v in self.codes.items() if v[0] != gone.name}
        for other in self.hub.panels.values():
            state = self.state(other)
            contacts = [c for c in state["contacts"] if c["panel"] != gone.name]
            inbox = [m for m in state["inbox"] if m["from_panel"] != gone.name]
            if (len(contacts), len(inbox)) != (len(state["contacts"]), len(state["inbox"])):
                state["contacts"], state["inbox"] = contacts, inbox
                self.changed(other)

    def data(self, panel):
        inbox = self.state(panel)["inbox"]
        if not inbox:
            return {}
        first = inbox[0]
        picture = first.get("image")
        return {"id": first["id"], "from": first["from"], "text": first["text"],
                "count": len(inbox),
                "asset": panel.asset(base64.b64decode(picture)) if picture else None}

    def _contact(self, panel, other):
        """Link `panel` to `other`, or return the existing link."""
        state = self.state(panel)
        for contact in state["contacts"]:
            if contact["panel"] == other.name:
                contact["nickname"] = self.display_name(other)
                break
        else:
            contact = {"id": uuid.uuid4().hex, "panel": other.name,
                       "nickname": self.display_name(other)}
            state["contacts"].append(contact)
        panel.save(self.name)
        return contact

    def _picture(self, panel, request):
        if request.picture == "none":
            return None
        if request.picture in ("draw", "picture"):
            raw = self.hub.features[request.picture].raw(panel)
        else:
            raw = self.hub.features["gallery"].find(panel, request.picture, request.gallery_id)
        if raw is None:
            raise HTTPException(400, "There's no picture there to send")
        return base64.b64encode(raw).decode()

    def _remove(self, panel, number):
        """Take a message out of a panel's inbox. True if it was there."""
        state = self.state(panel)
        kept = [m for m in state["inbox"] if m["id"] != number]
        if len(kept) == len(state["inbox"]):
            return False
        state["inbox"] = kept
        self.changed(panel)
        return True

    def deliver(self, panel, message):
        """Put a message in this panel's inbox and show it."""
        state = self.state(panel)
        state["inbox"] = (state["inbox"] + [message])[-MAX_INBOX:]
        self.changed(panel)

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            state = self.state(panel)
            return {
                "name": self.display_name(panel),
                "contacts": [{"id": c["id"], "nickname": c["nickname"]} for c in state["contacts"]],
                "inbox": [{"id": m["id"], "from": m["from"], "text": m["text"], "at": m["at"],
                           "has_picture": bool(m.get("image"))} for m in state["inbox"]],
                "sent": [{k: m[k] for k in ("id", "to_name", "text", "at", "status")}
                         for m in reversed(state["sent"])],
            }

        @router.post("/name")
        async def name(request: Name, panel: Panel = Depends(current_panel)):
            self.state(panel)["name"] = request.name.strip()
            self.changed(panel)
            return {"ok": True}

        @router.post("/code")
        def code(panel: Panel = Depends(current_panel)):
            now = time.time()
            self.codes = {c: v for c, v in self.codes.items() if v[1] > now and v[0] != panel.name}
            new = "".join(secrets.choice(ALPHABET) for _ in range(6))
            self.codes[new] = (panel.name, now + CODE_TTL_S)
            return {"code": new, "expires_in": CODE_TTL_S}

        @router.post("/pair")
        async def pair(request: Code, panel: Panel = Depends(current_panel)):
            code = request.code.strip().upper()
            owner, until = self.codes.get(code, (None, 0))
            if not owner or until < time.time():
                raise HTTPException(404, "That code is wrong or has expired")
            if owner == panel.name:
                raise HTTPException(400, "That code is from this panel")
            del self.codes[code]
            other = self.hub.panels[owner]
            contact = self._contact(panel, other)
            self._contact(other, panel)
            return {"nickname": contact["nickname"]}

        @router.delete("/contacts/{number}")
        def unpair(number: str, panel: Panel = Depends(current_panel)):
            state = self.state(panel)
            gone = next((c for c in state["contacts"] if c["id"] == number), None)
            if not gone:
                raise HTTPException(404, "No such contact")
            state["contacts"] = [c for c in state["contacts"] if c["id"] != number]
            panel.save(self.name)
            other = self.hub.panels.get(gone["panel"])
            if other:
                theirs = self.state(other)
                theirs["contacts"] = [c for c in theirs["contacts"] if c["panel"] != panel.name]
                other.save(self.name)
            return {"ok": True}

        @router.post("/send")
        async def send(request: Send, panel: Panel = Depends(current_panel)):
            state = self.state(panel)
            contact = next((c for c in state["contacts"] if c["id"] == request.to), None)
            other = contact and self.hub.panels.get(contact["panel"])
            if not other:
                raise HTTPException(404, "Pair with that panel first")
            if other.settings["dnd"]:
                raise HTTPException(409, "%s has Do Not Disturb on, so this wasn't sent"
                                    % contact["nickname"])
            picture = self._picture(panel, request)
            text = request.text.strip()
            if not text and not picture:
                raise HTTPException(400, "Write something or pick a picture")
            message = {"id": uuid.uuid4().hex, "from": self.display_name(panel),
                       "from_panel": panel.name, "text": text, "image": picture, "at": int(time.time())}
            self.deliver(other, message)
            state["sent"] = (state["sent"] + [{
                "id": message["id"], "to": other.name, "to_name": contact["nickname"],
                "text": text or "(picture)", "at": message["at"], "status": "waiting"}])[-MAX_SENT:]
            panel.save(self.name)
            return {"ok": True}

        @router.get("/inbox/{number}/image")
        def image(number: str, panel: Panel = Depends(current_panel)):
            for message in self.state(panel)["inbox"]:
                if message["id"] == number and message.get("image"):
                    return Response(base64.b64decode(message["image"]),
                                    media_type="application/octet-stream")
            raise HTTPException(404, "No picture")

        @router.post("/inbox/{number}/dismiss")
        async def dismiss(number: str, panel: Panel = Depends(current_panel)):
            message = next((m for m in self.state(panel)["inbox"] if m["id"] == number), None)
            if not message:
                raise HTTPException(404, "No such message")
            self._remove(panel, number)
            sender = self.hub.panels.get(message["from_panel"])
            if sender:
                for record in self.state(sender)["sent"]:
                    if record["id"] == number:
                        record["status"] = "seen"
                sender.save(self.name)
            return {"ok": True}

        @router.post("/sent/clear")
        def clear(panel: Panel = Depends(current_panel)):
            self.state(panel)["sent"] = []
            panel.save(self.name)
            return {"ok": True}

        @router.post("/sent/{number}/unsend")
        async def unsend(number: str, panel: Panel = Depends(current_panel)):
            record = next((m for m in self.state(panel)["sent"] if m["id"] == number), None)
            if not record:
                raise HTTPException(404, "No such message")
            if record["status"] == "seen":
                raise HTTPException(409, "They already dismissed it")
            other = self.hub.panels.get(record["to"])
            if other:
                self._remove(other, number)
            record["status"] = "unsent"
            panel.save(self.name)
            return {"ok": True}
