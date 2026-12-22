"""The Wi-Fi setup rules, with NetworkManager and the clock faked."""

import os
import sys
import tempfile
import time
import unittest
import urllib.request
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pi"))

from panel import wifi  # noqa: E402
from panel.__main__ import current_state  # noqa: E402


class Net:
    def __init__(self):
        self.up, self.profiles, self.client, self.hot = True, True, False, False
        self.router_back = False
        self.good_password = "right-password"
        self.log = []

    def connected(self):
        return self.up and not self.hot

    def saved(self):
        return self.profiles

    def nudge(self):
        self.log.append("nudge")
        if self.router_back and not self.hot:
            self.up = True

    def scan(self):
        return ["Home"]

    def start_hotspot(self, password):
        self.hot = True
        return True

    def stop_hotspot(self):
        self.hot = False

    def has_client(self):
        return self.client

    def join(self, ssid, password):
        self.log.append("join " + ssid)
        self.up = password == self.good_password
        return self.up


class Page:
    def __init__(self):
        self.pending, self.last_used, self.message, self.running = None, 0.0, "", False

    def start(self, networks, message=""):
        self.message, self.running = message, True
        return True

    def stop(self):
        self.running = False

    def take(self):
        pending, self.pending = self.pending, None
        return pending


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.now, self.net, self.page, self.shown = 1000.0, Net(), Page(), None
        self.setup = wifi.Setup(self.net, self.page, "12345678",
                                publish=lambda info: setattr(self, "shown", info),
                                clock=lambda: self.now, sleep=lambda s: None)

    def run_for(self, seconds, step=5):
        for _ in range(int(seconds // step)):
            self.now += step
            self.setup.tick()

    def test_online_never_opens_a_hotspot(self):
        self.run_for(3600)
        self.assertFalse(self.setup.hotspot)
        self.assertIsNone(self.shown)

    def test_short_outage_is_ridden_out(self):
        self.run_for(60)
        self.net.up = False
        self.run_for(wifi.LOST_GRACE - 20)
        self.assertFalse(self.setup.hotspot)
        self.assertIn("nudge", self.net.log)          # keeps asking to reconnect
        self.net.up = True
        self.run_for(10)
        self.net.up = False
        self.run_for(wifi.LOST_GRACE - 20)            # the wait starts afresh
        self.assertFalse(self.setup.hotspot)

    def test_outage_then_router_returns_without_help(self):
        self.run_for(60)
        self.net.up = False
        self.run_for(wifi.LOST_GRACE + 10)
        self.assertTrue(self.setup.hotspot)
        self.assertEqual(self.shown["password"], "12345678")
        self.net.router_back = True
        self.run_for(wifi.RETRY_EVERY + 10)
        self.assertFalse(self.setup.hotspot)
        self.assertTrue(self.net.connected())
        self.assertIsNone(self.shown)
        self.assertFalse(self.page.running)

    def test_hotspot_stays_while_router_is_still_down(self):
        self.net.up = False
        self.run_for(3 * wifi.RETRY_EVERY)
        self.assertTrue(self.setup.hotspot)
        self.assertTrue(self.page.running)

    def test_boot_with_nothing_saved_opens_quickly(self):
        self.net.up = self.net.profiles = False
        self.run_for(20)
        self.assertTrue(self.setup.hotspot)

    def test_boot_with_saved_network_waits_less_than_later_outages(self):
        self.net.up = False
        self.run_for(wifi.BOOT_GRACE + 10)
        self.assertTrue(self.setup.hotspot)

    def test_someone_on_the_setup_page_is_not_interrupted(self):
        self.net.up = False
        self.run_for(100)
        self.net.client = self.net.router_back = True
        self.page.last_used = self.now + wifi.RETRY_EVERY
        self.run_for(wifi.RETRY_EVERY + 30)
        self.assertTrue(self.setup.hotspot)

    def test_an_idle_phone_does_not_block_reconnecting(self):
        self.net.up = False
        self.run_for(100)
        self.net.client = self.net.router_back = True
        self.run_for(wifi.IDLE_CLIENT + 60)
        self.assertFalse(self.setup.hotspot)

    def test_wrong_then_right_password(self):
        self.net.up = self.net.profiles = False
        self.run_for(20)
        self.page.pending = ("Home", "wrong-password")
        self.run_for(5)
        self.assertTrue(self.setup.hotspot)
        self.assertIn("Couldn't join Home", self.page.message)
        self.assertEqual(self.shown["message"], "TRY AGAIN")
        self.page.pending = ("Home", "right-password")
        self.run_for(5)
        self.assertFalse(self.setup.hotspot)
        self.assertIsNone(self.shown)


class CommandTests(unittest.TestCase):
    def net(self, outputs=None, fail=()):
        calls = []

        def run(args, **kwargs):
            calls.append(args)
            text = " ".join(args)
            out = next((v for k, v in (outputs or {}).items() if k in text), "")
            return SimpleNamespace(returncode=int(any(f in text for f in fail)), stdout=out)
        return wifi.NetworkManager(run=run, sleep=lambda s: None), calls

    def test_terse_output_with_colons_in_names(self):
        self.assertEqual(wifi.split_terse(r"My\:Net:70:WPA2"), ["My:Net", "70", "WPA2"])

    def test_connected_states(self):
        for line, expected in (("wlan0:connected:preconfigured", True),
                               ("wlan0:connected (local only):preconfigured", True),
                               ("wlan0:connecting (getting IP configuration):preconfigured", False),
                               ("wlan0:disconnected:", False),
                               ("wlan0:connected:matrix-hotspot", False)):
            net, _ = self.net({"DEVICE,STATE": line + "\n"})
            self.assertEqual(net.connected(), expected, line)

    def test_unknown_state_does_not_open_a_hotspot(self):
        net, _ = self.net(fail=("DEVICE,STATE",))
        self.assertTrue(net.connected())

    def test_failed_join_only_removes_what_it_added(self):
        net, calls = self.net(fail=("connection up",))
        net.security = {"Home": "WPA2"}
        self.assertFalse(net.join("Home", "password1"))
        deleted = {c[-1] for c in calls if c[1:3] == ["connection", "delete"]}
        self.assertEqual(deleted, {wifi.NEW})

    def test_scan_orders_by_signal_and_hides_own_hotspot(self):
        net, _ = self.net({"wifi list": "Far:20:WPA2\nNear:90:WPA2\nMatrix-Setup:99:WPA2\n:50:\n"})
        self.assertEqual(net.scan(), ["Near", "Far"])


class PortalTests(unittest.TestCase):
    def test_page_escapes_names_and_takes_a_choice(self):
        portal = wifi.Portal(("127.0.0.1", 0))
        self.assertTrue(portal.start(["<script>x</script>"]))
        try:
            base = "http://127.0.0.1:%d" % portal.server.server_address[1]
            page = urllib.request.urlopen(base + "/generate_204", timeout=5).read().decode()
            self.assertNotIn("<script>x", page)
            self.assertIn("&lt;script&gt;", page)
            urllib.request.urlopen(base + "/connect", b"ssid=Home&password=short", timeout=5).read()
            self.assertIsNone(portal.take())
            urllib.request.urlopen(base + "/connect", b"ssid=&other=Attic&password=long-enough",
                                   timeout=5).read()
            time.sleep(0.2)
            self.assertEqual(portal.take(), ("Attic", "long-enough"))
        finally:
            portal.stop()


class PanelTests(unittest.TestCase):
    def test_setup_screen_wins_and_keeps_rotation(self):
        state = current_state({"screen": "clock", "rotation": 180}, {"ssid": "s"}, 90)
        self.assertEqual((state["screen"], state["rotation"]), ("setup", 180))
        self.assertEqual(current_state(None, None, 90)["rotation"], 90)

    def test_password_is_made_once(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "pw")
            first = wifi.load_password(path)
            self.assertRegex(first, r"^\d{8}$")
            self.assertEqual(wifi.load_password(path), first)


if __name__ == "__main__":
    unittest.main()
