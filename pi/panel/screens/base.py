from PIL import Image, ImageDraw

from .. import FRAME_BYTES, SIZE, font


class Context:
    """What a screen is allowed to look at when drawing."""

    def __init__(self, data, images, now, received_at):
        self.data = data or {}
        self.images = images          # asset id -> bytes (one or more RGB frames)
        self.now = now                # monotonic seconds
        self.received_at = received_at

    @property
    def since(self):
        """Seconds since the server told us this."""
        return max(0.0, self.now - self.received_at)


class Screen:
    def view(self, ctx):
        """(scene, key): a new scene crossfades, a new key just redraws."""
        return type(self).__name__, None

    def fps(self, ctx):
        """How often to look again while something is moving; 0 if nothing is."""
        return 0

    def render(self, ctx):
        raise NotImplementedError


def blank():
    return Image.new("RGB", (SIZE, SIZE), (0, 0, 0))


def picture(ctx, asset, index=0):
    """A downloaded 64x64 image (or one frame of several), else black."""
    raw = ctx.images.get(asset)
    if raw is None or len(raw) < (index + 1) * FRAME_BYTES:
        return blank()
    return Image.frombytes("RGB", (SIZE, SIZE), raw[index * FRAME_BYTES:(index + 1) * FRAME_BYTES])


def nothing(what):
    """Say what's missing, so an empty screen doesn't look broken."""
    img = blank()
    d = ImageDraw.Draw(img)
    font.centered(d, 25, "NO " + what, (110, 130, 160))
    font.centered(d, 34, "YET", (110, 130, 160))
    return img


def clock_text(t):
    return "%d:%02d" % (t.tm_hour % 12 or 12, t.tm_min)
