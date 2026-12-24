"""Draw, Picture and GIF: content you make or upload."""

import asyncio
import base64
import io

from fastapi import Depends, HTTPException, Request, Response
from PIL import Image

from ..auth import current_panel
from ..panel import FRAME_BYTES, Panel
from .base import Feature, read_pixels

GIF_MAX_UPLOAD = 6_000_000
GIF_MAX_FRAMES = 100
GIF_MAX_SOURCE_FRAMES = 1500     # decoding is per frame, so a huge one would tie up the server


class StillImage(Feature):
    """A single 64x64 picture: GET and PUT /api/<name>/image."""

    defaults = {"image": None}

    def raw(self, panel):
        data = self.state(panel)["image"]
        return base64.b64decode(data) if data else None

    def set(self, panel, raw):
        self.state(panel)["image"] = base64.b64encode(raw).decode()

    def data(self, panel):
        raw = self.raw(panel)
        return {"asset": panel.asset(raw) if raw else None}

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            return {"has_image": self.raw(panel) is not None}

        @router.get("/image")
        def image(panel: Panel = Depends(current_panel)):
            return Response(self.raw(panel) or bytes(FRAME_BYTES), media_type="application/octet-stream")

        @router.put("/image")
        async def upload(request: Request, panel: Panel = Depends(current_panel)):
            self.set(panel, await read_pixels(request))
            panel.wake()                                   # show it first, persist after
            await asyncio.to_thread(panel.save, self.name)
            return {"ok": True}


class Draw(StillImage):
    name = screen = "draw"


class Picture(StillImage):
    name = screen = "picture"


def decode_gif(body):
    """Full 64x64 frames (letterboxed) and their durations in milliseconds."""
    source = Image.open(io.BytesIO(body))
    if source.width * source.height > 4_000_000:
        raise ValueError("too large")
    total = getattr(source, "n_frames", 1)
    if total > GIF_MAX_SOURCE_FRAMES:
        raise ValueError("too long")
    step = max(1, -(-total // GIF_MAX_FRAMES))       # skip frames if it's very long
    frames, durations = [], []
    for index in range(total):
        source.seek(index)
        length = max(20, source.info.get("duration") or 100)
        if index % step:
            durations[-1] += length
            continue
        frame = source.convert("RGBA")
        flat = Image.new("RGBA", frame.size, (0, 0, 0, 255))
        flat.alpha_composite(frame)
        flat.thumbnail((64, 64), Image.LANCZOS)
        square = Image.new("RGB", (64, 64))
        square.paste(flat.convert("RGB"), ((64 - flat.width) // 2, (64 - flat.height) // 2))
        frames.append(square.tobytes())
        durations.append(length)
    return b"".join(frames), durations


class Gif(Feature):
    name = screen = "gif"
    defaults = {"frames": None, "durations": []}

    def set(self, panel, frames, durations):
        state = self.state(panel)
        state["frames"], state["durations"] = base64.b64encode(frames).decode(), durations

    def data(self, panel):
        state = self.state(panel)
        if not state["frames"]:
            return {"asset": None}
        return {"asset": panel.asset(base64.b64decode(state["frames"])), "durations": state["durations"]}

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            return {"frames": len(self.state(panel)["durations"])}

        @router.put("")
        async def upload(request: Request, panel: Panel = Depends(current_panel)):
            body = await request.body()
            if not body or len(body) > GIF_MAX_UPLOAD:
                raise HTTPException(413, "Choose a GIF under 6 MB")
            try:
                frames, durations = await asyncio.to_thread(decode_gif, body)
            except Exception:
                raise HTTPException(400, "That file couldn't be read as a GIF")
            self.set(panel, frames, durations)
            self.changed(panel)
            return {"ok": True, "frames": len(durations)}
