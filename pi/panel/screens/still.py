"""Draw, Picture and Custom Music: one still image."""

from .base import Screen, picture


class Still(Screen):
    def __init__(self, name, fade=True):
        self.name, self.fade = name, fade

    def view(self, ctx):
        asset = ctx.data.get("asset")
        ready = asset in ctx.images
        # Drawing keeps one scene so live strokes appear instantly.
        scene = (self.name, asset) if self.fade else self.name
        return scene, (asset, ready)

    def render(self, ctx):
        return picture(ctx, ctx.data.get("asset"))
