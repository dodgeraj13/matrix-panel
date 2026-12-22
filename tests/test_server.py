"""Server behaviour with Spotify and the weather service faked."""

import io
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from server.config import Config  # noqa: E402
from server.main import create_app  # noqa: E402
from server.spotify import SpotifyClient  # noqa: E402

KEY_A, KEY_B = "a" * 24, "b" * 24
A = {"Authorization": "Bearer " + KEY_A}
B = {"Authorization": "Bearer " + KEY_B}


class Reply:
    def __init__(self, status=200, body=None, content=b""):
        self.status_code, self.body, self.content, self.text = status, body, content, str(body)
        self.headers = {}

    def json(self):
        return self.body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise IOError(self.status_code)


class FakeSpotify:
    """Stands in for the `requests` session."""

    def __init__(self):
        picture = io.BytesIO()
        Image.new("RGB", (300, 300), (10, 200, 30)).save(picture, "PNG")
        self.art, self.playing, self.progress = picture.getvalue(), True, 1000

    def post(self, url, **kwargs):
        return Reply(body={"access_token": "t", "refresh_token": "r", "expires_in": 3600})

    def get(self, url, **kwargs):
        if "currently-playing" not in url:
            return Reply(content=self.art)
        return Reply(body={"is_playing": self.playing, "progress_ms": self.progress, "item": {
            "id": "song", "name": "Song", "duration_ms": 200000, "artists": [{"name": "Band"}],
            "album": {"images": [{"url": "http://art/300", "width": 300}]}}})


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.env = {"PANEL_KEYS": "one:%s,two:%s" % (KEY_A, KEY_B),
                    "DATA_FILE": os.path.join(self.folder.name, "data.json")}
        self.app = create_app(Config(self.env))
        self.app.state.hold_s = 0.2
        self.fake = FakeSpotify()
        self.app.state.spotify = SpotifyClient("id", "secret", "http://x/cb", self.fake)
        self.web = TestClient(self.app)

    def tearDown(self):
        self.folder.cleanup()

    def poll(self, tag="", headers=A):
        return self.web.get("/api/device/poll?tag=" + tag, headers=headers).json()

    def link_spotify(self):
        url = self.web.post("/api/spotify/login", headers=A).json()["url"]
        state = url.split("state=")[1]
        self.web.get("/api/spotify/callback?code=c&state=" + state, follow_redirects=False)
        return state

    def test_needs_a_real_key(self):
        for env in ({}, {"PANEL_KEYS": "main:short"}):
            with self.assertRaises(RuntimeError):
                Config(env)
        for headers in ({}, {"Authorization": "Bearer nope"}):
            self.assertEqual(self.web.get("/api/status", headers=headers).status_code, 401)

    def test_panels_are_separate(self):
        self.web.post("/api/settings", headers=A, json={"mode": "draw"})
        self.assertEqual(self.poll(headers=A)["mode"], "draw")
        self.assertEqual(self.poll(headers=B)["mode"], "off")

    def test_poll_waits_when_nothing_changed(self):
        first = self.poll()
        start = time.monotonic()
        self.assertEqual(self.poll(first["tag"])["tag"], first["tag"])
        self.assertGreaterEqual(time.monotonic() - start, 0.2)
        self.web.post("/api/settings", headers=A, json={"brightness": 33})
        self.assertNotEqual(self.poll(first["tag"])["tag"], first["tag"])

    def test_drawing_reaches_the_pi_and_survives_restart(self):
        pixels = bytes((1, 2, 3)) * 4096
        self.assertEqual(self.web.put("/api/drawing", headers=A, content=pixels).status_code, 200)
        doc = self.poll()
        image = self.web.get("/api/device/image/" + doc["drawing"], headers=A)
        self.assertEqual(image.content, pixels)
        self.assertEqual(self.web.get("/api/device/image/" + doc["drawing"], headers=B).status_code, 404)
        number = self.web.post("/api/drawings", headers=A).json()["id"]
        self.web.put("/api/drawing", headers=A, content=bytes(12288))   # drawn over already
        late = self.web.get("/api/device/image/" + doc["drawing"], headers=A)
        self.assertEqual(late.content, pixels)
        again = TestClient(create_app(Config(self.env)))
        self.assertEqual(again.get("/api/drawings/" + number, headers=A).content, pixels)
        self.assertEqual(self.web.put("/api/drawing", headers=A, content=b"x").status_code, 400)

    def test_spotify_art_arrives_already_resized(self):
        state = self.link_spotify()
        self.web.post("/api/settings", headers=A, json={"mode": "spotify"})
        doc = self.poll()
        self.assertEqual((doc["music"]["playing"], doc["music"]["title"]), (True, "Song"))
        raw = self.web.get("/api/device/image/" + doc["music"]["art"], headers=A).content
        self.assertEqual((len(raw), raw[:3]), (12288, bytes((10, 200, 30))))
        reused = self.web.get("/api/spotify/callback?code=c&state=" + state, follow_redirects=False)
        self.assertEqual(reused.status_code, 400)

    def test_progress_alone_does_not_wake_the_pi_but_pause_does(self):
        self.link_spotify()
        self.web.post("/api/settings", headers=A, json={"mode": "spotify"})
        tag = self.poll()["tag"]
        player = self.app.state.panels["one"].player
        self.fake.progress, player.next_sample = 1200, 0
        self.assertEqual(self.poll(tag)["tag"], tag)
        self.fake.playing, player.next_sample = False, 0
        self.assertNotEqual(self.poll(tag)["tag"], tag)

    def test_notification(self):
        tag = self.poll()["tag"]
        reply = self.web.post("/api/notify", headers=A, json={"text": "hi", "title": "Me"}).json()
        self.assertTrue(reply["ok"])
        doc = self.poll(tag)
        self.assertEqual((doc["notice"]["text"], doc["notice"]["seconds"]), ("hi", 6))
        self.assertEqual(self.web.post("/api/notify", headers=A, json={"text": ""}).status_code, 422)

    def test_frame_preview(self):
        self.assertEqual(self.web.get("/api/frame", headers=A).status_code, 204)
        self.poll()
        self.web.post("/api/device/frame", headers=A, content=bytes(12288))
        self.assertEqual(len(self.web.get("/api/frame", headers=A).content), 12288)

    def test_web_page_is_served(self):
        for path in ("/", "/style.css", "/js/main.js", "/js/draw.js"):
            self.assertEqual(self.web.get(path).status_code, 200, path)


if __name__ == "__main__":
    unittest.main()
