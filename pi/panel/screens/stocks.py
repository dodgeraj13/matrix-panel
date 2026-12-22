from PIL import ImageDraw

from .. import font
from .base import Screen, blank

UP, DOWN, WEEK = (80, 220, 80), (220, 80, 80), (80, 150, 220)


def price_text(price):
    if price >= 10000:
        return "$%s" % format(int(round(price)), ",")
    if price >= 100:
        return "$%.2f" % price
    if price >= 1:
        return "$%.3f" % price
    return "$%.5f" % price


def fitted(d, y, text, color, size=2):
    """Centered, shrinking to the small size if it wouldn't fit."""
    if font.width(text, size) > 64:
        size = 1
    font.centered(d, y, text, color, size)


def sparkline(d, values, top, bottom, color):
    if len(values) < 2:
        return
    low, span = min(values), (max(values) - min(values)) or 1
    d.line([(13 + i * 50 / (len(values) - 1), bottom - (v - low) / span * (bottom - top))
            for i, v in enumerate(values)], fill=color)


class Stocks(Screen):
    def _quote(self, ctx):
        quotes = ctx.data.get("quotes") or []
        if not quotes:
            return {}
        return quotes[int(ctx.now // max(1, ctx.data.get("cycle", 5))) % len(quotes)]

    def view(self, ctx):
        q = self._quote(ctx)
        return ("stocks", q.get("symbol")), (q.get("price"), q.get("pct"))

    def fps(self, ctx):
        return 4

    def render(self, ctx):
        img = blank()
        d = ImageDraw.Draw(img)
        q = self._quote(ctx)
        name = (q.get("symbol") or "STOCKS").replace("-USD", "").replace("-", "/")
        fitted(d, 2, name, (200, 200, 255))
        if q.get("price") is None:
            font.centered(d, 30, "LOADING", (130, 130, 150))
            return img
        color = UP if q["pct"] >= 0 else DOWN
        fitted(d, 15, price_text(q["price"]), (255, 255, 255))
        font.centered(d, 28, "%s%.2f%%" % ("▲" if q["pct"] >= 0 else "▼", abs(q["pct"])), color)
        for y, label, values, line in ((36, "1D", q.get("day") or [], color),
                                       (50, "1W", q.get("week") or [], WEEK)):
            d.line((0, y - 1, 63, y - 1), fill=(45, 45, 45))
            font.draw(d, 1, y + 3, label, (140, 140, 140))
            sparkline(d, values, y + 1, y + 12, line)
        return img
