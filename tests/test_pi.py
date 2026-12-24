"""Panel logic, without hardware.   python -m unittest discover -s tests -v"""

import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pi"))

from panel import font  # noqa: E402
from panel.engine import FADE_S, Engine  # noqa: E402
from panel.link import wanted_assets  # noqa: E402
from panel.screens import SCREENS  # noqa: E402

RED = bytes((255, 0, 0)) * 4096
GREEN = bytes((0, 255, 0)) * 4096
IMAGES = {"r": RED, "g": GREEN, "gif": RED + GREEN}

GAME = {"id": 1, "view": "live", "start": int(time.time()) + 3600, "inning": 7, "top": True,
        "outs": 2, "balls": 3, "strikes": 1, "state": "Top", "bases": [True, False, True],
        "away": {"abbr": "SF", "color": [200, 70, 20], "score": 3, "pitcher": "Webb"},
        "home": {"abbr": "LAD", "color": [0, 90, 156], "score": 12, "pitcher": "Yamamoto"}}
TABLE = [{"abbr": "LAD", "wins": 98, "losses": 64, "gb": "-", "favorite": True},
         {"abbr": "SD", "wins": 90, "losses": 72, "gb": "8.0", "favorite": False}]
WEATHER = {"temp": 104, "high": 108, "low": 77, "code": 0, "is_day": True, "humidity": 9,
           "sunrise": "5:48", "sunset": "8:31", "city": "Los Angeles", "updated": 1}

DOWN = dict(GAME, period=3, clock="12:45", possession="away", down="4th & Goal", spot="LAD 2",
            red_zone=True, timeouts=[0, 3])
DIVISION = {"title": "NFC WEST", "rows": [dict(TABLE[0], ties=1)] + [TABLE[1]]}

# One or more examples of the data the server sends for each screen.
SAMPLES = {
    "connecting": [{}], "off": [{}],
    "setup": [{"ssid": "Matrix-Setup", "password": "48213907", "address": "10.42.0.1", "message": ""},
              {"message": "CONNECTING"}],
    "spotify": [{"linked": False}, {"linked": True, "playing": True, "asset": "g",
                                    "now_progress_ms": 10, "duration_ms": 100}],
    "custom": [{"asset": "r"}, {"asset": None}],
    "draw": [{"asset": "r"}], "picture": [{"asset": "missing"}],
    "visit": [{"asset": "r"}, {"asset": None}, {"asset": "gif", "durations": [100, 100]}],
    "weather": [WEATHER, {"error": "NO SIGNAL"}],
    "clock": [{"face": "analog"}, {"face": "digital"}],
    "stocks": [{"quotes": []}, {"quotes": [{"symbol": "AAPL"}]},
               {"cycle": 5, "quotes": [{"symbol": "BTC-USD", "price": 104233.5, "pct": -1.25,
                                        "day": [1, 3, 2, 5], "week": [4, 2, 2, 2]}]}],
    "mlb": [GAME, dict(GAME, view="final", inning=11), dict(GAME, view="pre"),
            dict(GAME, view="next", table=TABLE), {"view": "none", "note": "NO GAMES", "table": TABLE},
            {"view": "none", "note": "PICK A TEAM"}],
    "nfl": [{"games": [DOWN]}, {"games": [dict(DOWN, halftime=True), dict(DOWN, period=5, spot="50")]},
            {"games": [dict(GAME, view="live", period_over=True, timeouts=[None, None])]},
            {"games": [dict(GAME, view="final", period=5)], "table": DIVISION},
            {"games": [dict(GAME, view="pre", tbd=True)]}, {"games": [dict(GAME, view="next")]},
            {"games": [], "table": DIVISION}, {"games": [], "note": "NO GAMES"}, {}],
    "map": [{"error": "SET ADDRESSES"}, {"label": "A very long destination name", "minutes": 75,
                                         "temp": 60, "high": 70, "low": 50, "asset": "g",
                                         "view": "alternate"}],
    "text": [{"text": "HI", "color": "#ff0000", "size": 3, "scroll": False},
             {"text": "word " * 60, "size": 2, "scroll": False},
             {"text": "scrolling along", "size": 2, "scroll": True, "speed": 5}],
    "gif": [{"asset": "gif", "durations": [100, 100]}, {"asset": None}],
    "timer": [{"end": 0}, {"end": 1, "duration": 3700, "now_remaining": 3661},
              {"end": 1, "duration": 60, "now_remaining": 8}, {"end": 1, "now_remaining": 0}],
    "stopwatch": [{"running": False, "now_elapsed": 0}, {"running": True, "now_elapsed": 7384}],
    "screensaver": [{"animations": [a], "cycle": 30, "fade": 0} for a in ("rain", "fire", "plasma")]
                   + [{"animations": ["rain", "plasma"], "cycle": 10, "fade": 4}],
    "message": [{"id": "1", "from": "Bedroom", "text": "Dinner!", "count": 3},
                {"id": "2", "from": "Bedroom", "text": "long message " * 14, "count": 1},
                {"id": "3", "from": "Bedroom", "text": "look", "asset": "r", "count": 1}],
}


def state(screen="draw", data=None, **changes):
    base = {"screen": screen, "brightness": 60, "rotation": 0,
            "data": {"asset": "r"} if data is None else data}
    base.update(changes)
    return base


def music(**changes):
    base = {"linked": True, "playing": True, "asset": "g", "now_progress_ms": 0, "duration_ms": 64000}
    base.update(changes)
    return base


class EngineTests(unittest.TestCase):
    def step(self, engine, doc, now):
        return engine.step(doc, IMAGES, now, 0.0)

    def test_every_screen_draws_every_sample(self):
        self.assertEqual(set(SAMPLES), set(SCREENS))
        for name, samples in SAMPLES.items():
            for data in samples:
                engine = Engine()
                for now in (0.0, 0.5, 9.0, 12.0, 37.0):
                    with self.subTest(screen=name, data=str(data)[:60], now=now):
                        frame, _, delay = engine.step(state(name, data), IMAGES, now, 0.0)
                        self.assertGreater(delay, 0)
                        if frame is not None:
                            self.assertEqual((frame.size, frame.mode), ((64, 64), "RGB"))

    def test_draws_once_then_stays_idle(self):
        engine = Engine()
        frame, brightness, _ = self.step(engine, state(), 0)
        self.assertEqual((frame.getpixel((5, 5)), brightness), ((255, 0, 0), 60))
        frame, _, delay = self.step(engine, state(), 1)
        self.assertIsNone(frame)
        self.assertGreaterEqual(delay, 0.5)

    def test_screen_change_crossfades(self):
        engine = Engine()
        self.step(engine, state(), 0)
        playing = state("spotify", music())
        self.step(engine, playing, 10)
        frame, _, delay = self.step(engine, playing, 10 + FADE_S / 2)
        r, g, _ = frame.getpixel((5, 5))
        self.assertTrue(0 < r < 255 and 0 < g < 255)
        self.assertLess(delay, 0.1)
        self.assertEqual(self.step(engine, playing, 11)[0].getpixel((5, 5)), (0, 255, 0))

    def test_live_drawing_does_not_fade(self):
        engine = Engine()
        self.step(engine, state(), 0)
        frame, _, _ = self.step(engine, state(data={"asset": "g"}), 1)
        self.assertEqual(frame.getpixel((5, 5)), (0, 255, 0))

    def test_paused_music_waits_then_shows_the_idle_screen(self):
        engine = Engine()
        idle = {"screen": "weather", "brightness": 15, "delay": 30, "data": WEATHER}
        paused = state("spotify", music(playing=False), idle=idle)
        self.assertEqual(engine.choose(paused, 0)[:2], ("spotify", 60))
        self.assertEqual(engine.choose(paused, 29)[:2], ("spotify", 60))
        self.assertEqual(engine.choose(paused, 31), ("weather", 15, WEATHER))
        self.assertEqual(engine.choose(state("spotify", music(), idle=idle), 40)[0], "spotify")
        self.assertEqual(engine.choose(paused, 41)[1], 60)              # grace starts again

    def test_progress_bar_moves_between_server_updates(self):
        engine = Engine()
        doc = state("spotify", music())
        self.assertEqual(self.step(engine, doc, 0)[0].getpixel((31, 63)), (40, 40, 40))
        self.assertEqual(self.step(engine, doc, 32)[0].getpixel((31, 63)), (255, 255, 255))

    def test_timer_counts_down_on_the_pi(self):
        engine = Engine()
        doc = state("timer", {"end": 1, "duration": 10, "now_remaining": 10})
        first = self.step(engine, doc, 0)[0]
        self.assertNotEqual(first.tobytes(), self.step(engine, doc, 3)[0].tobytes())
        self.assertEqual(SCREENS["timer"].view(Context(doc["data"], 11))[1][0], "done")

    def test_gif_plays_its_frames(self):
        engine = Engine()
        doc = state("gif", {"asset": "gif", "durations": [500, 500]})
        self.assertEqual(self.step(engine, doc, 0)[0].getpixel((5, 5)), (255, 0, 0))
        self.assertEqual(self.step(engine, doc, 0.6)[0].getpixel((5, 5)), (0, 255, 0))

    def test_notification_slides_over_any_screen_and_leaves(self):
        engine = Engine()
        self.step(engine, state(), 0)
        note = {"id": 1, "title": "Kitchen", "text": "Dinner is ready", "seconds": 4, "now_age": 0}
        doc = state(notice=note)
        self.step(engine, doc, 10)
        frame, _, _ = self.step(engine, doc, 12)
        self.assertEqual(frame.getpixel((5, 5)), (255, 0, 0))
        self.assertNotEqual(frame.getpixel((0, 63)), (255, 0, 0))
        self.assertEqual(self.step(engine, doc, 15)[0].getpixel((0, 63)), (255, 0, 0))
        self.assertIsNone(self.step(engine, doc, 16)[0])

    def test_stale_notification_is_skipped(self):
        note = {"id": 2, "text": "old", "seconds": 4, "now_age": 60}
        frame, _, _ = self.step(Engine(), state(notice=note), 0)
        self.assertEqual(frame.getpixel((0, 63)), (255, 0, 0))

    def test_rotation_is_clockwise_and_preview_stays_upright(self):
        picture = bytearray(RED)
        picture[0:3] = bytes((0, 0, 255))
        engine = Engine()
        frame, _, _ = engine.step(state(rotation=90), {"r": bytes(picture)}, 0, 0)
        self.assertEqual(frame.getpixel((63, 0)), (0, 0, 255))
        self.assertEqual(engine.upright.getpixel((0, 0)), (0, 0, 255))

    def test_link_finds_every_asset(self):
        doc = {"data": {"asset": "a"}, "idle": {"data": {"asset": "b"}}, "notice": None}
        self.assertEqual(wanted_assets(doc), ["a", "b"])

    def test_text_fits_the_panel(self):
        self.assertLessEqual(max(len(line) for line in font.wrap("supercalifragilistic " * 3, 15)), 15)
        self.assertEqual(font.clean("Beyoncé"), "BEYONCE")


def Context(data, now):
    from panel.screens.base import Context as Real
    return Real(data, IMAGES, now, 0.0)


if __name__ == "__main__":
    unittest.main()
