import time

from PIL import ImageDraw

from .. import font
from .base import blank


def kind(code):
    """Collapse Open-Meteo (WMO) weather codes into the icons we draw."""
    if code is None:
        return "cloud"
    if code <= 1:
        return "clear"
    if code <= 3:
        return "cloud"
    if code in (45, 48):
        return "fog"
    if 71 <= code <= 77 or code in (85, 86):
        return "snow"
    if code >= 95:
        return "storm"
    return "rain"


LABELS = {"clear": "CLEAR", "cloud": "CLOUDY", "fog": "FOG",
          "rain": "RAIN", "snow": "SNOW", "storm": "STORM"}


def temp_color(temp, units):
    f = temp if units == "imperial" else temp * 9 / 5 + 32
    if f < 45:
        return (90, 170, 255)
    if f < 65:
        return (120, 230, 200)
    if f < 80:
        return (255, 220, 90)
    return (255, 120, 60)


def icon(d, x, y, what, is_day):
    """A 14x14 weather icon with its top-left corner at (x, y)."""
    if what == "clear" and is_day:
        d.ellipse((x + 4, y + 4, x + 9, y + 9), fill=(255, 200, 40))
        for px, py in ((6, 0), (7, 0), (6, 13), (7, 13), (0, 6), (0, 7), (13, 6), (13, 7),
                       (2, 2), (11, 2), (2, 11), (11, 11)):
            d.point((x + px, y + py), fill=(255, 170, 30))
        return
    if what == "clear":
        d.ellipse((x + 3, y + 2, x + 11, y + 10), fill=(200, 210, 255))
        d.ellipse((x + 6, y + 1, x + 13, y + 8), fill=(0, 0, 0))
        return
    cloud = (150, 160, 175)
    d.ellipse((x + 1, y + 3, x + 7, y + 9), fill=cloud)
    d.ellipse((x + 4, y + 0, x + 11, y + 8), fill=cloud)
    d.ellipse((x + 8, y + 3, x + 13, y + 9), fill=cloud)
    d.rectangle((x + 3, y + 6, x + 11, y + 9), fill=cloud)
    if what == "rain":
        for px in (3, 7, 11):
            d.line((x + px, y + 11, x + px - 1, y + 13), fill=(70, 150, 255))
    elif what == "snow":
        for px, py in ((3, 11), (7, 13), (11, 11)):
            d.point((x + px, y + py), fill=(255, 255, 255))
    elif what == "storm":
        d.line((x + 8, y + 9, x + 6, y + 12, x + 8, y + 12, x + 6, y + 13), fill=(255, 220, 40))
    elif what == "fog":
        for py in (11, 13):
            d.line((x + 1, y + py, x + 12, y + py), fill=(110, 120, 130))


def clock_text():
    t = time.localtime()
    return "%d:%02d" % (t.tm_hour % 12 or 12, t.tm_min)


class Weather:
    def view(self, ctx):
        w = ctx.state.get("weather") or {}
        return "weather", (clock_text(), w.get("updated"), w.get("error"), w.get("city"))

    def render(self, ctx):
        img = blank()
        d = ImageDraw.Draw(img)
        w = ctx.state.get("weather") or {}
        if w.get("temp") is None:
            font.centered(d, 24, "WEATHER", (150, 160, 180))
            font.centered(d, 34, w.get("error") or "LOADING", (200, 130, 100))
            return img

        units = w.get("units", "imperial")
        what = kind(w.get("code"))
        font.centered(d, 2, (w.get("city") or "")[:16], (110, 130, 160))
        icon(d, 2, 10, what, w.get("is_day", True))
        temp = "%d°" % w["temp"]
        x = 18 + max(0, (46 - font.width(temp, 3)) // 2)
        font.draw(d, x, 10, temp, temp_color(w["temp"], units), 3)
        font.centered(d, 28, LABELS[what], (170, 180, 200))

        hi, lo = w.get("high"), w.get("low")
        if hi is not None and lo is not None:
            font.draw(d, 3, 37, "H %d°" % hi, temp_color(hi, units))
            text = "L %d°" % lo
            font.draw(d, 61 - font.width(text), 37, text, temp_color(lo, units))
        d.line((0, 45, 63, 45), fill=(35, 40, 50))

        if w.get("sunrise"):
            font.draw(d, 3, 49, "↑" + w["sunrise"], (240, 210, 110))
        if w.get("sunset"):
            text = "↓" + w["sunset"]
            font.draw(d, 61 - font.width(text), 49, text, (190, 170, 255))
        if w.get("humidity") is not None:
            font.draw(d, 3, 57, "%d%%" % w["humidity"], (100, 180, 255))
        now = clock_text()
        font.draw(d, 61 - font.width(now), 57, now, (200, 205, 220))
        return img
