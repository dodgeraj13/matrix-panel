"""One physical display: what the user chose, and the document its Pi receives."""

import asyncio
import base64
import hashlib
import json
import time

from .spotify import Player

FRAME_BYTES = 64 * 64 * 3
ONLINE_S = 40
DEFAULT_SETTINGS = {
    "mode": "off", "brightness": 60, "rotation": 90,
    "idle_brightness": 20, "idle_delay": 30, "idle_show": "weather",
    "units": "imperial", "location": None,
}


def image_id(raw):
    return hashlib.sha1(raw).hexdigest()[:16]


class Panel:
    def __init__(self, name, store):
        self.name, self.store = name, store
        saved = store.load(name)
        self.data = {
            "settings": {**DEFAULT_SETTINGS, **saved.get("settings", {})},
            "drawing": saved.get("drawing"),          # base64 of 64x64 RGB
            "spotify": saved.get("spotify"),          # tokens
        }
        # Kept apart from `data`, which is rewritten on every brush stroke.
        self.gallery = store.load(name + ":gallery").get("items", [])   # {id, data}
        self.recent = {}               # last few drawings, so the Pi can still fetch one
        self.player = Player()
        self.notice = None
        self.frame = None
        self.last_seen = 0.0
        self.changed = asyncio.Event()

    @property
    def settings(self):
        return self.data["settings"]

    @property
    def online(self):
        return time.time() - self.last_seen < ONLINE_S

    def save(self):
        self.store.save(self.name, self.data)

    def save_gallery(self):
        self.store.save(self.name + ":gallery", {"items": self.gallery})

    def set_drawing(self, raw):
        self.data["drawing"] = base64.b64encode(raw).decode()
        self.recent[image_id(raw)] = raw
        while len(self.recent) > 6:
            del self.recent[next(iter(self.recent))]

    def wake(self):
        """Release any long-poll waiting on this panel."""
        event, self.changed = self.changed, asyncio.Event()
        event.set()

    def drawing(self):
        data = self.data["drawing"]
        return base64.b64decode(data) if data else None

    def image(self, wanted):
        raw = self.drawing()
        if raw and image_id(raw) == wanted:
            return raw
        return self.recent.get(wanted) or self.player.images.get(wanted)

    def notify(self, title, text, seconds):
        number = int(time.time() * 1000)
        self.notice = {"id": number, "title": title, "text": text,
                       "seconds": seconds, "at": time.time()}

    def needs_weather(self):
        s = self.settings
        return s["mode"] == "weather" or (s["mode"] == "spotify" and s["idle_show"] == "weather")

    def document(self, weather):
        """Everything the Pi needs. `tag` changes only when the Pi must react."""
        s = self.settings
        raw = self.drawing()
        doc = {key: s[key] for key in ("mode", "brightness", "rotation", "idle_brightness",
                                       "idle_delay", "idle_show")}
        doc["drawing"] = image_id(raw) if raw else None
        doc["music"] = self.player.view(bool(self.data["spotify"]))
        doc["weather"] = weather.cached(s["location"], s["units"]) if self.needs_weather() else None
        if doc["weather"] is None and self.needs_weather():
            doc["weather"] = {"error": "NO CITY SET" if not s["location"] else "NO SIGNAL"}
        doc["notice"] = None
        if self.notice and time.time() - self.notice["at"] < self.notice["seconds"]:
            doc["notice"] = {k: self.notice[k] for k in ("id", "title", "text", "seconds")}

        stable = dict(doc, music={k: v for k, v in doc["music"].items() if k != "progress_ms"})
        doc["tag"] = hashlib.sha1(json.dumps(stable, sort_keys=True).encode()).hexdigest()[:16]
        if doc["notice"]:
            doc["notice"]["age"] = round(time.time() - self.notice["at"], 1)
        return doc
