"""Timer and Stopwatch. Both count on the Pi's own clock between updates."""

import math

from PIL import ImageDraw

from .. import font
from .base import Screen, blank


def hms(seconds):
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    return "%d:%02d:%02d" % (hours, minutes, secs) if hours else "%02d:%02d" % (minutes, secs)


def big_time(d, y, text, color):
    font.centered(d, y, text, color, 3 if font.width(text, 3) <= 64 else 2)


def mix(a, b, t):
    return tuple(int(x + (y - x) * max(0.0, min(1.0, t))) for x, y in zip(a, b))


class Timer(Screen):
    def _remaining(self, ctx):
        if not ctx.data.get("end"):
            return None
        return max(0.0, (ctx.data.get("now_remaining") or 0) - ctx.since)

    def view(self, ctx):
        left = self._remaining(ctx)
        if left is None:
            key = None
        elif left <= 0:
            key = ("done", int(ctx.now * 2) % 2)
        else:
            key = (int(math.ceil(left)), int(ctx.now * 6) % 6 if left <= 10 else 0)
        return "timer", key

    def fps(self, ctx):
        return 8 if ctx.data.get("end") else 0

    def color(self, ctx, left):
        white, yellow, orange = (255, 255, 255), (255, 200, 0), (255, 80, 0)
        if left > 60:
            return white
        if left > 30:
            return mix(white, yellow, (60 - left) / 30)
        if left > 10:
            return mix(yellow, orange, (30 - left) / 20)
        pulse = 0.5 + 0.5 * math.sin(ctx.now * math.pi * 2)
        return (255, int(20 + 25 * pulse), 0)

    def render(self, ctx):
        img = blank()
        d = ImageDraw.Draw(img)
        left = self._remaining(ctx)
        if left is None:
            font.centered(d, 14, "TIMER", (80, 80, 80))
            big_time(d, 26, "--:--", (80, 80, 80))
            return img
        if left <= 0:
            color = (255, 0, 0) if int(ctx.now * 2) % 2 == 0 else (255, 255, 255)
            font.centered(d, 14, "DONE!", color, 2)
            big_time(d, 30, "00:00", color)
            return img
        color = self.color(ctx, left)
        font.centered(d, 12, "TIMER", (110, 110, 110))
        big_time(d, 24, hms(math.ceil(left)), color)
        total = ctx.data.get("duration") or 0
        if total:
            d.rectangle((2, 56, 61, 59), fill=(40, 40, 40))
            width = int(60 * min(1.0, left / total))
            if width:
                d.rectangle((2, 56, 1 + width, 59), fill=color)
        return img


class Stopwatch(Screen):
    def _elapsed(self, ctx):
        extra = ctx.since if ctx.data.get("running") else 0
        return (ctx.data.get("now_elapsed") or 0) + extra

    def view(self, ctx):
        return "stopwatch", (int(self._elapsed(ctx)), ctx.data.get("running"))

    def fps(self, ctx):
        return 8 if ctx.data.get("running") else 0

    def render(self, ctx):
        img = blank()
        d = ImageDraw.Draw(img)
        elapsed = self._elapsed(ctx)
        running = ctx.data.get("running")
        # Green to cyan to white, every five minutes, as before.
        phase = (elapsed % 300) / 300.0
        color = (mix((0, 180, 80), (50, 255, 255), phase * 2) if phase < 0.5
                 else mix((50, 255, 255), (255, 255, 255), phase * 2 - 1))
        if not running and not elapsed:
            color = (80, 80, 80)
        font.centered(d, 12, "STOPWATCH", (50, 180, 80) if running else (110, 110, 110))
        big_time(d, 28, hms(elapsed), color)
        if not running and elapsed:
            font.centered(d, 48, "PAUSED", (130, 130, 130))
        return img
