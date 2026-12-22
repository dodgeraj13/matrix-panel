"""Which panels exist and what their keys are.

Panels named in PANEL_KEYS are fixed (change them there). Ones added from the
admin page are saved in the store, keys included, so they can be shown again.
"""

import hmac
import re
import secrets
import time

from .panel import Panel

NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,19}$")
RESERVED = {"public", "server"}          # used for shared data in the store
MIN_KEY_LENGTH = 16


class Registry:
    def __init__(self, config, store):
        self.store = store
        self.panels = {}                 # name -> Panel; the hub shares this dict
        self.keys = {}                   # name -> key
        self.created = {}                # name -> when, for panels added by the admin
        for key, name in config.keys.items():
            self._open(name, key)
        for name, info in store.load("server:panels").get("panels", {}).items():
            if name not in self.panels:
                self._open(name, info["key"])
                self.created[name] = info.get("created", 0)

    def _open(self, name, key):
        self.panels[name] = Panel(name, self.store)
        self.keys[name] = key

    def _save(self):
        self.store.save("server:panels", {"panels": {
            name: {"key": self.keys[name], "created": when} for name, when in self.created.items()}})

    def fixed(self, name):
        return name not in self.created

    def find(self, offered):
        offered = offered.encode()
        for name, key in self.keys.items():
            if hmac.compare_digest(offered, key.encode()):
                return self.panels[name]
        return None

    def add(self, name, key=None):
        """A new panel. Raises ValueError with a sentence for the admin."""
        if not NAME.match(name) or name in RESERVED:
            raise ValueError("Use up to 20 lowercase letters, numbers or dashes")
        if name in self.panels:
            raise ValueError("There's already a panel with that name")
        key = key or secrets.token_urlsafe(24)
        if len(key) < MIN_KEY_LENGTH or not key.isascii() or " " in key:
            raise ValueError("A key is at least %d characters with no spaces" % MIN_KEY_LENGTH)
        if self.find(key):
            raise ValueError("Another panel already uses that key")
        self._open(name, key)
        self.created[name] = int(time.time())
        self._save()
        return key

    def remove(self, name):
        """Revoke the key and hand back the Panel so its data can be cleared."""
        panel = self.panels.pop(name)
        del self.keys[name]
        del self.created[name]
        self._save()
        panel.removed = True
        return panel
