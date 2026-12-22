"""Temporary server on your home network, for trying a real Pi before deploying:

    python server/lan.py [--spotify-env path/to/.env]

--spotify-env copies only the SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET lines
from that file, for trying Spotify before deploying.

A random key is created on first run and kept in sim/lan-key.txt. Traffic is
plain HTTP, so only use this on a network you trust.
"""

import os
import secrets
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8766


def lan_key(folder):
    path = os.path.join(folder, "lan-key.txt")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_urlsafe(24))
    with open(path) as f:
        return f.read().strip()


def load_spotify_keys(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            name, _, value = line.strip().partition("=")
            if name in ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET"):
                os.environ.setdefault(name, value.strip().strip("\"'"))


if __name__ == "__main__":
    if "--spotify-env" in sys.argv:
        load_spotify_keys(sys.argv[sys.argv.index("--spotify-env") + 1])
    sys.path.insert(0, ROOT)
    folder = os.path.join(ROOT, "sim")
    os.makedirs(folder, exist_ok=True)
    os.environ.setdefault("PANEL_KEYS", "main:" + lan_key(folder))
    os.environ.setdefault("DATA_FILE", os.path.join(folder, "lan-data.json"))
    os.environ.setdefault("PUBLIC_URL", "http://127.0.0.1:%d" % PORT)

    import uvicorn

    uvicorn.run("server.main:create_app", factory=True, host="0.0.0.0", port=PORT)
