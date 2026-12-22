"""Run the server on this computer only:  python server/dev.py

Open http://127.0.0.1:8765 and sign in with the throwaway key below. It listens
on localhost, so the key protects nothing and must never be used on Render.
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEV_KEY = "local-dev-only-key-000"
DEV_ADMIN_KEY = "local-dev-only-admin-00"

if __name__ == "__main__":
    sys.path.insert(0, ROOT)
    os.makedirs(os.path.join(ROOT, "sim"), exist_ok=True)
    os.environ.setdefault("PANEL_KEYS", "dev:" + DEV_KEY)
    os.environ.setdefault("ADMIN_KEY", DEV_ADMIN_KEY)
    os.environ.setdefault("DATA_FILE", os.path.join(ROOT, "sim", "data.json"))
    os.environ.setdefault("PUBLIC_URL", "http://127.0.0.1:8765")

    import uvicorn

    uvicorn.run("server.main:create_app", factory=True, host="127.0.0.1", port=8765)
