"""Saved pictures and GIFs: a private gallery per panel and one public gallery
shared by all of them. Anyone can add to the public one from the guest drawing
page."""

import base64
import time
from collections import deque
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from ..auth import current_panel
from ..panel import FRAME_BYTES, Panel, asset_id
from .base import Feature, read_pixels

PRIVATE_MAX = 40
PUBLIC_MAX = 100
GUEST_GAP_S = 20          # one guest post per address this often
GUEST_PER_10_MIN = 30     # and this many from everyone together


class Save(BaseModel):
    source: Literal["draw", "picture", "gif"] = "draw"
    scope: Literal["mine", "public"] = "mine"


class Gallery(Feature):
    name = "gallery"
    defaults = {"items": []}

    def __init__(self, hub):
        self.guest_router = APIRouter(prefix="/api/guest")
        self._public = None
        self.last_post, self.recent_posts = {}, deque()
        super().__init__(hub)
        self._guest_routes(self.guest_router)

    # ── storage ──
    def public(self):
        if self._public is None:
            self._public = self.hub.store.load("public:gallery").get("items", [])
        return self._public

    def items(self, panel, scope):
        if scope == "public":
            return self.public()
        if scope == "mine":
            return self.state(panel)["items"]
        raise HTTPException(404, "No such gallery")

    @staticmethod
    def _frames_name(panel, scope, number):
        """A GIF's frames are saved on their own, so changing a gallery stays cheap."""
        return "%s:gif-%s" % ("public" if scope == "public" else panel.name, number)

    def store(self, panel, scope, items):
        kept = {i["id"] for i in items}
        for item in self.items(panel, scope):
            if item["kind"] == "gif" and item["id"] not in kept:
                self.hub.store.delete(self._frames_name(panel, scope, item["id"]))
        if scope == "public":
            self._public = items
            self.hub.store.save("public:gallery", {"items": items})
        else:
            self.state(panel)["items"] = items
            panel.save(self.name)

    def animation(self, panel, scope, number):
        """(item, all of its frames)."""
        for item in self.items(panel, scope):
            if item["id"] == number:
                saved = item if item["kind"] != "gif" else \
                    self.hub.store.load(self._frames_name(panel, scope, number))
                return item, base64.b64decode(saved["data"])
        raise HTTPException(404, "No such picture")

    def find(self, panel, scope, number):
        """A still of it: a GIF's first frame."""
        return self.animation(panel, scope, number)[1][:FRAME_BYTES]

    def add(self, panel, scope, raw, kind, by, durations=None):
        number = asset_id(raw)
        items = [i for i in self.items(panel, scope) if i["id"] != number]
        if len(items) >= (PUBLIC_MAX if scope == "public" else PRIVATE_MAX):
            raise HTTPException(409, "That gallery is full, delete something first")
        item = {"id": number, "kind": kind, "by": by, "at": int(time.time())}
        data = base64.b64encode(raw).decode()
        if kind == "gif":
            item["durations"] = durations
            self.hub.store.save(self._frames_name(panel, scope, number), {"data": data})
        else:
            item["data"] = data
        self.store(panel, scope, items + [item])
        return number

    def forget(self, panel):
        for item in self.state(panel)["items"]:
            if item["kind"] == "gif":
                self.hub.store.delete(self._frames_name(panel, "mine", item["id"]))

    @staticmethod
    def listing(items):
        return {"items": [{k: i.get(k) for k in ("id", "kind", "by", "at")} for i in reversed(items)]}

    # ── signed-in routes ──
    def routes(self, router):
        @router.get("/{scope}")
        def listing(scope: str, panel: Panel = Depends(current_panel)):
            return self.listing(self.items(panel, scope))

        @router.post("")
        def save(request: Save, panel: Panel = Depends(current_panel)):
            by = self.hub.features["messages"].display_name(panel)
            source = self.hub.features[request.source]
            if request.source == "gif":
                state = source.state(panel)
                if not state["frames"]:
                    raise HTTPException(400, "There's nothing to save yet")
                frames = base64.b64decode(state["frames"])
                return {"id": self.add(panel, request.scope, frames, "gif", by, state["durations"])}
            raw = source.raw(panel)
            if raw is None:
                raise HTTPException(400, "There's nothing to save yet")
            kind = "drawing" if request.source == "draw" else "picture"
            return {"id": self.add(panel, request.scope, raw, kind, by)}

        @router.get("/{scope}/{number}")
        def image(scope: str, number: str, panel: Panel = Depends(current_panel)):
            return Response(self.find(panel, scope, number), media_type="application/octet-stream")

        @router.post("/{scope}/{number}/show")
        async def show(scope: str, number: str, panel: Panel = Depends(current_panel)):
            item, raw = self.animation(panel, scope, number)
            if item["kind"] == "gif":
                target = self.hub.features["gif"]
                target.set(panel, raw, item["durations"])
            else:
                target = self.hub.features["picture"]
                target.set(panel, raw)
            panel.save(target.name)
            self.hub.pick(panel, target.name)
            await self.hub.refresh(panel)
            panel.wake()
            return {"ok": True}

        @router.delete("/{scope}/{number}")
        def delete(scope: str, number: str, panel: Panel = Depends(current_panel)):
            self.find(panel, scope, number)
            self.store(panel, scope, [i for i in self.items(panel, scope) if i["id"] != number])
            return {"ok": True}

    # ── the public guest page: look and add, never delete ──
    def limit(self, request):
        now = time.time()
        address = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip() \
            or (request.client.host if request.client else "?")
        while self.recent_posts and now - self.recent_posts[0] > 600:
            self.recent_posts.popleft()
        if len(self.recent_posts) >= GUEST_PER_10_MIN or now - self.last_post.get(address, 0) < GUEST_GAP_S:
            raise HTTPException(429, "Slow down a little and try again soon")
        self.recent_posts.append(now)
        self.last_post = {a: t for a, t in self.last_post.items() if now - t < GUEST_GAP_S}
        self.last_post[address] = now

    def _guest_routes(self, router):
        @router.get("/gallery")
        def listing():
            return self.listing(self.public())

        @router.get("/gallery/{number}")
        def image(number: str):
            return Response(self.find(None, "public", number), media_type="application/octet-stream")

        @router.post("/gallery")
        async def post(request: Request):
            raw = await read_pixels(request)
            if not any(raw):
                raise HTTPException(400, "Draw something first")
            self.limit(request)
            return {"id": self.add(None, "public", raw, "drawing", "Guest")}
