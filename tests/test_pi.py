"""Panel logic, without hardware.   python -m unittest discover -s tests -v"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pi"))

from panel import font  # noqa: E402
from panel.engine import FADE_S, Engine  # noqa: E402

RED = bytes((255, 0, 0)) * 4096
GREEN = bytes((0, 255, 0)) * 4096
IMAGES = {"r": RED, "g": GREEN}


def state(**changes):
    base = {"mode": "draw", "brightness": 60, "rotation": 0, "drawing": "r",
            "idle_brightness": 15, "idle_delay": 30, "idle_show": "weather"}
    base.update(changes)
    return base


def music(**changes):
    base = {"linked": True, "playing": True, "art": "g", "progress_ms": 0, "duration_ms": 64000}
    base.update(changes)
    return base


class EngineTests(unittest.TestCase):
    def step(self, engine, doc, now):
        return engine.step(doc, IMAGES, now, 0.0)

    def test_draws_once_then_stays_idle(self):
        engine = Engine()
        frame, brightness, _ = self.step(engine, state(), 0)
        self.assertEqual((frame.getpixel((5, 5)), brightness), ((255, 0, 0), 60))
        frame, _, delay = self.step(engine, state(), 1)
        self.assertIsNone(frame)
        self.assertGreaterEqual(delay, 0.5)

    def test_mode_change_crossfades_at_animation_speed(self):
        engine = Engine()
        self.step(engine, state(), 0)
        playing = state(mode="spotify", music=music())
        self.step(engine, playing, 10)
        frame, _, delay = self.step(engine, playing, 10 + FADE_S / 2)
        r, g, _ = frame.getpixel((5, 5))
        self.assertTrue(0 < r < 255 and 0 < g < 255)
        self.assertLess(delay, 0.1)
        frame, _, _ = self.step(engine, playing, 11)
        self.assertEqual(frame.getpixel((5, 5)), (0, 255, 0))

    def test_live_drawing_does_not_fade(self):
        engine = Engine()
        self.step(engine, state(), 0)
        frame, _, _ = self.step(engine, state(drawing="g"), 1)
        self.assertEqual(frame.getpixel((5, 5)), (0, 255, 0))

    def test_paused_music_waits_then_dims(self):
        engine = Engine()
        paused = state(mode="spotify", music=music(playing=False))
        self.assertEqual(engine.choose(paused, 0), ("spotify", 60))
        self.assertEqual(engine.choose(paused, 29), ("spotify", 60))
        self.assertEqual(engine.choose(paused, 31), ("weather", 15))
        self.assertEqual(engine.choose(dict(paused, idle_show="art"), 32), ("spotify", 15))
        self.assertEqual(engine.choose(state(mode="spotify", music=music()), 40), ("spotify", 60))
        self.assertEqual(engine.choose(paused, 41), ("spotify", 60))   # grace starts again

    def test_progress_bar_moves_between_server_updates(self):
        engine = Engine()
        doc = state(mode="spotify", music=music())
        frame, _, _ = self.step(engine, doc, 0)
        self.assertEqual(frame.getpixel((31, 63)), (40, 40, 40))
        frame, _, _ = self.step(engine, doc, 32)
        self.assertEqual(frame.getpixel((31, 63)), (255, 255, 255))

    def test_notification_slides_over_any_screen_and_leaves(self):
        engine = Engine()
        self.step(engine, state(), 0)
        note = {"id": 1, "title": "Kitchen", "text": "Dinner is ready", "seconds": 4, "age": 0}
        doc = state(notice=note)
        self.step(engine, doc, 10)
        frame, _, _ = self.step(engine, doc, 12)
        self.assertEqual(frame.getpixel((5, 5)), (255, 0, 0))          # screen still there
        self.assertNotEqual(frame.getpixel((0, 63)), (255, 0, 0))      # banner at bottom
        frame, _, _ = self.step(engine, doc, 15)
        self.assertEqual(frame.getpixel((0, 63)), (255, 0, 0))
        self.assertIsNone(self.step(engine, doc, 16)[0])               # not shown again

    def test_stale_notification_is_skipped(self):
        engine = Engine()
        note = {"id": 2, "text": "old", "seconds": 4, "age": 60}
        frame, _, _ = self.step(engine, state(notice=note), 0)
        self.assertEqual(frame.getpixel((0, 63)), (255, 0, 0))

    def test_rotation_is_clockwise(self):
        picture = bytearray(RED)
        picture[0:3] = bytes((0, 0, 255))                              # mark top left
        engine = Engine()
        frame, _, _ = engine.step(state(rotation=90), {"r": bytes(picture)}, 0, 0)
        self.assertEqual(frame.getpixel((63, 0)), (0, 0, 255))         # now top right
        self.assertEqual(engine.upright.getpixel((0, 0)), (0, 0, 255)) # preview stays upright

    def test_every_screen_renders(self):
        sunny = {"temp": 104, "high": 108, "low": 77, "code": 0, "is_day": True, "humidity": 9,
                 "sunrise": "5:48", "sunset": "8:31", "city": "Los Angeles", "updated": 1}
        for doc in (None, state(mode="off"), state(mode="weather", weather=sunny),
                    state(mode="weather", weather={"error": "NO SIGNAL"}),
                    state(mode="spotify", music=music(linked=False)),
                    state(drawing="missing")):
            frame, _, _ = Engine().step(doc, IMAGES, 0, 0)
            self.assertEqual(frame.size, (64, 64))

    def test_text_fits_the_panel(self):
        self.assertLessEqual(max(len(line) for line in font.wrap("supercalifragilistic " * 3, 15)), 15)
        self.assertEqual(font.clean("Beyoncé"), "BEYONCE")


if __name__ == "__main__":
    unittest.main()
