"""Something sent through a guest link: a drawing or photo, or a GIF."""

from .gif import Gif


class Visit(Gif):
    def view(self, ctx):
        asset = ctx.data.get("asset")
        ready = asset in ctx.images
        if len(ctx.data.get("durations") or []) > 1:
            return ("visit", asset), (ready, self._index(ctx))
        return "visit", (asset, ready)          # live strokes appear instantly, without fading
