"""The guest link: someone else sends things to your panel, and can do nothing else."""

import io
import time
import unittest

from test_server import A, B, Base  # also puts the repo on the path
from PIL import Image

DRAWING = bytes((255, 0, 0)) * 4096
OTHER = bytes((0, 255, 0)) * 4096


def animation():
    frames = [Image.new("RGB", (64, 64), color) for color in ("red", "lime")]
    out = io.BytesIO()
    frames[0].save(out, "GIF", save_all=True, append_images=frames[1:], duration=120, loop=0)
    return out.getvalue()


class VisitTests(Base):
    def setUp(self):
        super().setUp()
        self.friend = self.link()
        self.poll()                                      # the panel is online

    def link(self):
        return {"Authorization": "Bearer " + self.post("/api/visit/link")["link"]}

    def write(self, text, headers=None, status=200):
        return self.post("/api/visit/guest/message", {"sender": "Sam", "text": text},
                         headers or self.friend, status)

    def send_gif(self, to="show", headers=None, body=None, status=200):
        reply = self.web.post("/api/visit/guest/gif?to=" + to, headers=headers or self.friend,
                              content=animation() if body is None else body)
        self.assertEqual(reply.status_code, status, reply.text[:200])
        return reply.json()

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
        new = self.link()
        self.draw(status=401)
        self.post("/api/visit/link", method="delete")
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

    def test_a_message_shows_until_cleared(self):
        writer = self.friend
        self.mode("clock")
        number = self.write("dinner")["id"]
        doc = self.poll()
        self.assertEqual((doc["screen"], doc["data"]["from"], doc["data"]["text"]), ("message", "Sam", "dinner"))
        path = "/api/visit/guest/message/" + number
        self.assertTrue(self.get(path, writer).json()["waiting"])
        self.post("/api/messages/inbox/%s/dismiss" % number)
        self.assertFalse(self.get(path, writer).json()["waiting"])
        self.assertEqual(self.poll()["screen"], "clock")

    def test_the_newest_thing_wins(self):
        self.draw()
        self.write("look")
        self.assertEqual(self.poll()["screen"], "message")
        state = self.hub.features["messages"].state(self.hub.panels["one"])
        state["inbox"][0]["at"] -= 10
        self.assertEqual(self.poll()["screen"], "visit")

    def test_messages_are_limited_and_respect_do_not_disturb(self):
        writer = self.friend
        self.write("   ", writer, status=400)
        for text in ("one", "two", "three"):
            self.write(text, writer)
        self.write("four", writer, status=429)
        self.post("/api/settings", {"dnd": True})
        self.write("five", writer, status=409)

    def test_earlier_links_still_work(self):
        visit, panel = self.hub.features["visit"], self.hub.panels["one"]
        for saved in ({"token": "first-version-link"},
                      {"links": {"draw": "draw-only-link-x", "both": "both-link-abcdef"}}):
            visit.state(panel).update(saved)
            expected = saved.get("token") or saved["links"]["both"]
            self.draw(headers={"Authorization": "Bearer " + expected})

    def test_a_gif_shows_and_animates(self):
        self.mode("clock")
        self.assertTrue(self.send_gif()["shown"])
        doc = self.poll()
        self.assertEqual((doc["screen"], doc["data"]["durations"]), ("visit", [120, 120]))
        self.assertEqual(len(self.asset(doc)), 2 * 12288)
        self.send_gif(body=b"not a gif", status=400)
        self.send_gif(body=bytes(6_000_001), status=413)
        self.send_gif(headers=A, status=401)

    def test_saved_gifs_can_be_shown_and_deleted(self):
        self.send_gif("mine")
        item = self.get("/api/gallery/mine").json()["items"][0]
        self.assertEqual((item["kind"], item["by"]), ("gif", "Guest"))
        self.assertEqual(len(self.get("/api/gallery/mine/" + item["id"]).content), 12288)   # a still
        self.post("/api/gallery/mine/%s/show" % item["id"])
        doc = self.poll()
        self.assertEqual((doc["screen"], len(self.asset(doc))), ("gif", 2 * 12288))
        self.post("/api/gallery", {"source": "gif", "scope": "public"})
        name = "one:gif-" + item["id"]
        self.assertTrue(self.hub.store.load(name))
        self.post("/api/gallery/mine/" + item["id"], method="delete")
        self.assertFalse(self.hub.store.load(name))
        shared = self.get("/api/gallery/public").json()["items"][0]["id"]
        self.post("/api/gallery/public/%s/show" % shared, headers=B)          # its own copy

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
        self.assertEqual(self.get("/api/visit", B).json()["link"], "")


if __name__ == "__main__":
    unittest.main()
