from PIL import Image

from .. import SIZE


class Context:
    """What a screen is allowed to look at when drawing."""

    def __init__(self, state, images, now, received_at):
        self.state = state or {}
        self.images = images          # image id -> 64x64 RGB bytes
        self.now = now                # monotonic seconds
        self.received_at = received_at


def blank():
    return Image.new("RGB", (SIZE, SIZE), (0, 0, 0))


def picture(ctx, image_id):
    """A downloaded 64x64 image, or black if we don't have it."""
    raw = ctx.images.get(image_id)
    if raw is None:
        return blank()
    return Image.frombytes("RGB", (SIZE, SIZE), raw)
