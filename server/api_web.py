"""Calls shared by the whole web page. Feature routes live in features/."""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from .auth import current_panel
from .panel import Panel

router = APIRouter(prefix="/api")

Mode = Literal["off", "spotify", "custom", "draw", "picture", "weather", "clock", "stocks", "mlb",
               "map", "text", "gif", "timer", "stopwatch", "screensaver"]


class Settings(BaseModel):
    mode: Optional[Mode] = None
    brightness: Optional[int] = Field(None, ge=0, le=100)
    rotation: Optional[Literal[0, 90, 180, 270]] = None


class Notification(BaseModel):
    text: str = Field(min_length=1, max_length=90)
    title: str = Field("", max_length=15)
    seconds: float = Field(6, ge=2, le=30)


@router.get("/status")
def status(request: Request, panel: Panel = Depends(current_panel)):
    hub = request.app.state.hub
    return {"name": panel.name, "online": panel.online, "settings": panel.settings,
            "showing": hub.showing(panel),
            "inbox": len(hub.features["messages"].state(panel)["inbox"])}


@router.post("/settings")
async def settings(change: Settings, request: Request, panel: Panel = Depends(current_panel)):
    hub = request.app.state.hub
    panel.settings.update(change.model_dump(exclude_none=True))
    panel.save("panel")
    if change.mode:
        for feature in hub.takeovers:
            feature.mode_picked(panel)
    await hub.refresh(panel)
    panel.wake()
    return {"settings": panel.settings}


@router.get("/frame")
def frame(panel: Panel = Depends(current_panel)):
    if not panel.online or panel.frame is None:
        return Response(status_code=204)
    return Response(panel.frame, media_type="application/octet-stream")


@router.post("/notify")
async def notify(note: Notification, panel: Panel = Depends(current_panel)):
    panel.notify(note.title, note.text, note.seconds)
    panel.wake()
    return {"ok": True, "panel_online": panel.online}
