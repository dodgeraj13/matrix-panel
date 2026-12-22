from PIL import ImageDraw

from .. import font
from .base import Screen, blank


class Connecting(Screen):
    def render(self, ctx):
        img = blank()
        font.centered(ImageDraw.Draw(img), 29, "CONNECTING", (70, 110, 140))
        return img


class Off(Screen):
    def render(self, ctx):
        return blank()
