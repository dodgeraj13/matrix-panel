"""Ties panels, providers and features together, and builds what each Pi sees."""

import asyncio
import hashlib
import json
import time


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

    def showing(self, panel):
        """What the panel should be displaying right now."""
        for feature in self.takeovers:
            screen = feature.takes_over(panel)
            if screen:
                return screen
        return panel.settings["mode"]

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
        doc = {"screen": screen, "mode": panel.settings["mode"],
               "brightness": panel.settings["brightness"], "rotation": panel.settings["rotation"],
               "data": self._data(screen, panel), "idle": None, "notice": None}
        if screen == "spotify":
            settings = self.features["spotify"].state(panel)
            idle = self.idle_screen(panel)
            doc["idle"] = {"screen": idle, "brightness": settings["idle_brightness"],
                           "delay": settings["idle_delay"],
                           "data": doc["data"] if idle == "spotify" else self._data(idle, panel)}
        note = panel.notice
        if note and time.time() - note["at"] < note["seconds"]:
            doc["notice"] = {k: note[k] for k in ("id", "title", "text", "seconds")}
        stable = json.dumps(_stable(doc), sort_keys=True)
        doc["tag"] = hashlib.sha1(stable.encode()).hexdigest()[:16]
        if doc["notice"]:
            doc["notice"]["now_age"] = round(time.time() - note["at"], 1)
        return doc
