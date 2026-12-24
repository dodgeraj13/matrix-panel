"""The admin page's API, adding Pis, and what a new Pi downloads."""

import io
import json
import os
import sqlite3
import tarfile
import unittest

from test_server import A, Base  # also puts the project on the path
from fastapi.testclient import TestClient

from server.config import Config
from server.main import create_app
from server.store import SqliteStore
import test_pi  # noqa: F401
from panel.engine import Engine, transition  # noqa: E402  (path added by test_pi)
from PIL import Image

ADMIN_KEY = "z" * 24
ADMIN = {"Authorization": "Bearer " + ADMIN_KEY}


class AdminTests(Base):
    def setUp(self):
        super().setUp()
        self.hub.store.close()
        self.env["ADMIN_KEY"] = ADMIN_KEY
        self.start()

    def start(self):
        self.app = create_app(Config(self.env))
        self.app.state.hold_s = 0.2
        self.hub = self.app.state.hub
        self.web = TestClient(self.app)

    def overview(self):
        return self.get("/api/admin/overview", ADMIN).json()

    def add(self, name, status=200, **extra):
        return self.post("/api/admin/panels", {"name": name, **extra}, ADMIN, status=status)

    def test_only_the_admin_key_gets_in(self):
        self.get("/api/admin/overview", A, status=401)
        self.get("/api/admin/overview", {}, status=401)
        self.get("/api/status", ADMIN, status=401)          # admin key is not a panel key
        self.overview()

    def test_off_without_an_admin_key(self):
        self.hub.store.close()
        del self.env["ADMIN_KEY"]
        self.start()
        self.get("/api/admin/overview", ADMIN, status=403)

    def test_a_new_pi_gets_a_key_that_works_and_survives_restarts(self):
        key = self.add("kitchen")["key"]
        header = {"Authorization": "Bearer " + key}
        self.get("/api/status", header)
        self.hub.store.close()
        self.start()
        self.get("/api/status", header)
        self.assertEqual(self.get("/api/admin/panels/kitchen/key", ADMIN).json()["key"], key)

    def test_names_and_keys_are_checked(self):
        for bad in ("Bad Name", "public", "server", "", "a/b"):
            self.add(bad, status=400)
        self.add("one", status=400)                          # already there
        self.add("spare", status=400, key="short")
        self.add("spare", status=400, key="a" * 24)          # another panel's key
        self.assertEqual(self.add("spare", key="k" * 24)["key"], "k" * 24)

    def test_removing_revokes_the_key_and_unpairs(self):
        key = self.add("kitchen")["key"]
        kitchen = {"Authorization": "Bearer " + key}
        code = self.post("/api/messages/code", headers=kitchen)["code"]
        self.post("/api/messages/pair", {"code": code})
        self.assertEqual(len(self.get("/api/messages").json()["contacts"]), 1)
        self.post("/api/settings", {"mode": "clock"}, kitchen)
        self.post("/api/admin/panels/kitchen", headers=ADMIN, method="delete")
        self.get("/api/status", kitchen, status=401)
        self.assertEqual(self.get("/api/messages").json()["contacts"], [])
        fresh = {"Authorization": "Bearer " + self.add("kitchen")["key"]}
        self.assertEqual(self.get("/api/status", fresh).json()["settings"]["mode"], "off")
        self.post("/api/admin/panels/one", headers=ADMIN, method="delete", status=409)

    def test_status_reported_by_the_pi(self):
        info = {"version": "abc", "temp": 55, "signal": -44, "nonsense": "x", "uptime": "wrong"}
        self.web.get("/api/device/poll", headers={**A, "X-Panel-Info": json.dumps(info)})
        one = next(p for p in self.overview()["panels"] if p["name"] == "one")
        self.assertTrue(one["online"])
        self.assertEqual(one["info"], {"version": "abc", "temp": 55, "signal": -44})
        self.web.get("/api/device/poll", headers={**A, "X-Panel-Info": "not json"})

    def test_public_pictures_can_be_reviewed_and_deleted(self):
        self.web.post("/api/guest/gallery", content=bytes((5, 6, 7)) * 4096)
        items = self.get("/api/admin/gallery", ADMIN).json()["items"]
        self.assertEqual(items[0]["by"], "Guest")
        number = items[0]["id"]
        self.assertEqual(len(self.get("/api/admin/gallery/" + number, ADMIN).content), 12288)
        self.post("/api/admin/gallery/" + number, headers=ADMIN, method="delete")
        self.assertEqual(self.get("/api/guest/gallery", {}).json()["items"], [])

    def test_saved_service_keys_apply_at_once_and_are_never_shown(self):
        secret = "s3cret-value-1234567890"
        shown = self.post("/api/admin/keys", {"mapbox_token": secret, "public_url": "https://x.example"},
                          ADMIN, method="put")
        self.assertEqual(self.hub.providers["maps"].token, secret)
        self.assertEqual(shown["spotify_redirect"], "https://x.example/api/spotify/callback")
        self.assertEqual(shown["mapbox_token"], {"set": True, "from_admin": True, "ends": "7890"})
        self.assertNotIn(secret, json.dumps(self.overview()))
        self.post("/api/admin/keys", {"mapbox_token": ""}, ADMIN, method="put")
        self.assertEqual(self.hub.providers["maps"].token, "")
        self.post("/api/admin/keys", {"public_url": "ftp://no"}, ADMIN, method="put", status=422)

    def test_setup_download_has_the_code_and_no_secrets(self):
        script = self.web.get("/setup").text
        self.assertIn("SERVER=http://testserver", script)
        self.assertNotIn(ADMIN_KEY, script)
        with tarfile.open(fileobj=io.BytesIO(self.web.get("/setup/pi.tar.gz").content)) as tar:
            names = tar.getnames()
            self.assertIn("pi/install.sh", names)
            self.assertNotIn(b"\r\n", tar.extractfile("pi/install.sh").read())
        self.assertFalse([n for n in names if "config.json" in n or "password" in n or "pycache" in n])


class StoreTests(unittest.TestCase):
    def test_old_data_file_is_brought_over_once(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            old, new = os.path.join(folder, "data.json"), os.path.join(folder, "data.db")
            with open(old, "w") as f:
                json.dump({"one:panel": {"mode": "clock"}}, f)
            store = SqliteStore(new, old)
            self.assertEqual(store.load("one:panel"), {"mode": "clock"})
            store.save("one:panel", {"mode": "mlb"})
            store.close()
            store = SqliteStore(new, old)                    # the old file doesn't win again
            self.assertEqual(store.load("one:panel"), {"mode": "mlb"})
            store.delete("one:panel")
            self.assertEqual(store.load("one:panel"), {})
            store.close()


class TransitionTests(unittest.TestCase):
    RED, BLUE = Image.new("RGB", (64, 64), (255, 0, 0)), Image.new("RGB", (64, 64), (0, 0, 255))

    def test_slides_push_the_old_picture_out(self):
        half = transition(self.RED, self.BLUE, "slide", 0.5)
        self.assertEqual((half.getpixel((0, 30)), half.getpixel((63, 30))), ((255, 0, 0), (0, 0, 255)))
        half = transition(self.RED, self.BLUE, "up", 0.5)
        self.assertEqual((half.getpixel((30, 0)), half.getpixel((30, 63))), ((255, 0, 0), (0, 0, 255)))
        for style in ("slide", "up", "fade"):
            self.assertEqual(transition(self.RED, self.BLUE, style, 0).getpixel((5, 5)), (255, 0, 0))
            self.assertEqual(transition(self.RED, self.BLUE, style, 1).getpixel((5, 5)), (0, 0, 255))

    def test_none_changes_at_once(self):
        engine = Engine()
        state = {"screen": "draw", "data": {"asset": "r"}, "transition": "none"}
        images = {"r": bytes((255, 0, 0)) * 4096}
        engine.step(state, images, 0, 0)
        frame, _, delay = engine.step({"screen": "off", "transition": "none"}, images, 1, 0)
        self.assertEqual(frame.getpixel((5, 5)), (0, 0, 0))
        self.assertGreaterEqual(delay, 0.5)


if __name__ == "__main__":
    unittest.main()
