"""Decides what is on the panel and builds each frame.

No hardware or network in here, so it can be tested on any computer.
"""

from PIL import Image

from .overlay import Notice
from .screens import SCREENS
from .screens.base import Context, blank

FADE_S = 0.35
ANIM_DELAY = 1 / 25     # only while something is moving
IDLE_DELAY = 0.5        # otherwise: wake twice a second (or on new state)

# Same direction as the old driver's "Rotate:N" option (clockwise).
ROTATIONS = {90: Image.ROTATE_270, 180: Image.ROTATE_180, 270: Image.ROTATE_90}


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
        """(screen name, brightness) for this moment."""
        if state is None:
            return "connecting", 40
        mode = state.get("mode", "off")
        bright = int(state.get("brightness", 60))
        if mode != "spotify":
            self.paused_since = None
            return (mode if mode in SCREENS else "off"), bright

        music = state.get("music") or {}
        if music.get("playing") or not music.get("linked"):
            self.paused_since = None
            return "spotify", bright

        # Paused: stay on the art at full brightness for a grace period, then
        # switch to the idle choice at idle brightness.
        if self.paused_since is None:
            self.paused_since = now
        if now - self.paused_since < float(state.get("idle_delay", 30)):
            return "spotify", bright
        idle = int(state.get("idle_brightness", 20))
        show = state.get("idle_show", "weather")
        return {"art": "spotify", "weather": "weather"}.get(show, "off"), idle

    def step(self, state, images, now, received_at):
        """Returns (frame or None if nothing changed, brightness, seconds to wait)."""
        name, brightness = self.choose(state, now)
        screen = SCREENS[name]
        ctx = Context(state, images, now, received_at)
        scene, key = screen.view(ctx)

        if scene != self.scene:
            self.fade_from = self.base if self.scene is not None else None
            self.fade_start = now
        if (scene, key) != (self.scene, self.key):
            self.base = screen.render(ctx)
            self.scene, self.key = scene, key

        frame, fade = self.base, 1.0
        if self.fade_from is not None:
            fade = (now - self.fade_start) / FADE_S
            if fade >= 1:
                self.fade_from, fade = None, 1.0
            else:
                frame = Image.blend(self.fade_from, self.base, max(0.0, fade))

        self.notice.offer((state or {}).get("notice"), now)
        rows = self.notice.rows(now)
        if rows:
            frame = self.notice.apply(frame, rows)
            brightness = max(brightness, int((state or {}).get("brightness", 60)))

        rotation = int((state or {}).get("rotation", 0))
        signature = (scene, key, brightness, rotation, rows, self.notice.seen, round(fade, 2))
        animating = self.fade_from is not None or self.notice.animating(now)
        delay = ANIM_DELAY if animating else IDLE_DELAY
        if signature == self.shown:
            return None, brightness, delay
        self.shown = signature
        self.upright = frame
        if rotation in ROTATIONS:
            frame = frame.transpose(ROTATIONS[rotation])
        return frame, brightness, delay
