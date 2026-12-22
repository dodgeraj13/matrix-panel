"""Settings from environment variables. There are no default secrets: the server
refuses to start without a real key."""

import os

MIN_KEY_LENGTH = 16


class Config:
    def __init__(self, env=None):
        env = os.environ if env is None else env
        # PANEL_KEYS="main:<long secret>" or "kitchen:<secret>,bedroom:<secret>"
        self.keys = {}
        for entry in (env.get("PANEL_KEYS") or "").split(","):
            name, _, key = entry.strip().partition(":")
            if not name and not key:
                continue
            if not name or len(key) < MIN_KEY_LENGTH:
                raise RuntimeError("PANEL_KEYS entries look like name:key, key of %d+ characters"
                                   % MIN_KEY_LENGTH)
            if name in ("public", "server"):
                raise RuntimeError("A panel can't be called '%s'" % name)
            self.keys[key] = name
        # The admin page adds panels and shows their keys. Off without this.
        self.admin_key = env.get("ADMIN_KEY", "")
        if self.admin_key and len(self.admin_key) < MIN_KEY_LENGTH:
            raise RuntimeError("ADMIN_KEY needs %d+ characters" % MIN_KEY_LENGTH)
        if not self.keys and not self.admin_key:
            raise RuntimeError("Set ADMIN_KEY (then add panels on /admin.html) or PANEL_KEYS")
        self.public_url = (env.get("PUBLIC_URL") or env.get("RENDER_EXTERNAL_URL")
                           or "http://127.0.0.1:8000").rstrip("/")
        self.spotify_id = env.get("SPOTIFY_CLIENT_ID", "")
        self.spotify_secret = env.get("SPOTIFY_CLIENT_SECRET", "")
        self.mapbox_token = env.get("MAPBOX_TOKEN", "")
        self.mapbox_style = env.get("MAPBOX_STYLE", "dodgeraj/cmp4j7gvu000k01suhg6l5ylw")
        self.redis_url = env.get("REDIS_URL", "")
        self.data_file = env.get("DATA_FILE") or os.path.join(os.path.dirname(__file__), "data.json")
