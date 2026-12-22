from .. import FRAME_BYTES
from .base import Screen, nothing, picture


class Gif(Screen):
    def _index(self, ctx):
        durations = ctx.data.get("durations") or []
        raw = ctx.images.get(ctx.data.get("asset"))
        if not durations or raw is None:
            return 0
        at = int(ctx.now * 1000) % sum(durations)
        for i, length in enumerate(durations):
            at -= length
            if at < 0:
                return min(i, len(raw) // FRAME_BYTES - 1)
        return 0

    def view(self, ctx):
        asset = ctx.data.get("asset")
        return ("gif", asset), (asset in ctx.images, self._index(ctx))

    def fps(self, ctx):
        durations = ctx.data.get("durations") or []
        return min(40, 1000 // max(1, min(durations))) if len(durations) > 1 else 0

    def render(self, ctx):
        if not ctx.data.get("asset"):
            return nothing("GIF")
        return picture(ctx, ctx.data.get("asset"), self._index(ctx))
