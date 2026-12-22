"""A message from another panel. It stays until it's dismissed on the web."""

from PIL import ImageDraw

from .. import font
from .base import Screen, blank, picture

HEAD, NAME = (20, 60, 120), (190, 220, 255)


class Message(Screen):
    def _layout(self, ctx):
        text = ctx.data.get("text") or ""
        size = 2 if len(font.wrap(text, 8)) <= 4 and all(len(w) <= 8 for w in text.split()) else 1
        lines = font.wrap(text, 8 if size == 2 else 16)
        return lines, size, len(lines) * 6 * size

    def _offset(self, ctx):
        spare = self._layout(ctx)[2] - 53
        if spare <= 0:
            return 0
        cycle = spare + 30
        pos = int(ctx.now * 10) % (cycle * 2)
        pos = pos if pos < cycle else cycle * 2 - pos
        return max(0, min(spare, pos - 15))

    def view(self, ctx):
        data = ctx.data
        asset = data.get("asset")
        return ("message", data.get("id")), (data.get("count"), asset in ctx.images,
                                             0 if asset else self._offset(ctx))

    def fps(self, ctx):
        return 10 if not ctx.data.get("asset") and self._layout(ctx)[2] > 53 else 0

    def render(self, ctx):
        data = ctx.data
        sender = data.get("from") or ""
        more = "+%d" % (data["count"] - 1) if data.get("count", 1) > 1 else ""
        if data.get("asset"):
            img = picture(ctx, data["asset"])
            d = ImageDraw.Draw(img)
            caption = sender + (": " + data["text"] if data.get("text") else "")
            d.rectangle((0, 56, 63, 63), fill=(0, 0, 0))
            font.draw(d, 1, 57, caption[:16], NAME)
            return img
        img = blank()
        d = ImageDraw.Draw(img)
        lines, size, height = self._layout(ctx)
        top = 10 + max(0, (54 - height) // 2) - self._offset(ctx)
        for i, line in enumerate(lines):
            font.centered(d, top + i * 6 * size, line, (255, 255, 255), size)
        d.rectangle((0, 0, 63, 8), fill=HEAD)          # drawn last, over scrolled text
        font.draw(d, 2, 2, sender[:12], NAME)
        if more:
            font.draw(d, 62 - font.width(more), 2, more, (255, 210, 90))
        return img
