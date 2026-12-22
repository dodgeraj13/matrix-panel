"""Decides what is on the panel and builds each frame.

No hardware or network in here, so it can be tested on any computer.
"""

from PIL import Image

from .overlay import Notice
from .screens import SCREENS
from .screens.base import Context, blank

FADE_S = 0.35
SLIDE_S = 0.45
ANIM_DELAY = 1 / 50     # during transitions and pop-ups
IDLE_DELAY = 0.5        # otherwise: wake twice a second (or on new state)

# Same direction as the old driver's "Rotate:N" option (clockwise).
ROTATIONS = {90: Image.ROTATE_270, 180: Image.ROTATE_180, 270: Image.ROTATE_90}


def transition(old, new, style, p):
    """The picture part way (0 to 1) from `old` to `new`."""
    if style not in ("slide", "up"):
        return Image.blend(old, new, p)
    step = int(round(64 * p * p * (3 - 2 * p)))          # ease in and out
    out = Image.new("RGB", old.size)
    dx, dy = (step, 0) if style == "slide" else (0, step)
    out.paste(old, (-dx, -dy))
    out.paste(new, (64 - dx, 0) if style == "slide" else (0, 64 - dy))
    return out


class Engine:
    def __init__(self):
        self.notice = Notice()
        self.paused_since = None
        self.scene = None
        self.key = None
        self.base = blank()
        self.fade_from = None
        self.fade_start = 0.0
        self.shown = None
        self.upright = self.base      # last frame before rotation, for the web preview

    def choose(self, state, now):
        """(screen name, brightness, that screen's data) for this moment.

        The server decides which screen is up. The one thing decided here is
        what to show once music has been paused for a while, so that it works
        on the Pi's own clock.
        """
        if state is None:
            return "connecting", 40, {}
        screen = state.get("screen", "off")
        bright = int(state.get("brightness", 60))
        data = state.get("data") or {}
        if screen != "spotify" or data.get("playing") or not data.get("linked"):
            self.paused_since = None
            return (screen if screen in SCREENS else "off"), bright, data

        # Paused: stay on the art at full brightness for a grace period, then
        # switch to the idle choice at idle brightness.
        idle = state.get("idle") or {}
        if self.paused_since is None:
            self.paused_since = now
        if now - self.paused_since < float(idle.get("delay", 30)):
            return "spotify", bright, data
        show = idle.get("screen", "off")
        return ((show if show in SCREENS else "off"), int(idle.get("brightness", 20)),
                idle.get("data") or {})

    def step(self, state, images, now, received_at):
        """Returns (frame or None if nothing changed, brightness, seconds to wait)."""
        name, brightness, data = self.choose(state, now)
        screen = SCREENS[name]
        ctx = Context(data, images, now, received_at)
        scene, key = screen.view(ctx)
        style = (state or {}).get("transition", "fade")

        if scene != self.scene:
            self.fade_from = self.base if self.scene is not None and style != "none" else None
            self.fade_start = now
        if (scene, key) != (self.scene, self.key):
            self.base = screen.render(ctx)
            self.scene, self.key = scene, key

        frame, fade = self.base, 1.0
        if self.fade_from is not None:
            fade = (now - self.fade_start) / (SLIDE_S if style in ("slide", "up") else FADE_S)
            if fade >= 1:
                self.fade_from, fade = None, 1.0
            else:
                frame = transition(self.fade_from, self.base, style, max(0.0, fade))

        self.notice.offer((state or {}).get("notice"), now)
        rows = self.notice.rows(now)
        if rows:
            frame = self.notice.apply(frame, rows)
            brightness = max(brightness, int((state or {}).get("brightness", 60)))

        rotation = int((state or {}).get("rotation", 0))
        signature = (scene, key, brightness, rotation, rows, self.notice.seen, round(fade, 2))
        animating = self.fade_from is not None or self.notice.animating(now)
        if animating:
            delay = ANIM_DELAY
        else:
            rate = screen.fps(ctx)          # moving screens ask for more
            delay = min(IDLE_DELAY, 1.0 / rate) if rate else IDLE_DELAY
        if signature == self.shown:
            return None, brightness, delay
        self.shown = signature
        self.upright = frame
        if rotation in ROTATIONS:
            frame = frame.transpose(ROTATIONS[rotation])
        return frame, brightness, delay
