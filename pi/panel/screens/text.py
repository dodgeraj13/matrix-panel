from PIL import ImageDraw

from .. import font
from .base import Screen, blank


def rgb(color):
    try:
        return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
    except (TypeError, ValueError):
        return (255, 255, 255)


class Text(Screen):
    def _layout(self, ctx):
        """(text, size, lines, height of the wrapped block)"""
        text = ctx.data.get("text") or ""
        size = int(ctx.data.get("size", 2))
        lines = font.wrap(text, (64 + size) // (4 * size))
        return text, size, lines, len(lines) * 6 * size - size

    def _offset(self, ctx):
        text, size, _, height = self._layout(ctx)
        speed = int(ctx.data.get("speed", 4))
        if ctx.data.get("scroll"):
            # Right to left, fully off one side before coming back.
            return int(ctx.now * speed * 8) % (font.width(text, size) + 64)
        if height <= 64:
            return 0
        spare = height - 64 + 2
        cycle = spare + 2 * speed * 3
        pos = int(ctx.now * speed * 3) % (cycle * 2)
        pos = pos if pos < cycle else cycle * 2 - pos
        return max(0, min(spare, pos - speed * 3))

    def view(self, ctx):
        data = ctx.data
        scene = ("text", data.get("text"), data.get("size"), data.get("scroll"), data.get("color"))
        return scene, self._offset(ctx)

    def fps(self, ctx):
        _, _, _, height = self._layout(ctx)
        if ctx.data.get("scroll"):
            return min(40, int(ctx.data.get("speed", 4)) * 8)
        return 15 if height > 64 else 0

    def render(self, ctx):
        img = blank()
        d = ImageDraw.Draw(img)
        text, size, lines, height = self._layout(ctx)
        color = rgb(ctx.data.get("color"))
        offset = self._offset(ctx)
        if ctx.data.get("scroll"):
            font.draw(d, 64 - offset, (64 - 5 * size) // 2, text.replace("\n", " "), color, size)
            return img
        top = (64 - height) // 2 if height <= 64 else 1 - offset
        for i, line in enumerate(lines):
            font.centered(d, top + i * 6 * size, line, color, size)
        return img
