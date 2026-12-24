"""Server behaviour with Spotify, MLB, stocks, maps and weather faked."""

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
from server.providers.mlb import Mlb, choose  # noqa: E402
from server.providers.spotify import SpotifyClient, is_art_url  # noqa: E402

KEY_A, KEY_B = "a" * 24, "b" * 24
A = {"Authorization": "Bearer " + KEY_A}
B = {"Authorization": "Bearer " + KEY_B}
ART = "https://i.scdn.co/image/abc"


def png(color, size=(300, 300)):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "PNG")
    return out.getvalue()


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
    def __init__(self):
        self.playing, self.progress = True, 1000

    def post(self, url, **kwargs):
        return Reply(body={"access_token": "t", "refresh_token": "r", "expires_in": 3600})

    def get(self, url, **kwargs):
        images = [{"url": ART, "width": 300}]
        if url.endswith("/search"):
            return Reply(body={"albums": {"items": [{"id": "al", "name": "Album", "images": images,
                                                     "artists": [{"name": "Band"}]}]}})
        if "currently-playing" not in url:
            return Reply(content=png((10, 200, 30)))
        return Reply(body={"is_playing": self.playing, "progress_ms": self.progress, "item": {
            "id": "song", "name": "Song", "duration_ms": 200000, "artists": [{"name": "Band"}],
            "album": {"images": images}}})


def game(state, start_offset, detailed="", gamepk=7):
    start = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + start_offset))
    side = lambda tid, score: {"team": {"id": tid}, "score": score,  # noqa: E731
                               "probablePitcher": {"fullName": "A Pitcher"}}
    return {"gamePk": gamepk, "gameDate": start,
            "status": {"abstractGameState": state, "detailedState": detailed},
            "teams": {"away": side(137, 2), "home": side(119, 5)},
            "linescore": {"currentInning": 6, "isTopInning": False, "outs": 1, "balls": 2,
                          "strikes": 2, "inningState": "Bottom", "offense": {"second": {}}}}


class FakeMlbSession:
    def __init__(self):
        self.games = []

    def get(self, url, **kwargs):
        if url.endswith("/standings"):
            return Reply(body={"records": [{"teamRecords": [
                {"team": {"id": 119}, "wins": 9, "losses": 1, "gamesBack": "-"}]}]})
        return Reply(body={"dates": [{"games": self.games}]})


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.env = {"PANEL_KEYS": "one:%s,two:%s" % (KEY_A, KEY_B),
                    "DATA_FILE": os.path.join(self.folder.name, "data.json")}
        self.app = create_app(Config(self.env))
        self.app.state.hold_s = 0.2
        self.hub = self.app.state.hub
        self.spotify = FakeSpotify()
        self.hub.providers["spotify"] = SpotifyClient("id", "secret", "http://x/cb", self.spotify)
        self.mlb = FakeMlbSession()
        self.hub.providers["mlb"] = Mlb(self.mlb)
        self.web = TestClient(self.app)

    def tearDown(self):
        self.hub.store.close()               # Windows can't delete an open database
        self.folder.cleanup()

    def get(self, path, headers=A, status=200):
        reply = self.web.get(path, headers=headers)
        self.assertEqual(reply.status_code, status, reply.text[:200])
        return reply

    def post(self, path, json=None, headers=A, status=200, method="post"):
        reply = self.web.request(method, path, headers=headers, json=json)
        self.assertEqual(reply.status_code, status, reply.text[:200])
        return reply.json()

    def put(self, path, content, headers=A, status=200):
        reply = self.web.put(path, headers=headers, content=content)
        self.assertEqual(reply.status_code, status, reply.text[:200])
        return reply.json()

    def poll(self, tag="", headers=A):
        return self.get("/api/device/poll?tag=" + tag, headers).json()

    def mode(self, name, headers=A):
        self.post("/api/settings", {"mode": name}, headers)

    def asset(self, doc, headers=A):
        return self.get("/api/device/image/" + doc["data"]["asset"], headers).content

    def link_spotify(self):
        url = self.post("/api/spotify/login")["url"]
        state = url.split("state=")[1]
        self.web.get("/api/spotify/callback?code=c&state=" + state, follow_redirects=False)
        return state


class CoreTests(Base):
    def test_browsers_must_check_for_a_newer_page(self):
        for path in ("/", "/js/main.js"):
            first = self.web.get(path)
            self.assertEqual(first.headers["cache-control"], "no-cache")
            again = self.web.get(path, headers={"If-None-Match": first.headers["etag"]})
            self.assertEqual(again.status_code, 304)        # unchanged files aren't resent

    def test_needs_a_real_key(self):
        for env in ({}, {"PANEL_KEYS": "main:short"}, {"PANEL_KEYS": "public:" + KEY_A}):
            with self.assertRaises(RuntimeError):
                Config(env)
        self.get("/api/status", {}, 401)
        self.get("/api/status", {"Authorization": "Bearer nope"}, 401)

    def test_every_mode_produces_a_document(self):
        for name in self.hub.screens:
            if name in ("message", "visit"):    # these arrive; you don't pick them
                continue
            self.mode(name)
            self.assertEqual(self.poll()["screen"], name)
            self.assertEqual(self.get("/api/status").json()["showing"], name)
        for name in self.hub.features:
            if name not in ("gallery",):
                self.get("/api/" + name)

    def test_panels_are_separate(self):
        self.mode("draw")
        self.assertEqual(self.poll(headers=B)["screen"], "off")

    def test_poll_waits_when_nothing_changed(self):
        first = self.poll()
        start = time.monotonic()
        self.assertEqual(self.poll(first["tag"])["tag"], first["tag"])
        self.assertGreaterEqual(time.monotonic() - start, 0.2)
        self.post("/api/settings", {"brightness": 33})
        self.assertNotEqual(self.poll(first["tag"])["tag"], first["tag"])

    def test_drawing_picture_and_restart(self):
        pixels = bytes((1, 2, 3)) * 4096
        self.put("/api/draw/image", pixels)
        self.mode("draw")
        doc = self.poll()
        self.assertEqual(self.asset(doc), pixels)
        self.get("/api/device/image/" + doc["data"]["asset"], B, 404)
        self.put("/api/draw/image", bytes(12288))          # drawn over already
        self.assertEqual(self.asset(doc), pixels)          # the Pi can still fetch it
        self.put("/api/draw/image", b"x", status=400)
        again = TestClient(create_app(Config(self.env)))
        self.assertEqual(again.get("/api/draw/image", headers=A).content, bytes(12288))
        again.app.state.hub.store.close()

    def test_notification_and_frame_preview(self):
        tag = self.poll()["tag"]
        self.post("/api/notify", {"text": "hi", "title": "Me"})
        self.assertEqual(self.poll(tag)["notice"]["text"], "hi")
        self.post("/api/notify", {"text": ""}, status=422)
        self.web.post("/api/device/frame", headers=A, content=bytes(12288))
        self.assertEqual(len(self.get("/api/frame").content), 12288)

    def test_web_files_are_served(self):
        names = ["/", "/guest.html", "/style.css"]
        web = os.path.join(os.path.dirname(__file__), "..", "web", "js")
        for folder, _, files in os.walk(web):
            names += ["/js/" + os.path.relpath(os.path.join(folder, f), web).replace("\\", "/")
                      for f in files]
        for name in names:
            self.assertEqual(self.web.get(name).status_code, 200, name)


class MusicTests(Base):
    def test_art_arrives_resized_and_only_changes_wake_the_pi(self):
        state = self.link_spotify()
        self.mode("spotify")
        doc = self.poll()
        self.assertEqual((doc["data"]["playing"], doc["data"]["title"]), (True, "Song"))
        self.assertEqual(self.asset(doc)[:3], bytes((10, 200, 30)))
        self.assertEqual(doc["idle"]["screen"], "weather")
        player = self.hub.features["spotify"].player(self.app.state.panels["one"])
        self.spotify.progress, player.next_sample = 1200, 0
        self.assertEqual(self.poll(doc["tag"])["tag"], doc["tag"])
        self.spotify.playing, player.next_sample = False, 0
        self.assertNotEqual(self.poll(doc["tag"])["tag"], doc["tag"])
        self.get("/api/spotify/callback?code=c&state=" + state, status=400)

    def test_custom_music(self):
        self.assertEqual(self.get("/api/custom/search?q=x").json()["results"][0]["title"], "Album")
        self.post("/api/custom/add", {"image_url": ART, "title": "One"})
        self.post("/api/custom/add", {"image_url": "http://evil.example/x.png"}, status=400)
        self.post("/api/custom/add", {"image_url": "https://scdn.co.evil.example/x"}, status=400)
        self.mode("custom")
        self.assertEqual(self.asset(self.poll())[:3], bytes((10, 200, 30)))
        item = self.get("/api/custom").json()["items"][0]["id"]
        self.post("/api/custom/" + item, method="delete")
        self.assertIsNone(self.poll()["data"]["asset"])
        self.assertTrue(is_art_url(ART))


class ContentTests(Base):
    def test_gallery_private_public_and_guest(self):
        red = bytes((200, 0, 0)) * 4096
        self.put("/api/draw/image", bytes((0, 90, 0)) * 4096)
        mine = self.post("/api/gallery", {"source": "draw", "scope": "mine"})["id"]
        self.put("/api/draw/image", red)
        shared = self.post("/api/gallery", {"source": "draw", "scope": "public"})["id"]
        self.assertEqual(self.get("/api/gallery/mine", B).json()["items"], [])
        self.assertEqual(self.get("/api/gallery/public", B).json()["items"][0]["id"], shared)
        self.post("/api/gallery/public/%s/show" % shared, headers=B)
        self.assertEqual(self.asset(self.poll(headers=B), B), red)
        self.get("/api/gallery/mine/" + mine, B, 404)

        # guests can look and add, but never delete or see a private gallery
        self.assertEqual(self.web.get("/api/guest/gallery").status_code, 200)
        blue = bytes((0, 0, 200)) * 4096
        self.assertEqual(self.web.post("/api/guest/gallery", content=blue).status_code, 200)
        self.assertEqual(self.web.post("/api/guest/gallery", content=blue).status_code, 429)
        self.assertEqual(self.web.post("/api/guest/gallery", content=bytes(12288)).status_code, 400)
        self.assertEqual(self.web.delete("/api/gallery/public/" + shared).status_code, 401)
        self.assertEqual(self.web.get("/api/guest/gallery/" + mine).status_code, 404)
        self.post("/api/gallery/public/" + shared, method="delete")
        self.post("/api/gallery/mine/" + mine, method="delete")

    def test_gif(self):
        frames = [Image.new("RGB", (32, 16), c) for c in ((255, 0, 0), (0, 0, 255))]
        out = io.BytesIO()
        frames[0].save(out, "GIF", save_all=True, append_images=frames[1:], duration=120, loop=0)
        self.assertEqual(self.put("/api/gif", out.getvalue())["frames"], 2)
        self.mode("gif")
        doc = self.poll()
        self.assertEqual(doc["data"]["durations"], [120, 120])
        raw = self.asset(doc)
        self.assertEqual(len(raw), 24576)
        self.assertEqual(raw[:3], bytes((0, 0, 0)))                    # letterboxed
        self.put("/api/gif", b"not a gif", status=400)

    def test_settings_of_the_simple_features(self):
        self.post("/api/text", {"text": "YO", "color": "#00ff00", "scroll": True})
        self.post("/api/text", {"color": "red"}, status=422)
        self.post("/api/clock", {"face": "digital"})
        self.post("/api/screensaver", {"animations": ["fire"]})
        self.post("/api/screensaver", {"animations": []}, status=422)
        self.post("/api/stocks", {"symbols": ["aapl", " tsla "], "cycle": 8})
        self.assertEqual(self.get("/api/stocks").json()["symbols"], ["AAPL", "TSLA"])
        self.post("/api/stocks", {"symbols": ["../x"]}, status=422)

    def test_stopwatch(self):
        self.post("/api/stopwatch/start")
        self.assertEqual(self.poll()["screen"], "stopwatch")
        time.sleep(0.2)
        self.post("/api/stopwatch/pause")
        paused = self.get("/api/stopwatch").json()
        self.assertFalse(paused["running"])
        self.assertGreaterEqual(paused["now_elapsed"], 0.1)
        self.post("/api/stopwatch/reset")
        self.assertEqual(self.get("/api/stopwatch").json()["now_elapsed"], 0)


class TakeoverTests(Base):
    def test_finished_timer_takes_the_panel_until_dismissed(self):
        self.post("/api/timer/start", {"seconds": 1})
        self.mode("clock")
        self.assertEqual(self.poll()["screen"], "clock")
        time.sleep(1.1)
        self.assertEqual(self.poll()["screen"], "timer")
        self.mode("clock")
        self.assertEqual(self.poll()["screen"], "clock")

    def test_live_game_takes_over_and_a_manual_pick_wins(self):
        self.mode("clock")
        self.post("/api/mlb", {"teams": [119], "auto": True})
        self.assertEqual(self.poll()["screen"], "clock")
        self.mlb.games = [game("Live", -3600)]
        self.hub.providers["mlb"].cache.clear()
        doc = self.poll()
        self.assertEqual((doc["screen"], doc["data"]["home"]["score"], doc["data"]["bases"]),
                         ("mlb", 5, [False, True, False]))
        self.mode("clock")
        self.assertEqual(self.poll()["screen"], "clock")       # stays off for this game
        self.mlb.games = [game("Live", -600, gamepk=8)]
        self.hub.providers["mlb"].cache.clear()
        self.assertEqual(self.poll()["screen"], "mlb")         # the next one counts again

    def test_choosing_a_game(self):
        now = time.time()
        self.assertEqual(choose([game("Final", -7200), game("Live", -600)], now)["view"], "live")
        self.assertEqual(choose([game("Final", -7200), game("Preview", 3600)], now)["view"], "pre")
        self.assertEqual(choose([game("Final", -7200)], now)["view"], "final")
        self.assertIsNone(choose([game("Preview", 3 * 86400)], now))
        self.assertIsNone(choose([game("Final", -600, "Postponed")], now))

    def test_messages_between_panels(self):
        self.post("/api/messages/name", {"name": "Kitchen"})
        self.post("/api/messages/name", {"name": "Bedroom"}, B)
        code = self.post("/api/messages/code")["code"]
        self.post("/api/messages/pair", {"code": code}, status=400)       # own code
        self.assertEqual(self.post("/api/messages/pair", {"code": code.lower()}, B)["nickname"], "Kitchen")
        self.post("/api/messages/pair", {"code": code}, B, status=404)    # single use
        to = self.get("/api/messages").json()["contacts"][0]["id"]

        self.mode("clock", B)
        self.put("/api/draw/image", bytes((9, 9, 9)) * 4096)
        self.post("/api/messages/send", {"to": to, "text": "dinner", "picture": "draw"})
        self.post("/api/messages/send", {"to": to, "text": "now!"})
        doc = self.poll(headers=B)
        self.assertEqual((doc["screen"], doc["data"]["from"], doc["data"]["count"]), ("message", "Kitchen", 2))
        self.assertEqual(self.asset(doc, B)[:3], bytes((9, 9, 9)))
        self.mode("weather", B)                                # a message outranks a pick
        self.assertEqual(self.poll(headers=B)["screen"], "message")

        inbox = self.get("/api/messages", B).json()["inbox"]
        self.post("/api/messages/inbox/%s/dismiss" % inbox[0]["id"], headers=B)
        sent = {m["text"]: m for m in self.get("/api/messages").json()["sent"]}
        self.assertEqual((sent["dinner"]["status"], sent["now!"]["status"]), ("seen", "waiting"))
        self.post("/api/messages/sent/%s/unsend" % sent["dinner"]["id"], status=409)
        self.post("/api/messages/sent/%s/unsend" % sent["now!"]["id"], headers=B, status=404)
        self.post("/api/messages/sent/%s/unsend" % sent["now!"]["id"])
        self.assertEqual(self.poll(headers=B)["screen"], "weather")
        self.post("/api/messages/send", {"to": "nobody", "text": "x"}, status=404)

        self.post("/api/messages/send", {"to": to, "text": "waiting"})
        self.post("/api/settings", {"dnd": True}, B)
        self.assertEqual(self.poll(headers=B)["screen"], "weather")        # held back
        self.post("/api/messages/send", {"to": to, "text": "blocked"}, status=409)
        self.assertEqual([m["text"] for m in self.get("/api/messages", B).json()["inbox"]], ["waiting"])
        self.post("/api/settings", {"dnd": False}, B)
        self.assertEqual(self.poll(headers=B)["screen"], "message")

        self.post("/api/messages/contacts/" + to, method="delete")
        self.assertEqual(self.get("/api/messages", B).json()["contacts"], [])


if __name__ == "__main__":
    unittest.main()
