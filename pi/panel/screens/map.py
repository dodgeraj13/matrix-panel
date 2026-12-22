"""Commute: drive time and weather at the destination, and the route."""

from PIL import ImageDraw

from .. import font
from .base import Screen, blank, picture
from .weather import temp_color

SWAP_S = 10


def duration(minutes):
    """A big number and a small unit: the pixel font's M looks like an H."""
    if minutes >= 60:
        return "%d:%02d" % divmod(minutes, 60), "HRS"
    return str(minutes), "MIN"


class Map(Screen):
    def _page(self, ctx):
        view = ctx.data.get("view", "alternate")
        if ctx.data.get("error") or view == "basic":
            return "basic"
        if view == "map":
            return "map"
        return "map" if int(ctx.now // SWAP_S) % 2 else "basic"

    def _label_width(self, ctx):
        return font.width("TO: " + (ctx.data.get("label") or ""))

    def _offset(self, ctx):
        spare = self._label_width(ctx) - 62
        if spare <= 0:
            return 0
        # Slide to the end and back, resting a moment at each side.
        cycle = spare + 16
        pos = int(ctx.now * 12) % (cycle * 2)
        pos = pos if pos < cycle else cycle * 2 - pos
        return max(0, min(spare, pos - 8))

    def view(self, ctx):
        data, page = ctx.data, self._page(ctx)
        if page == "map":
            return ("map", "route"), (data.get("asset"), data.get("asset") in ctx.images)
        return ("map", "basic"), (data.get("minutes"), data.get("temp"), data.get("error"),
                                  data.get("label"), self._offset(ctx))

    def fps(self, ctx):
        return 12 if self._page(ctx) == "basic" and self._label_width(ctx) > 62 else 2

    def render(self, ctx):
        data = ctx.data
        if self._page(ctx) == "map":
            return picture(ctx, data.get("asset"))
        img = blank()
        d = ImageDraw.Draw(img)
        font.draw(d, 1 - self._offset(ctx), 2, "TO: " + (data.get("label") or ""), (255, 200, 50))
        d.line((0, 10, 63, 10), fill=(40, 40, 50))
        if data.get("error"):
            font.centered(d, 30, data["error"][:16], (220, 110, 90))
            return img
        units = data.get("units") or "imperial"
        if data.get("temp") is not None:
            font.centered(d, 14, "%d°" % data["temp"], temp_color(data["temp"], units), 3)
            font.draw(d, 3, 33, "L %d" % data["low"], (80, 160, 255))
            high = "H %d" % data["high"]
            font.draw(d, 61 - font.width(high), 33, high, (255, 110, 60))
        d.line((0, 41, 63, 41), fill=(40, 40, 50))
        number, unit = duration(data["minutes"])
        width = font.width(number, 3) + 3 + font.width(unit)
        x = max(0, (64 - width) // 2)
        font.draw(d, x, 45, number, (80, 220, 120), 3)
        font.draw(d, x + font.width(number, 3) + 3, 55, unit, (80, 220, 120))
        return img
