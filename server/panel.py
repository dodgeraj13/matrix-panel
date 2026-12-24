"""One physical display: its settings, each feature's saved state, and the small
amount of live information about it."""

import asyncio
import copy
import hashlib
import time

FRAME_BYTES = 64 * 64 * 3
ONLINE_S = 40
DEFAULT_SETTINGS = {"mode": "off", "brightness": 60, "rotation": 90, "transition": "fade",
                    "dnd": False}       # do not disturb: nothing from other people
KEEP_ASSETS = 16


def asset_id(raw):
    return hashlib.sha1(raw).hexdigest()[:16]


class Panel:
    def __init__(self, name, store):
        self.name, self.store = name, store
        self._states = {}
        self.settings = self.state("panel", DEFAULT_SETTINGS)
        self.assets = {}             # id -> bytes the Pi may ask for, newest last
        self.notice = None
        self.frame = None
        self.info = {}               # what the Pi says about itself
        self.removed = False
        self.last_seen = 0.0
        self.changed = asyncio.Event()

    def state(self, feature, defaults):
        """This feature's saved settings and content, loaded on first use.
        Features are stored separately, so a brush stroke doesn't rewrite a GIF."""
        if feature not in self._states:
            saved = self.store.load("%s:%s" % (self.name, feature))
            self._states[feature] = {**copy.deepcopy(defaults), **saved}
        return self._states[feature]

    def save(self, feature):
        if self.removed:
            return                   # a request still in flight mustn't bring it back
        self.store.save("%s:%s" % (self.name, feature), self._states[feature])

    def asset(self, raw):
        """Make bytes downloadable by the Pi and return their id."""
        number = asset_id(raw)
        self.assets.pop(number, None)
        self.assets[number] = raw
        while len(self.assets) > KEEP_ASSETS:
            del self.assets[next(iter(self.assets))]
        return number

    @property
    def online(self):
        return time.time() - self.last_seen < ONLINE_S

    def wake(self):
        """Release any long-poll waiting on this panel. Event loop only."""
        event, self.changed = self.changed, asyncio.Event()
        event.set()

    def notify(self, title, text, seconds):
        self.notice = {"id": int(time.time() * 1000), "title": title, "text": text,
                       "seconds": seconds, "at": time.time()}
