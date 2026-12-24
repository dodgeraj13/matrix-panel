"""Guest links: someone else draws or writes to your panel, and can do nothing else."""

import time
import unittest

from test_server import A, B, Base  # also puts the repo on the path

DRAWING = bytes((255, 0, 0)) * 4096
OTHER = bytes((0, 255, 0)) * 4096


class VisitTests(Base):
    def setUp(self):
        super().setUp()
        self.friend = self.link("draw")
        self.poll()                                      # the panel is online

    def link(self, kind):
        token = self.post("/api/visit/link", {"kind": kind})["links"][kind]
        return {"Authorization": "Bearer " + token}

    def write(self, text, headers, status=200):
        return self.post("/api/visit/guest/message", {"sender": "Sam", "text": text}, headers, status)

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
        self.post("/api/visit/link", {"kind": "both"}, self.friend, 401)
        self.draw(headers=A, status=401)                        # and a panel key isn't a link
        self.draw(b"short", status=400)
        self.draw(bytes(12288), status=400)

    def test_old_links_stop_working(self):
        self.draw()
        new = self.link("draw")
        self.draw(status=401)
        self.post("/api/visit/link/draw", method="delete")
        self.draw(headers=new, status=401)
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

    def test_each_link_does_only_what_it_says(self):
        writer, both = self.link("messages"), self.link("both")
        for headers, can in ((self.friend, ["draw"]), (writer, ["messages"]), (both, ["draw", "messages"])):
            self.assertEqual(self.get("/api/visit/guest", headers).json()["can"], can)
        self.write("hi", self.friend, status=403)
        self.draw(headers=writer, status=403)
        self.draw(headers=both)
        self.write("hi", both)
        self.post("/api/visit/link/messages", method="delete")
        self.write("hi", writer, status=401)
        self.draw()                                       # the other links still work

    def test_a_message_shows_until_cleared(self):
        writer = self.link("messages")
        self.mode("clock")
        number = self.write("dinner", writer)["id"]
        doc = self.poll()
        self.assertEqual((doc["screen"], doc["data"]["from"], doc["data"]["text"]), ("message", "Sam", "dinner"))
        path = "/api/visit/guest/message/" + number
        self.assertTrue(self.get(path, writer).json()["waiting"])
        self.post("/api/messages/inbox/%s/dismiss" % number)
        self.assertFalse(self.get(path, writer).json()["waiting"])
        self.assertEqual(self.poll()["screen"], "clock")

    def test_the_newest_thing_wins(self):
        writer, both = self.link("messages"), self.link("both")
        self.draw(headers=both)
        self.write("look", writer)
        self.assertEqual(self.poll()["screen"], "message")
        state = self.hub.features["messages"].state(self.hub.panels["one"])
        state["inbox"][0]["at"] -= 10
        self.assertEqual(self.poll()["screen"], "visit")

    def test_messages_are_limited_and_respect_do_not_disturb(self):
        writer = self.link("messages")
        self.write("   ", writer, status=400)
        for text in ("one", "two", "three"):
            self.write(text, writer)
        self.write("four", writer, status=429)
        self.post("/api/settings", {"dnd": True})
        self.write("five", writer, status=409)

    def test_the_first_drawing_links_still_work(self):
        panel = self.hub.panels["one"]
        visit = self.hub.features["visit"]
        visit.state(panel)["links"] = {}
        visit.state(panel)["token"] = "from-the-first-version"
        self.draw(headers={"Authorization": "Bearer from-the-first-version"})

    def save(self, to, headers=None, raw=DRAWING, status=200):
        reply = self.web.post("/api/visit/guest/save?to=" + to, headers=headers or self.friend,
                              content=raw)
        self.assertEqual(reply.status_code, status, reply.text[:200])

    def test_saving_to_either_gallery_without_showing_it(self):
        self.mode("clock")
        self.save("mine")
        self.save("public")
        self.assertEqual(self.poll()["screen"], "clock")
        for scope in ("mine", "public"):
            items = self.get("/api/gallery/" + scope).json()["items"]
            self.assertEqual([i["by"] for i in items], ["Guest"])
            kept = self.get("/api/gallery/%s/%s" % (scope, items[0]["id"])).content
            self.assertEqual(kept, DRAWING)
        self.assertEqual(self.get("/api/gallery/mine", B).json()["items"], [])

    def test_saving_has_limits(self):
        self.save("mine", self.link("messages"), status=403)
        self.save("mine", raw=bytes(12288), status=400)
        self.save("elsewhere", status=422)
        for number in range(20):
            self.save("mine", raw=bytes((number + 1,)) * 12288)
        self.save("mine", status=409)
        self.post("/api/settings", {"dnd": True})
        self.save("mine", status=409)
        self.save("public")                                   # not sent to them, so allowed
        self.save("public", status=429)

    def test_links_belong_to_one_panel(self):
        self.draw()
        self.assertNotEqual(self.poll(headers=B)["screen"], "visit")
        self.assertEqual(self.get("/api/visit", B).json()["links"], {})


if __name__ == "__main__":
    unittest.main()
