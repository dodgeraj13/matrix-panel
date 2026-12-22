"""Custom Music: album art you pick, optionally rotating through several."""

import asyncio
import base64
import time

from fastapi import Depends, HTTPException, Response
from pydantic import BaseModel, Field

from ..auth import current_panel
from ..panel import Panel, asset_id
from ..providers.spotify import is_art_url
from .base import Feature

MAX_ITEMS = 10


class Pick(BaseModel):
    image_url: str = Field(max_length=400)
    title: str = Field("", max_length=100)
    artist: str = Field("", max_length=100)
    replace: bool = False          # show only this one


class Interval(BaseModel):
    interval: int = Field(ge=5, le=3600)


class Custom(Feature):
    name = screen = "custom"
    defaults = {"items": [], "interval": 30}

    def data(self, panel):
        state = self.state(panel)
        items = state["items"]
        if not items:
            return {"asset": None}
        item = items[int(time.time() // state["interval"]) % len(items)]
        return {"asset": panel.asset(base64.b64decode(item["art"]))}

    def _spotify(self, panel, action):
        spotify = self.hub.features["spotify"]
        if not spotify.client.ready:
            raise HTTPException(503, "The server has no Spotify client id and secret")
        try:
            return action(spotify.client, spotify.access_token(panel))
        except Exception as error:
            print("[custom] %r" % error, flush=True)
            raise HTTPException(502, "Spotify didn't answer that")

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            state = self.state(panel)
            return {"interval": state["interval"], "items": [
                {"id": i["id"], "title": i["title"], "artist": i["artist"]} for i in state["items"]]}

        @router.post("")
        async def interval(change: Interval, panel: Panel = Depends(current_panel)):
            return await self.apply(panel, {"interval": change.interval})

        @router.get("/search")
        def search(q: str, panel: Panel = Depends(current_panel)):
            return {"results": self._spotify(panel, lambda c, t: c.search(t, q[:80]))}

        @router.get("/artist/{artist_id}")
        def artist(artist_id: str, panel: Panel = Depends(current_panel)):
            if not artist_id.isalnum():
                raise HTTPException(400, "Bad artist id")
            return {"results": self._spotify(panel, lambda c, t: c.artist_albums(t, artist_id))}

        @router.post("/add")
        async def add(pick: Pick, panel: Panel = Depends(current_panel)):
            if not is_art_url(pick.image_url):
                raise HTTPException(400, "Pick a picture from the Spotify results")
            state = self.state(panel)
            if not pick.replace and len(state["items"]) >= MAX_ITEMS:
                raise HTTPException(409, "The rotation is full (%d)" % MAX_ITEMS)
            try:
                raw = await asyncio.to_thread(self.hub.features["spotify"].client.art, pick.image_url)
            except Exception:
                raise HTTPException(502, "Couldn't download that picture")
            item = {"id": asset_id(raw), "title": pick.title, "artist": pick.artist,
                    "art": base64.b64encode(raw).decode()}
            kept = [] if pick.replace else [i for i in state["items"] if i["id"] != item["id"]]
            state["items"] = kept + [item]
            self.changed(panel)
            return {"ok": True}

        @router.get("/art/{number}")
        def art(number: str, panel: Panel = Depends(current_panel)):
            for item in self.state(panel)["items"]:
                if item["id"] == number:
                    return Response(base64.b64decode(item["art"]), media_type="application/octet-stream")
            raise HTTPException(404, "No such picture")

        @router.delete("/{number}")
        async def remove(number: str, panel: Panel = Depends(current_panel)):
            state = self.state(panel)
            state["items"] = [i for i in state["items"] if i["id"] != number]
            self.changed(panel)
            return {"ok": True}
