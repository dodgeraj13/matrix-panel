"""Matrix rain, fire and plasma, crossfading between the ones you pick.

The Pi can't afford Python work for all 4096 pixels every frame, so plasma is
a palette shift over a precomputed field and fire is simulated at half size.
"""

import colorsys
import math
import random

from PIL import Image, ImageDraw

from .base import Screen, blank

FPS = 20


class Rain:
    def __init__(self):
        self.drops = [self.drop(random.randint(0, 80)) for _ in range(45)]

    def drop(self, y=None):
        return [random.randrange(64), float(random.randint(-20, 0) if y is None else y),
                random.uniform(0.5, 2.0), random.randint(4, 16), random.randint(140, 255)]

    def frame(self):
        img = blank()
        d = ImageDraw.Draw(img)
        for i, drop in enumerate(self.drops):
            x, y, speed, length, bright = drop
            drop[1] = y = y + speed
            if y - length > 64:
                self.drops[i] = self.drop()
                continue
            head = int(y)
            for j in range(1, length):
                d.point((x, head - j), fill=(0, int(bright * (1 - j / length) ** 2), 0))
            d.point((x, head), fill=(180, 255, 180))
        return img


def _fire_palette():
    out = []
    for h in range(256):
        if h < 30:
            out.append((0, 0, 0))
        elif h < 90:
            out.append(((h - 30) * 200 // 60, 0, 0))
        elif h < 160:
            out.append((200 + (h - 90) * 55 // 70, (h - 90) * 90 // 70, 0))
        elif h < 220:
            out.append((255, 90 + (h - 160) * 140 // 60, 0))
        else:
            out.append((255, 230 + (h - 220) * 25 // 35, (h - 220) * 120 // 35))
    return bytes(v for color in out for v in color)


class Fire:
    W, H = 32, 32

    def __init__(self):
        self.heat = bytearray(self.W * self.H)
        self.palette = _fire_palette()

    def frame(self):
        w, h, heat = self.W, self.H, self.heat
        last = (h - 1) * w
        for x in range(w):
            heat[last + x] = random.randint(170, 255)
        rand = random.random
        for y in range(h - 1):
            row, below = y * w, (y + 1) * w
            for x in range(w):
                value = (heat[below + (x - 1) % w] + heat[below + x] + heat[below + (x + 1) % w]) // 3
                value -= 6 + int(rand() * 10)
                heat[row + x] = value if value > 0 else 0
        img = Image.frombytes("P", (w, h), bytes(heat))
        img.putpalette(self.palette)
        return img.convert("RGB").resize((64, 64), Image.BILINEAR)


class Plasma:
    def __init__(self):
        field = bytearray()
        for y in range(64):
            for x in range(64):
                v = (math.sin(x / 5.0) + math.sin(y / 4.0) + math.sin((x + y) / 7.0)
                     + math.sin(math.hypot(x - 32, y - 32) / 6.0))
                field.append(int((v + 4) * 40) % 256)
        self.field = bytes(field)
        self.palette = bytes(int(c * 217) for i in range(256)
                             for c in colorsys.hsv_to_rgb(i / 256.0, 1, 1))
        self.step = 0

    def frame(self):
        self.step = (self.step + 3) % 256
        shift = bytes((i + self.step) % 256 for i in range(256))
        img = Image.frombytes("P", (64, 64), self.field.translate(shift))
        img.putpalette(self.palette)
        return img.convert("RGB")


ANIMATIONS = {"rain": Rain, "fire": Fire, "plasma": Plasma}


class Screensaver(Screen):
    def __init__(self):
        self.running = {}

    def view(self, ctx):
        return "screensaver", int(ctx.now * FPS)

    def fps(self, ctx):
        return FPS

    def _frame(self, name):
        if name not in self.running:
            self.running[name] = ANIMATIONS[name]()
        return self.running[name].frame()

    def render(self, ctx):
        names = [n for n in ctx.data.get("animations") or [] if n in ANIMATIONS] or ["rain"]
        cycle = max(5, ctx.data.get("cycle") or 25)
        fade = min(ctx.data.get("fade") or 0, cycle * 0.4)
        slot, into = divmod(ctx.now, cycle)
        current = names[int(slot) % len(names)]
        frame = self._frame(current)
        if len(names) > 1 and fade and into > cycle - fade:
            after = names[(int(slot) + 1) % len(names)]
            frame = Image.blend(frame, self._frame(after), (into - (cycle - fade)) / fade)
        return frame
