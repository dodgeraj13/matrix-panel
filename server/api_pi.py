"""The three calls the Pi makes."""

import asyncio
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from .auth import current_panel
from .features.base import read_pixels
from .panel import Panel

router = APIRouter(prefix="/api/device")
HOLD_S = 25          # how long a quiet poll stays open
STEP_S = 3           # how often to re-check outside data while waiting


@router.get("/poll")
async def poll(request: Request, tag: str = "", offset: Optional[int] = Query(None, ge=-840, le=840),
               panel: Panel = Depends(current_panel)):
    hub = request.app.state.hub
    # The Pi's time zone, so schedules run on local time wherever the server is.
    if offset is not None and panel.settings.get("utc_offset") != offset:
        panel.settings["utc_offset"] = offset
        panel.save("panel")
    end = time.monotonic() + request.app.state.hold_s
    while True:
        changed = panel.changed      # grab first, so no change slips past
        panel.last_seen = time.time()
        await hub.refresh(panel)
        doc = hub.document(panel)
        remaining = end - time.monotonic()
        if doc["tag"] != tag or remaining <= 0:
            return doc
        try:
            await asyncio.wait_for(changed.wait(), min(STEP_S, remaining))
        except asyncio.TimeoutError:
            pass


@router.get("/image/{number}")
def image(number: str, panel: Panel = Depends(current_panel)):
    raw = panel.assets.get(number)
    if raw is None:
        raise HTTPException(404, "No such image")
    return Response(raw, media_type="application/octet-stream")


@router.post("/frame")
async def frame(request: Request, panel: Panel = Depends(current_panel)):
    panel.frame = await read_pixels(request)
    return {"ok": True}
