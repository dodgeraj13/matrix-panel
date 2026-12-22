from PIL import ImageDraw

from .. import font
from .base import blank


class Connecting:
    def view(self, ctx):
        return "connecting", None

    def render(self, ctx):
        img = blank()
        font.centered(ImageDraw.Draw(img), 29, "CONNECTING", (70, 110, 140))
        return img


class Off:
    def view(self, ctx):
        return "off", None

    def render(self, ctx):
        return blank()
