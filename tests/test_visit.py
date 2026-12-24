"""Drawing links: someone else draws on your panel, and can do nothing else."""

import time
import unittest

from test_server import A, B, Base  # also puts the repo on the path

DRAWING = bytes((255, 0, 0)) * 4096
OTHER = bytes((0, 255, 0)) * 4096


class VisitTests(Base):
    def setUp(self):
        super().setUp()
        self.token = self.post("/api/visit/link")["token"]
        self.friend = {"Authorization": "Bearer " + self.token}
        self.poll()                                      # the panel is online

    def draw(self, raw=DRAWING, live=False, headers=None, status=200):
        reply = self.web.put("/api/visit/guest/image?live=%s" % str(live).lower(),
                             headers=headers or self.friend, content=raw)
        self.assertEqual(reply.status_code, status, reply.text[:200])
        return reply.json()

    def test_drawing_pops_up_over_any_mode(self):
        for mode in ("clock", "off"):
            self.mode(mode)
            self.assertTrue(self.draw()["shown"])
            doc = self.poll()
            self.assertEqual(doc["screen"], "visit")
            self.assertEqual(self.asset(doc), DRAWING)

    def test_live_strokes_update_it(self):
        self.draw(live=True)
        self.draw(OTHER, live=True)
        self.assertEqual(self.asset(self.poll()), OTHER)

    def test_picking_something_takes_it_down_and_mutes_live_strokes(self):
        self.mode("clock")
        self.draw(live=True)
        self.mode("clock")
        self.assertEqual(self.poll()["screen"], "clock")
        self.assertFalse(self.draw(OTHER, live=True)["shown"])
        self.assertEqual(self.poll()["screen"], "clock")
        self.assertTrue(self.draw(OTHER)["shown"])              # a deliberate send still works
        self.post("/api/visit/dismiss")
        self.assertEqual(self.poll()["screen"], "clock")

    def test_it_goes_away_after_the_chosen_time(self):
        self.mode("clock")
        self.post("/api/visit", {"minutes": 1})
        self.draw()
        state = self.hub.features["visit"].state(self.hub.panels["one"])
        state["at"] = time.time() - 61
        self.assertEqual(self.poll()["screen"], "clock")
        self.post("/api/visit", {"minutes": 0})                 # "until I change it"
        self.assertEqual(self.poll()["screen"], "visit")

    def test_the_link_can_only_draw(self):
        for path in ("/api/status", "/api/visit", "/api/draw/image", "/api/messages"):
            self.get(path, self.friend, 401)
        self.post("/api/settings", {"mode": "clock"}, self.friend, 401)
        self.post("/api/visit/link", headers=self.friend, status=401)
        self.draw(headers=A, status=401)                        # and a panel key isn't a link
        self.draw(b"short", status=400)
        self.draw(bytes(12288), status=400)

    def test_old_links_stop_working(self):
        self.draw()
        self.post("/api/visit/link")
        self.draw(status=401)
        self.post("/api/visit/link", method="delete")
        self.draw(headers={"Authorization": "Bearer "}, status=401)
        self.assertNotEqual(self.poll()["screen"], "visit")

    def test_do_not_disturb_blocks_drawings(self):
        self.mode("clock")
        self.draw()
        self.post("/api/settings", {"dnd": True})
        self.assertEqual(self.poll()["screen"], "clock")          # the one showing comes down
        self.assertTrue(self.get("/api/visit/guest", self.friend).json()["dnd"])
        for live in (True, False):
            self.assertFalse(self.draw(OTHER, live=live)["shown"])
        self.post("/api/settings", {"dnd": False})
        self.assertEqual(self.poll()["screen"], "clock")          # nothing sneaks back
        self.assertTrue(self.draw()["shown"])

    def test_links_belong_to_one_panel(self):
        self.draw()
        self.assertNotEqual(self.poll(headers=B)["screen"], "visit")
        self.assertEqual(self.get("/api/visit", B).json()["token"], "")


if __name__ == "__main__":
    unittest.main()
