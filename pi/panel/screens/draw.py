from .base import picture


class Draw:
    def view(self, ctx):
        # One scene for every revision, so live strokes appear instantly
        # instead of crossfading.
        image_id = ctx.state.get("drawing")
        return "draw", (image_id, image_id in ctx.images)

    def render(self, ctx):
        return picture(ctx, ctx.state.get("drawing"))
