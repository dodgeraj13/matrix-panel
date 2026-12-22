import math
import time

from PIL import ImageDraw

from .. import font
from .base import Screen, blank, clock_text

MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
DAYS = "MON TUE WED THU FRI SAT SUN".split()


def point(radius, degrees):
    a = math.radians(degrees - 90)
    return 32 + radius * math.cos(a), 32 + radius * math.sin(a)


def analog(t):
    img = blank()
    d = ImageDraw.Draw(img)
    d.ellipse((2, 2, 62, 62), outline=(220, 230, 255))
    for hour in range(12):
        d.line((point(25, hour * 30), point(30, hour * 30)), fill=(102, 102, 102))
    for text, x, y in (("12", 29, 9), ("3", 52, 30), ("6", 31, 51), ("9", 10, 30)):
        font.draw(d, x, y, text, (204, 204, 204))
    d.line(((32, 32), point(25, t.tm_min * 6)), fill=(120, 200, 255), width=2)
    d.line(((32, 32), point(17, (t.tm_hour % 12) * 30 + t.tm_min / 2)), fill=(255, 210, 120), width=3)
    d.ellipse((30, 30, 34, 34), fill=(255, 255, 255))
    return img


def digital(t):
    img = blank()
    d = ImageDraw.Draw(img)
    font.centered(d, 16, clock_text(t), (255, 255, 255), 3)
    font.centered(d, 38, "%s %d" % (MONTHS[t.tm_mon - 1], t.tm_mday), (150, 150, 150), 1)
    font.centered(d, 47, DAYS[t.tm_wday], (110, 130, 160), 1)
    return img


class Clock(Screen):
    def view(self, ctx):
        t = time.localtime()
        face = ctx.data.get("face", "analog")
        return ("clock", face), (t.tm_hour, t.tm_min, t.tm_mday)

    def render(self, ctx):
        return (digital if ctx.data.get("face") == "digital" else analog)(time.localtime())
