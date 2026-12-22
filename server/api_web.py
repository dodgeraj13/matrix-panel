"""The calls the web page makes."""

import asyncio
import base64
import secrets
import time
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from .api_pi import refresh
from .auth import current_panel
from .panel import FRAME_BYTES, Panel, image_id

router = APIRouter(prefix="/api")
MAX_SAVED = 30


class Location(BaseModel):
    name: str = Field(max_length=60)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class Settings(BaseModel):
    mode: Optional[Literal["off", "spotify", "draw", "weather"]] = None
    brightness: Optional[int] = Field(None, ge=0, le=100)
    rotation: Optional[Literal[0, 90, 180, 270]] = None
    idle_brightness: Optional[int] = Field(None, ge=0, le=100)
    idle_delay: Optional[int] = Field(None, ge=0, le=3600)
    idle_show: Optional[Literal["weather", "art", "off"]] = None
    units: Optional[Literal["imperial", "metric"]] = None
    location: Optional[Location] = None


class Notification(BaseModel):
    text: str = Field(min_length=1, max_length=90)
    title: str = Field("", max_length=15)
    seconds: float = Field(6, ge=2, le=30)


@router.get("/status")
def status(request: Request, panel: Panel = Depends(current_panel)):
    s = panel.settings
    music = panel.player.view(bool(panel.data["spotify"]))
    return {
        "name": panel.name, "online": panel.online, "settings": s, "music": music,
        "weather": request.app.state.weather.cached(s["location"], s["units"]),
        "spotify_ready": request.app.state.spotify.ready,
        "saved": [item["id"] for item in panel.gallery],
    }


@router.post("/settings")
async def settings(change: Settings, request: Request, panel: Panel = Depends(current_panel)):
    panel.settings.update(change.model_dump(exclude_none=True))
    await asyncio.to_thread(panel.save)
    await refresh(request.app, panel)
    panel.wake()
    return {"settings": panel.settings}


@router.get("/frame")
def frame(panel: Panel = Depends(current_panel)):
    if not panel.online or panel.frame is None:
        return Response(status_code=204)
    return Response(panel.frame, media_type="application/octet-stream")


async def _pixels(request: Request):
    body = await request.body()
    if len(body) != FRAME_BYTES:
        raise HTTPException(400, "A drawing is %d bytes (64x64 RGB)" % FRAME_BYTES)
    return body


@router.get("/drawing")
def get_drawing(panel: Panel = Depends(current_panel)):
    return Response(panel.drawing() or bytes(FRAME_BYTES), media_type="application/octet-stream")


@router.put("/drawing")
async def put_drawing(request: Request, panel: Panel = Depends(current_panel)):
    panel.set_drawing(await _pixels(request))
    panel.wake()                                  # show it first, persist after
    await asyncio.to_thread(panel.save)
    return {"ok": True}


@router.post("/drawings")
def save_drawing(panel: Panel = Depends(current_panel)):
    raw = panel.drawing()
    if raw is None:
        raise HTTPException(400, "Draw something first")
    number = image_id(raw)
    gallery = [i for i in panel.gallery if i["id"] != number]
    if len(gallery) >= MAX_SAVED:
        raise HTTPException(409, "Gallery is full, delete one first")
    panel.gallery = gallery + [{"id": number, "data": panel.data["drawing"]}]
    panel.save_gallery()
    return {"id": number}


def _saved(panel, number):
    for item in panel.gallery:
        if item["id"] == number:
            return item
    raise HTTPException(404, "No such drawing")


@router.get("/drawings/{number}")
def saved_drawing(number: str, panel: Panel = Depends(current_panel)):
    return Response(base64.b64decode(_saved(panel, number)["data"]),
                    media_type="application/octet-stream")


@router.delete("/drawings/{number}")
def delete_drawing(number: str, panel: Panel = Depends(current_panel)):
    panel.gallery.remove(_saved(panel, number))
    panel.save_gallery()
    return {"ok": True}


@router.post("/notify")
async def notify(note: Notification, panel: Panel = Depends(current_panel)):
    panel.notify(note.title, note.text, note.seconds)
    panel.wake()
    return {"ok": True, "panel_online": panel.online}


@router.get("/cities")
def cities(q: str, request: Request, panel: Panel = Depends(current_panel)):
    try:
        return {"cities": request.app.state.weather.search(q[:60])}
    except Exception:
        raise HTTPException(502, "City search is unavailable")


@router.post("/spotify/login")
def spotify_login(request: Request, panel: Panel = Depends(current_panel)):
    client = request.app.state.spotify
    if not client.ready:
        raise HTTPException(503, "The server has no Spotify client id and secret")
    state = secrets.token_urlsafe(24)
    pending = request.app.state.logins
    for old in [k for k, (_, until) in pending.items() if until < time.time()]:
        del pending[old]
    pending[state] = (panel.name, time.time() + 600)
    return {"url": client.authorize_url(state)}


@router.get("/spotify/callback")
def spotify_callback(request: Request, state: str = "", code: str = ""):
    # No key here: Spotify sends the browser. The one-time state is the proof.
    name, until = request.app.state.logins.pop(state, (None, 0))
    if not name or until < time.time() or not code:
        raise HTTPException(400, "That sign-in link has expired, start again")
    panel = request.app.state.panels[name]
    try:
        panel.data["spotify"] = request.app.state.spotify.exchange(code)
    except Exception as error:
        print("[spotify] sign-in failed: %r" % error, flush=True)
        raise HTTPException(502, "Spotify refused the sign-in. Check the server's client id, "
                                 "client secret and redirect address")
    panel.player.next_sample = 0
    panel.save()
    return RedirectResponse("/")


@router.post("/spotify/unlink")
async def spotify_unlink(panel: Panel = Depends(current_panel)):
    panel.data["spotify"] = None
    panel.wake()
    await asyncio.to_thread(panel.save)
    return {"ok": True}
