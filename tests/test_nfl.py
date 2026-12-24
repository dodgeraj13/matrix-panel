"""The NFL feature, with ESPN faked."""

import time
import unittest

from test_server import B, Base, Reply  # also puts the repo on the path

from server.providers.nfl import Nfl, parse_game


def game(state, start_offset, away=25, home=14, number=1, name="", **situation):
    """An event shaped like ESPN's scoreboard (25 is SF, 14 the Rams)."""
    start = time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(time.time() + start_offset))
    side = lambda where, team, score: {"homeAway": where, "id": str(team), "score": score,  # noqa: E731
                                       "records": [{"type": "total", "summary": "8-6"}]}
    competition = {"competitors": [side("home", home, "17"), side("away", away, "10")],
                   "status": {"period": 3, "displayClock": "12:45",
                              "type": {"state": state, "name": name}}}
    if situation:
        competition["situation"] = situation
    return {"id": str(number), "date": start, "competitions": [competition]}


class FakeEspn:
    def __init__(self):
        self.games, self.later, self.down = [], [], False

    def get(self, url, **kwargs):
        if self.down:
            raise IOError("offline")
        if url.endswith("/standings"):
            entry = lambda team, wins, losses: {"team": {"id": str(team)}, "stats": [  # noqa: E731
                {"name": "wins", "value": wins}, {"name": "losses", "value": losses},
                {"name": "gamesBehind", "displayValue": "-"}]}
            return Reply(body={"children": [{"abbreviation": "NFC", "children": [
                {"abbreviation": "WEST", "standings": {"entries": [entry(14, 8, 6), entry(25, 13, 1)]}}]}]})
        if url.endswith("/schedule"):
            return Reply(body={"events": self.later})
        return Reply(body={"events": self.games})


class NflTests(Base):
    def setUp(self):
        super().setUp()
        self.espn = FakeEspn()
        self.hub.providers["nfl"] = Nfl(self.espn)

    def settings(self, **values):
        self.hub.providers["nfl"].cache.clear()
        self.post("/api/nfl", values)

    def show(self):
        self.mode("nfl")
        return self.poll()["data"]

    def test_reads_a_live_play(self):
        parsed = parse_game(game("in", -3600, down=3, shortDownDistanceText="3rd & 7",
                                 possession="25", possessionText="LAR 18", isRedZone=True,
                                 awayTimeouts=2, homeTimeouts=3))
        self.assertEqual((parsed["view"], parsed["possession"], parsed["down"], parsed["spot"],
                          parsed["red_zone"], parsed["timeouts"], parsed["away"]["score"]),
                         ("live", "away", "3rd & 7", "LAR 18", True, [2, 3], 10))
        bare = parse_game(game("in", -3600))         # between plays ESPN leaves it out
        self.assertEqual((bare["down"], bare["spot"], bare["possession"], bare["timeouts"]),
                         ("", "", None, [None, None]))
        self.assertIsNone(parse_game(game("pre", 3600, name="STATUS_POSTPONED")))

    def test_live_game_takes_over_and_a_manual_pick_wins(self):
        self.mode("clock")
        self.settings(teams=[14], auto=True)
        self.assertEqual(self.poll()["screen"], "clock")
        self.espn.games = [game("in", -3600)]
        self.hub.providers["nfl"].cache.clear()
        self.assertEqual(self.poll()["screen"], "nfl")
        self.mode("clock")
        self.assertEqual(self.poll()["screen"], "clock")
        self.espn.games = [game("in", -600, number=2)]
        self.hub.providers["nfl"].cache.clear()
        self.assertEqual(self.poll()["screen"], "nfl")

    def test_someone_elses_game_never_takes_over(self):
        self.mode("clock")
        self.settings(teams=[14], auto=True)
        self.espn.games = [game("in", -3600, away=2, home=12)]
        self.hub.providers["nfl"].cache.clear()
        self.assertEqual(self.poll()["screen"], "clock")

    def test_other_games_when_mine_is_not_on(self):
        self.espn.games = [game("in", -600, away=2, home=12, number=5),
                           game("pre", 3600, number=6)]
        self.settings(teams=[14])
        self.assertEqual([g["id"] for g in self.show()["games"]], [5])
        self.settings(around=False)
        data = self.show()
        self.assertEqual([g["id"] for g in data["games"]], [6])
        self.assertEqual([r["abbr"] for r in data["table"]["rows"]], ["SF", "LAR"])

    def test_no_team_picked_shows_the_week(self):
        self.espn.games = [game("pre", 3 * 86400, number=5), game("pre", 4 * 86400, 2, 12, number=6)]
        self.assertEqual([g["id"] for g in self.show()["games"]], [5, 6])

    def test_next_game_after_this_week(self):
        self.espn.games = [game("post", -3 * 86400)]
        self.espn.later = [game("post", -3 * 86400), game("pre", 5 * 86400, number=9)]
        self.settings(teams=[14], standings=False)
        data = self.show()
        self.assertEqual([(g["view"], g["id"]) for g in data["games"]], [("next", 9)])
        self.assertIsNone(data["table"])

    def test_espn_being_down_does_not_break_the_panel(self):
        self.espn.down = True
        self.settings(teams=[14], auto=True)
        self.assertEqual(self.show()["games"], [])

    def test_settings_are_per_panel(self):
        self.settings(teams=[14])
        self.assertEqual(self.get("/api/nfl", B).json()["teams"], [])


if __name__ == "__main__":
    unittest.main()
