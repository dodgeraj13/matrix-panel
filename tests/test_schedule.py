"""Schedule, sleep and night dimming, with the clock under the test's control."""

import calendar
import unittest

from test_server import A, Base  # also puts the project on the path

from server import when
from server.main import create_app
from server.config import Config

MONDAY = calendar.timegm((2026, 12, 21, 0, 0, 0))


class Clocked(Base):
    def setUp(self):
        super().setUp()
        self.clock = MONDAY
        self.hub.now = lambda: self.clock
        self.offset = 0
        self.poll()                      # the Pi reports its time zone
        self.mode("draw")

    def at(self, day, hours, minutes=0):
        """Set the panel's local time; day 0 is Monday."""
        self.clock = MONDAY + (day * 24 + hours) * 3600 + minutes * 60 - self.offset * 60

    def poll(self, tag="", headers=A):
        return self.get("/api/device/poll?offset=%d&tag=%s" % (self.offset, tag), headers).json()

    def screen(self):
        return self.poll()["screen"]

    def status(self):
        return self.get("/api/status").json()

    def save(self, *slots, outside="off", status=200):
        body = {"outside": outside, "slots": [
            {"mode": mode, "days": days, "start": start, "end": end}
            for mode, days, start, end in slots]}
        return self.post("/api/schedule", body, method="put", status=status)

    def switch(self, on):
        self.post("/api/schedule/enabled", {"enabled": on})


class ScheduleTests(Clocked):
    def test_switch_off_leaves_everything_alone(self):
        self.save(("clock", [0], "09:00", "10:00"))
        self.at(0, 9, 30)
        self.assertEqual(self.screen(), "draw")

    def test_follows_the_clock_without_rewriting_settings(self):
        self.save(("clock", [0], "09:00", "10:00"), ("weather", [0], "10:00", "11:00"))
        self.switch(True)
        for hour, minute, expected in ((8, 59, "off"), (9, 0, "clock"), (9, 59, "clock"),
                                       (10, 0, "weather"), (11, 0, "off")):
            self.at(0, hour, minute)
            self.assertEqual(self.screen(), expected, "%d:%02d" % (hour, minute))
        self.assertEqual(self.status()["settings"]["mode"], "draw")
        self.switch(False)
        self.at(0, 9, 30)
        self.assertEqual(self.screen(), "draw")

    def test_on_with_no_times_does_nothing(self):
        self.switch(True)
        self.assertEqual(self.screen(), "draw")
        self.mode("weather")
        summary = self.status()["schedule"]
        self.assertEqual((summary["enabled"], summary["empty"], summary["held"]), (True, True, False))

    def test_keep_last_pick_between_times(self):
        self.save(("clock", [0], "09:00", "10:00"), outside="keep")
        self.switch(True)
        self.at(0, 12)
        self.assertEqual(self.screen(), "draw")

    def test_manual_pick_lasts_until_the_next_change(self):
        self.save(("clock", [0], "09:00", "10:00"), ("weather", [0], "11:00", "12:00"))
        self.switch(True)
        self.at(0, 9, 30)
        self.mode("stocks")
        summary = self.status()["schedule"]
        self.assertEqual((summary["held"], summary["until"], summary["next"]),
                         (True, MONDAY + 10 * 3600, "off"))
        # None of these may end the hold.
        self.post("/api/settings", {"brightness": 30})
        self.post("/api/settings", {"rotation": 180})
        self.assertEqual(self.screen(), "stocks")
        self.at(0, 9, 59)
        self.assertEqual(self.screen(), "stocks")
        self.at(0, 10)
        self.assertEqual(self.screen(), "off")
        self.at(0, 11)
        self.assertEqual(self.screen(), "weather")

    def test_picking_the_mode_already_chosen_still_holds(self):
        self.save(("clock", [0], "09:00", "10:00"))
        self.switch(True)
        self.at(0, 9, 30)
        self.mode("draw")
        self.assertEqual(self.screen(), "draw")

    def test_resume_and_the_switch_clear_a_hold(self):
        self.save(("clock", [0], "09:00", "10:00"))
        self.switch(True)
        self.at(0, 9, 30)
        self.mode("stocks")
        self.post("/api/schedule/resume")
        self.assertEqual(self.screen(), "clock")
        self.mode("stocks")
        self.switch(False)
        self.switch(True)
        self.assertEqual(self.screen(), "clock")

    def test_survives_a_server_restart(self):
        self.save(("clock", [0], "09:00", "10:00"))
        self.switch(True)
        self.at(0, 9, 30)
        self.mode("stocks")
        again = create_app(Config(self.env)).state.hub
        again.now = lambda: self.clock
        panel = again.panels["one"]
        self.assertEqual(again.showing(panel), "stocks")
        self.at(0, 10, 30)
        self.assertEqual(again.showing(panel), "off")
        again.store.close()

    def test_overnight_and_end_of_week(self):
        self.save(("clock", [6], "23:00", "01:00"))
        self.switch(True)
        for day, hour, expected in ((6, 22, "off"), (6, 23, "clock"), (0, 0, "clock"), (0, 1, "off")):
            self.at(day, hour)
            self.assertEqual(self.screen(), expected, (day, hour))
        self.at(6, 23, 30)
        self.assertEqual(self.status()["schedule"]["until"], MONDAY + 7 * 86400 + 3600)

    def test_all_week_holds_until_resumed(self):
        self.save(("clock", list(range(7)), "00:00", "24:00"))
        self.switch(True)
        self.mode("stocks")
        self.at(5, 12)
        self.assertEqual(self.screen(), "stocks")
        self.assertIsNone(self.status()["schedule"]["until"])

    def test_uses_the_panels_time_zone(self):
        self.offset = -480
        self.save(("clock", [0], "09:00", "10:00"))
        self.switch(True)
        self.at(0, 9, 30)                     # 17:30 UTC
        self.assertEqual(self.screen(), "clock")

    def test_overlaps_are_refused_and_nothing_changes(self):
        self.save(("clock", [0], "09:00", "10:00"))
        reply = self.save(("clock", [0, 1], "09:00", "10:00"), ("mlb", [1], "09:30", "11:00"), status=400)
        self.assertIn("overlaps Clock 09:00-10:00 on Tue", reply["detail"])
        self.save(("clock", [6], "23:00", "02:00"), ("mlb", [0], "01:00", "03:00"), status=400)
        self.save(("clock", [0], "09:00", "09:00"), status=400)
        self.assertEqual(len(self.get("/api/schedule").json()["slots"]), 1)
        self.save(("clock", [0], "09:00", "10:00"), ("mlb", [0], "10:00", "11:00"))   # touching is fine


class SleepTests(Clocked):
    def nightly(self, **changes):
        self.post("/api/sleep", {"enabled": True, "start": "23:00", "end": "07:00", **changes})

    def test_every_night_then_back_to_what_was_showing(self):
        self.nightly()
        for day, hour, expected in ((0, 22, "draw"), (0, 23, "off"), (1, 6, "off"), (1, 7, "draw")):
            self.at(day, hour)
            self.assertEqual(self.screen(), expected, (day, hour))

    def test_picking_something_wakes_it_for_that_night_only(self):
        self.nightly()
        self.at(0, 23, 30)
        self.mode("clock")
        self.assertEqual(self.screen(), "clock")
        self.at(1, 2)
        self.assertEqual(self.screen(), "clock")
        self.at(1, 23, 30)
        self.assertEqual(self.screen(), "off")

    def test_sleep_beats_the_schedule(self):
        self.save(("weather", list(range(7)), "00:00", "24:00"))
        self.switch(True)
        self.nightly()
        self.at(0, 23, 30)
        self.assertEqual(self.screen(), "off")
        self.post("/api/sleep/cancel")
        self.assertEqual(self.screen(), "weather")

    def test_countdown(self):
        self.at(0, 12)
        self.post("/api/sleep/in", {"minutes": 30})
        self.mode("clock")                         # browsing doesn't cancel it
        self.assertEqual(self.status()["sleep"]["at"], MONDAY + 12.5 * 3600)
        self.at(0, 12, 29)
        self.assertEqual(self.screen(), "clock")
        self.at(0, 12, 30)
        self.assertEqual(self.screen(), "off")
        self.post("/api/sleep/cancel")
        self.assertEqual(self.screen(), "clock")

    def test_no_pop_ups_while_asleep(self):
        self.nightly()
        self.at(0, 23, 30)
        self.post("/api/notify", {"text": "hello"})
        self.assertIsNone(self.poll()["notice"])

    def test_same_start_and_end_is_refused(self):
        self.post("/api/sleep", {"enabled": True, "start": "07:00", "end": "07:00"}, status=400)


class DimTests(Clocked):
    def setUp(self):
        super().setUp()
        self.post("/api/settings", {"brightness": 60})
        self.post("/api/dim", {"enabled": True, "start": "22:00", "end": "07:00", "brightness": 10})

    def brightness(self):
        return self.poll()["brightness"]

    def test_dims_at_night_without_touching_the_setting(self):
        self.at(0, 21)
        self.assertEqual(self.brightness(), 60)
        self.at(0, 22)
        self.assertEqual(self.brightness(), 10)
        self.assertEqual(self.status()["settings"]["brightness"], 60)
        self.at(1, 7)
        self.assertEqual(self.brightness(), 60)

    def test_the_slider_wins_until_morning(self):
        self.at(0, 23)
        self.post("/api/settings", {"brightness": 40})
        self.assertEqual(self.brightness(), 40)
        self.at(1, 23)
        self.assertEqual(self.brightness(), 10)

    def test_never_brightens(self):
        self.post("/api/settings", {"brightness": 5})
        self.at(0, 23)
        self.post("/api/dim", {"brightness": 10})
        self.assertEqual(self.brightness(), 5)


class TimeTests(unittest.TestCase):
    def test_week_minutes(self):
        self.assertEqual(when.local_week_minute(MONDAY, 0), 0)
        self.assertEqual(when.local_week_minute(MONDAY, -480), 6 * 1440 + 16 * 60)
        self.assertEqual(when.slot_intervals("23:00", "01:00", [6]), [(10020, 10080), (0, 60)])


if __name__ == "__main__":
    unittest.main()
