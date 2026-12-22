"""Draw, Picture and Custom Music: one still image."""

from .base import Screen, nothing, picture


class Still(Screen):
    def __init__(self, name, fade=True, missing=None):
        self.name, self.fade, self.missing = name, fade, missing

    def view(self, ctx):
        asset = ctx.data.get("asset")
        ready = asset in ctx.images
        # Drawing keeps one scene so live strokes appear instantly.
        scene = (self.name, asset) if self.fade else self.name
        return scene, (asset, ready)

    def render(self, ctx):
        if self.missing and not ctx.data.get("asset"):
            return nothing(self.missing)
        return picture(ctx, ctx.data.get("asset"))
