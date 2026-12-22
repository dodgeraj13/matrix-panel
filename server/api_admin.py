"""The admin page's calls, and the two open ones a new Pi uses to install."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from . import keys, pi_bundle
from .auth import admin

router = APIRouter(prefix="/api/admin", dependencies=[Depends(admin)])
open_router = APIRouter(prefix="/setup")


class NewPanel(BaseModel):
    name: str = Field(max_length=20)
    key: Optional[str] = Field(None, max_length=100)


class Keys(BaseModel):
    spotify_id: Optional[str] = Field(None, max_length=100)
    spotify_secret: Optional[str] = Field(None, max_length=100)
    mapbox_token: Optional[str] = Field(None, max_length=200)
    public_url: Optional[str] = Field(None, max_length=200, pattern=r"^(https?://[^\s]+)?$")


def _panel(request, name):
    panel = request.app.state.panels.get(name)
    if not panel:
        raise HTTPException(404, "No such panel")
    return panel


@router.get("/overview")
def overview(request: Request):
    state = request.app.state
    hub, registry = state.hub, state.registry
    return {
        "latest_version": state.pi_version,
        "keys": keys.masked(state.config, hub.store),
        "panels": [{
            "name": name, "fixed": registry.fixed(name), "online": panel.online,
            "last_seen": panel.last_seen or None, "showing": hub.showing(panel),
            "brightness": panel.settings["brightness"], "info": panel.info,
        } for name, panel in sorted(registry.panels.items())],
    }


@router.get("/panels/{name}/key")
def key(name: str, request: Request):
    _panel(request, name)
    return {"key": request.app.state.registry.keys[name]}


@router.get("/panels/{name}/frame")
def frame(name: str, request: Request):
    panel = _panel(request, name)
    if not panel.online or panel.frame is None:
        return Response(status_code=204)
    return Response(panel.frame, media_type="application/octet-stream")


@router.post("/panels")
async def add(new: NewPanel, request: Request):
    try:
        key = request.app.state.registry.add(new.name, new.key)
    except ValueError as error:
        raise HTTPException(400, str(error))
    return {"name": new.name, "key": key}


@router.delete("/panels/{name}")
async def remove(name: str, request: Request):
    """Revoke a key and delete that panel's saved settings and pictures."""
    state = request.app.state
    _panel(request, name)
    if state.registry.fixed(name):
        raise HTTPException(409, "That one is set in PANEL_KEYS on the server")
    panel = state.registry.remove(name)
    for feature in state.hub.features.values():
        feature.forget(panel)
        state.hub.store.delete("%s:%s" % (name, feature.name))
    state.hub.store.delete("%s:panel" % name)
    panel.wake()
    return {"ok": True}


@router.put("/keys")
async def save_keys(change: Keys, request: Request):
    state = request.app.state
    keys.save(state.config, state.hub.store, state.hub.providers, change.model_dump(exclude_none=True))
    return keys.masked(state.config, state.hub.store)


@router.get("/gallery")
def gallery(request: Request):
    feature = request.app.state.hub.features["gallery"]
    return feature.listing(feature.public())


@router.get("/gallery/{number}")
def picture(number: str, request: Request):
    feature = request.app.state.hub.features["gallery"]
    return Response(feature.find(None, "public", number), media_type="application/octet-stream")


@router.delete("/gallery/{number}")
async def delete_picture(number: str, request: Request):
    feature = request.app.state.hub.features["gallery"]
    feature.find(None, "public", number)
    feature.store(None, "public", [i for i in feature.public() if i["id"] != number])
    return {"ok": True}


@open_router.get("")
def script(request: Request):
    return Response(pi_bundle.setup_script(str(request.base_url)), media_type="text/plain")


@open_router.get("/pi.tar.gz")
def bundle():
    return Response(pi_bundle.archive(), media_type="application/gzip")
