from PIL import ImageDraw

from .. import SIZE, font
from .base import Screen, blank, picture


def bar_width(ctx):
    """Progress bar length, advanced locally between server updates."""
    music = ctx.data
    duration = music.get("duration_ms") or 0
    if not music.get("playing") or duration <= 0:
        return 0
    position = (music.get("now_progress_ms") or 0) + ctx.since * 1000
    return max(0, min(SIZE, int(SIZE * position / duration)))


class Spotify(Screen):
    def view(self, ctx):
        if not ctx.data.get("linked"):
            return "spotify-unlinked", None
        asset = ctx.data.get("asset")
        return ("art", asset), (asset in ctx.images, bar_width(ctx))

    def render(self, ctx):
        music = ctx.data
        if not music.get("linked"):
            img = blank()
            d = ImageDraw.Draw(img)
            font.centered(d, 24, "SPOTIFY", (30, 215, 96))
            font.centered(d, 34, "NOT LINKED", (120, 120, 120))
            return img

        img = picture(ctx, music.get("asset"))
        width = bar_width(ctx)
        if music.get("playing") and music.get("duration_ms"):
            d = ImageDraw.Draw(img)
            d.line((0, SIZE - 1, SIZE - 1, SIZE - 1), fill=(40, 40, 40))
            if width:
                d.line((0, SIZE - 1, width - 1, SIZE - 1), fill=(255, 255, 255))
        return img
