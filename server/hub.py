"""Ties panels, providers and features together, and builds what each Pi sees."""

import asyncio
import hashlib
import json
import time

from . import when


def _stable(value):
    """Drop `now_...` fields: they change constantly and the Pi works them out."""
    if isinstance(value, dict):
        return {k: _stable(v) for k, v in value.items() if not k.startswith("now_")}
    if isinstance(value, list):
        return [_stable(v) for v in value]
    return value


class Hub:
    def __init__(self, config, store, panels, providers):
        self.config, self.store, self.panels = config, store, panels
        self.providers = providers       # name -> provider object
        self.features = {}               # name -> Feature
        self.screens = {}                # screen name on the panel -> Feature
        self.takeovers = []              # features that can grab the panel, highest first

    def add(self, feature):
        self.features[feature.name] = feature
        if feature.screen:
            self.screens[feature.screen] = feature

    # ── the panel's own clock ──
    def now(self):
        return time.time()

    def utc_offset(self, panel):
        """Minutes from UTC where the panel is, as reported by the Pi."""
        offset = panel.settings.get("utc_offset")
        return time.localtime().tm_gmtoff // 60 if offset is None else offset

    def week_minute(self, panel):
        return when.local_week_minute(self.now(), self.utc_offset(panel))

    # ── what is on screen ──
    def showing(self, panel):
        """What the panel should be displaying right now: anything urgent,
        else the schedule, else the chosen mode."""
        for feature in self.takeovers:
            screen = feature.takes_over(panel)
            if screen:
                return screen
        return self.features["schedule"].current(panel)

    def pick(self, panel, mode):
        """A person chose this mode. Every route that changes mode uses this."""
        panel.settings["mode"] = mode
        panel.save("panel")
        for feature in self.features.values():
            feature.mode_picked(panel)

    def idle_screen(self, panel):
        show = self.features["spotify"].state(panel)["idle_show"]
        return "spotify" if show == "art" else show

    async def refresh(self, panel):
        """Fetch whatever the panel is about to need, off the event loop."""
        for feature in self.takeovers:
            await asyncio.to_thread(feature.watch, panel)
        screen = self.showing(panel)
        wanted = [screen]
        if screen == "spotify" and self.idle_screen(panel) != "spotify":
            wanted.append(self.idle_screen(panel))
        for name in wanted:
            if name in self.screens:
                await asyncio.to_thread(self.screens[name].refresh, panel)

    def _data(self, screen, panel):
        feature = self.screens.get(screen)
        return feature.data(panel) if feature else {}

    def document(self, panel):
        """Everything the Pi needs. `tag` changes only when the Pi must react."""
        screen = self.showing(panel)
        dim = self.features["dim"]
        doc = {"screen": screen, "mode": panel.settings["mode"],
               "brightness": dim.limit(panel, panel.settings["brightness"]),
               "rotation": panel.settings["rotation"],
               "transition": panel.settings.get("transition", "fade"),
               "data": self._data(screen, panel), "idle": None, "notice": None}
        if screen == "spotify":
            settings = self.features["spotify"].state(panel)
            idle = self.idle_screen(panel)
            doc["idle"] = {"screen": idle, "brightness": dim.limit(panel, settings["idle_brightness"]),
                           "delay": settings["idle_delay"],
                           "data": doc["data"] if idle == "spotify" else self._data(idle, panel)}
        note = panel.notice
        asleep = self.features["sleep"].asleep(panel)
        if note and not asleep and time.time() - note["at"] < note["seconds"]:
            doc["notice"] = {k: note[k] for k in ("id", "title", "text", "seconds")}
        stable = json.dumps(_stable(doc), sort_keys=True)
        doc["tag"] = hashlib.sha1(stable.encode()).hexdigest()[:16]
        if doc["notice"]:
            doc["notice"]["now_age"] = round(time.time() - note["at"], 1)
        return doc
