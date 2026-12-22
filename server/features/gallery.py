"""Saved pictures: a private gallery per panel and one public gallery shared by
all of them. Anyone can add to the public one from the guest drawing page."""

import base64
import time
from collections import deque
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from ..auth import current_panel
from ..panel import Panel, asset_id
from .base import Feature, read_pixels

PRIVATE_MAX = 40
PUBLIC_MAX = 100
GUEST_GAP_S = 20          # one guest post per address this often
GUEST_PER_10_MIN = 30     # and this many from everyone together


class Save(BaseModel):
    source: Literal["draw", "picture"] = "draw"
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

    def store(self, panel, scope, items):
        if scope == "public":
            self._public = items
            self.hub.store.save("public:gallery", {"items": items})
        else:
            self.state(panel)["items"] = items
            panel.save(self.name)

    def find(self, panel, scope, number):
        for item in self.items(panel, scope):
            if item["id"] == number:
                return base64.b64decode(item["data"])
        raise HTTPException(404, "No such picture")

    def add(self, panel, scope, raw, kind, by):
        number = asset_id(raw)
        items = [i for i in self.items(panel, scope) if i["id"] != number]
        if len(items) >= (PUBLIC_MAX if scope == "public" else PRIVATE_MAX):
            raise HTTPException(409, "That gallery is full, delete something first")
        items.append({"id": number, "kind": kind, "by": by, "at": int(time.time()),
                      "data": base64.b64encode(raw).decode()})
        self.store(panel, scope, items)
        return number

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
            raw = self.hub.features[request.source].raw(panel)
            if raw is None:
                raise HTTPException(400, "There's nothing to save yet")
            by = self.hub.features["messages"].display_name(panel)
            kind = "drawing" if request.source == "draw" else "picture"
            return {"id": self.add(panel, request.scope, raw, kind, by)}

        @router.get("/{scope}/{number}")
        def image(scope: str, number: str, panel: Panel = Depends(current_panel)):
            return Response(self.find(panel, scope, number), media_type="application/octet-stream")

        @router.post("/{scope}/{number}/show")
        async def show(scope: str, number: str, panel: Panel = Depends(current_panel)):
            picture = self.hub.features["picture"]
            picture.set(panel, self.find(panel, scope, number))
            panel.save(picture.name)
            panel.settings["mode"] = "picture"
            panel.save("panel")
            for feature in self.hub.takeovers:
                feature.mode_picked(panel)
            panel.wake()
            return {"ok": True}

        @router.delete("/{scope}/{number}")
        def delete(scope: str, number: str, panel: Panel = Depends(current_panel)):
            self.find(panel, scope, number)
            self.store(panel, scope, [i for i in self.items(panel, scope) if i["id"] != number])
            return {"ok": True}

    # ── the public guest page: look and add, never delete ──
    def _limit(self, request):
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
            self._limit(request)
            return {"id": self.add(None, "public", raw, "drawing", "Guest")}
