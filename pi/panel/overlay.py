"""Pop-up notifications, drawn on top of whatever screen is showing."""

from PIL import ImageDraw

from . import SIZE, font

SLIDE_S = 0.35


class Notice:
    def __init__(self):
        self.seen = None
        self.banner = None
        self.start = 0.0
        self.length = 0.0

    def offer(self, note, now):
        """Show `note` once. Old ones (for example after a reboot) are skipped."""
        if not note or note.get("id") == self.seen:
            return
        self.seen = note.get("id")
        seconds = float(note.get("seconds") or 5)
        if float(note.get("age") or 0) >= seconds:
            return
        self.banner = _banner(note.get("title") or "", note.get("text") or "")
        self.start, self.length = now, seconds

    def rows(self, now):
        """How many rows of the banner are on screen right now."""
        if self.banner is None:
            return 0
        t = now - self.start
        if t >= self.length:
            self.banner = None
            return 0
        p = max(0.0, min(1.0, t / SLIDE_S, (self.length - t) / SLIDE_S))
        p = 1 - (1 - p) ** 2
        return int(round(self.banner.height * p))

    def animating(self, now):
        if self.banner is None:
            return False
        t = now - self.start
        return t < SLIDE_S or t > self.length - SLIDE_S

    def apply(self, frame, rows):
        if rows <= 0 or self.banner is None:
            return frame
        out = frame.copy()
        out.paste(self.banner.crop((0, 0, SIZE, rows)), (0, SIZE - rows))
        return out


def _banner(title, text):
    from PIL import Image

    lines = font.wrap(text, 15)[:3]
    head = 7 if title else 0
    img = Image.new("RGB", (SIZE, 4 + head + 6 * max(1, len(lines))), (8, 18, 34))
    d = ImageDraw.Draw(img)
    d.line((0, 0, SIZE - 1, 0), fill=(95, 212, 255))
    if title:
        font.draw(d, 2, 3, title[:15], (110, 190, 255))
    for i, line in enumerate(lines):
        font.draw(d, 2, 3 + head + 6 * i, line, (255, 255, 255))
    return img
