"""How to join the Wi-Fi setup hotspot, shown while the Pi is offline."""

from PIL import ImageDraw

from .. import font
from .base import Screen, blank

BLUE, WHITE, GREY, AMBER = (95, 212, 255), (235, 240, 248), (110, 130, 160), (255, 180, 84)


class Setup(Screen):
    def view(self, ctx):
        return "setup", tuple(sorted(ctx.data.items()))

    def render(self, ctx):
        img = blank()
        d = ImageDraw.Draw(img)
        data = ctx.data
        if not data.get("ssid"):
            font.centered(d, 29, data.get("message") or "WIFI", AMBER)
            return img
        font.centered(d, 2, data.get("message") or "WIFI SETUP", AMBER)
        font.centered(d, 13, "JOIN", GREY)
        font.centered(d, 21, data["ssid"].upper(), WHITE)
        font.centered(d, 33, "PASSWORD", GREY)
        font.centered(d, 41, data["password"], BLUE)
        font.centered(d, 54, data["address"], GREY)
        return img
