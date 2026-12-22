"""The three calls the Pi makes."""

import asyncio
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from .auth import current_panel
from .panel import FRAME_BYTES, Panel

router = APIRouter(prefix="/api/device")
HOLD_S = 25          # how long a quiet poll stays open
STEP_S = 3           # how often to re-check Spotify while waiting


async def refresh(app, panel: Panel):
    """Bring outside data up to date, off the event loop."""
    s = panel.settings
    if s["mode"] == "spotify" and app.state.spotify.ready:
        await asyncio.to_thread(panel.player.refresh, app.state.spotify, panel)
    if panel.needs_weather() and s["location"]:
        await asyncio.to_thread(app.state.weather.get, s["location"], s["units"])


@router.get("/poll")
async def poll(request: Request, tag: str = "", panel: Panel = Depends(current_panel)):
    end = time.monotonic() + request.app.state.hold_s
    while True:
        changed = panel.changed      # grab first, so no change slips past
        panel.last_seen = time.time()
        await refresh(request.app, panel)
        doc = panel.document(request.app.state.weather)
        remaining = end - time.monotonic()
        if doc["tag"] != tag or remaining <= 0:
            return doc
        try:
            await asyncio.wait_for(changed.wait(), min(STEP_S, remaining))
        except asyncio.TimeoutError:
            pass


@router.get("/image/{image_id}")
def image(image_id: str, panel: Panel = Depends(current_panel)):
    raw = panel.image(image_id)
    if raw is None:
        raise HTTPException(404, "No such image")
    return Response(raw, media_type="application/octet-stream")


@router.post("/frame")
async def frame(request: Request, panel: Panel = Depends(current_panel)):
    body = await request.body()
    if len(body) != FRAME_BYTES:
        raise HTTPException(400, "A frame is %d bytes" % FRAME_BYTES)
    panel.frame = body
    return {"ok": True}
