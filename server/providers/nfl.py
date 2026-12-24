"""Scores, schedules and standings from ESPN's public scoreboard feed.

It needs no key, but ESPN doesn't document it, so everything here treats fields
as optional.
"""

import threading
import time
from datetime import datetime

import requests

API = "https://site.api.espn.com/apis/site/v2/sports/football/nfl"
STANDINGS = "https://site.api.espn.com/apis/v2/sports/football/nfl/standings"
LIVE_TTL_S, IDLE_TTL_S, NEXT_TTL_S, STANDINGS_TTL_S = 15, 120, 6 * 3600, 3600
SOON_S = 12 * 3600           # show "kickoff at ..." this long before a game
RECENT_S = 18 * 3600         # keep a final score up this long after kickoff

# ESPN team id: (abbreviation, name, colour that reads well on the LEDs)
TEAMS = {
    1: ("ATL", "Falcons", (167, 25, 48)), 2: ("BUF", "Bills", (0, 51, 141)),
    3: ("CHI", "Bears", (20, 35, 80)), 4: ("CIN", "Bengals", (200, 70, 15)),
    5: ("CLE", "Browns", (120, 55, 10)), 6: ("DAL", "Cowboys", (0, 42, 110)),
    7: ("DEN", "Broncos", (220, 75, 5)), 8: ("DET", "Lions", (0, 105, 170)),
    9: ("GB", "Packers", (30, 75, 50)), 10: ("TEN", "Titans", (60, 130, 195)),
    11: ("IND", "Colts", (0, 55, 120)), 12: ("KC", "Chiefs", (200, 20, 45)),
    13: ("LV", "Raiders", (70, 75, 80)), 14: ("LAR", "Rams", (0, 53, 148)),
    15: ("MIA", "Dolphins", (0, 130, 140)), 16: ("MIN", "Vikings", (79, 38, 131)),
    17: ("NE", "Patriots", (0, 42, 92)), 18: ("NO", "Saints", (140, 115, 60)),
    19: ("NYG", "Giants", (0, 55, 130)), 20: ("NYJ", "Jets", (17, 87, 64)),
    21: ("PHI", "Eagles", (0, 76, 84)), 22: ("ARI", "Cardinals", (151, 35, 63)),
    23: ("PIT", "Steelers", (150, 110, 10)), 24: ("LAC", "Chargers", (0, 110, 185)),
    25: ("SF", "49ers", (170, 0, 0)), 26: ("SEA", "Seahawks", (20, 70, 60)),
    27: ("TB", "Buccaneers", (180, 30, 40)), 28: ("WSH", "Commanders", (90, 20, 20)),
    29: ("CAR", "Panthers", (0, 115, 180)), 30: ("JAX", "Jaguars", (0, 105, 120)),
    33: ("BAL", "Ravens", (60, 30, 140)), 34: ("HOU", "Texans", (10, 35, 75)),
}


def _number(value, default=0):
    """ESPN sends scores as "7" in one place and {"value": 7.0} in another."""
    if isinstance(value, dict):
        value = value.get("value")
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _start(event):
    return int(datetime.fromisoformat(event["date"].replace("Z", "+00:00")).timestamp())


def _side(competitor):
    team = competitor.get("team") or {}
    number = _number(competitor.get("id") or team.get("id"))
    abbr, _, color = TEAMS.get(number, ((team.get("abbreviation") or "?")[:3], "", (90, 90, 90)))
    record = next((r.get("summary", "") for r in competitor.get("records") or []
                   if r.get("type") == "total"), "")
    return {"id": number, "abbr": abbr, "color": list(color),
            "score": _number(competitor.get("score")), "record": record}


def parse_game(event):
    """One ESPN event as the panel wants it, or None if it isn't being played."""
    game = event["competitions"][0]
    status = game.get("status") or event.get("status") or {}
    kind = status.get("type") or {}
    if kind.get("name") in ("STATUS_POSTPONED", "STATUS_CANCELED"):
        return None
    sides = {c.get("homeAway"): c for c in game.get("competitors") or []}
    view = {"in": "live", "post": "final"}.get(kind.get("state"), "pre")
    out = {"view": view, "id": _number(event.get("id")), "start": _start(event),
           "away": _side(sides["away"]), "home": _side(sides["home"])}
    if view == "pre":
        out["tbd"] = event.get("timeValid", game.get("timeValid")) is False
        return out
    name = kind.get("name", "")
    out.update(period=_number(status.get("period")), clock=status.get("displayClock", ""),
               halftime=name == "STATUS_HALFTIME", period_over=name == "STATUS_END_PERIOD")
    if view == "live":
        now = game.get("situation") or {}
        holder = _number(now.get("possession"))
        out.update(
            possession=next((k for k in ("away", "home") if holder and out[k]["id"] == holder), None),
            down=(now.get("shortDownDistanceText") or "") if _number(now.get("down")) > 0 else "",
            spot=now.get("possessionText") or "",
            red_zone=bool(now.get("isRedZone")),
            timeouts=[_number(now.get("awayTimeouts"), None), _number(now.get("homeTimeouts"), None)])
    return out


def parse_games(events):
    games = []
    for event in events:
        try:
            game = parse_game(event)
        except (KeyError, IndexError, TypeError, ValueError) as error:
            print("[nfl] skipped a game: %r" % error, flush=True)
            continue
        if game:
            games.append(game)
    return sorted(games, key=lambda g: g["start"])


def current(games, now):
    """The games worth showing: live ones, else starting soon, else just finished."""
    for wanted in (lambda g: g["view"] == "live",
                   lambda g: g["view"] == "pre" and -3600 < g["start"] - now < SOON_S,
                   lambda g: g["view"] == "final" and now - g["start"] < RECENT_S):
        found = [g for g in games if wanted(g)]
        if found:
            return found
    return []


class Nfl:
    def __init__(self, session=None):
        self.session = session or requests.Session()
        self.cache = {}                  # key -> (value, due)
        self.lock = threading.Lock()

    def peek(self, key):
        """Whatever was last fetched, without going to the network."""
        return self.cache.get(key, (None, 0))[0]

    def _cached(self, key, fetch, ttl):
        with self.lock:
            value, due = self.cache.get(key, (None, 0))
            if time.monotonic() >= due:
                try:
                    value = fetch()
                    due = time.monotonic() + (ttl(value) if callable(ttl) else ttl)
                except Exception as error:
                    print("[nfl] %r" % error, flush=True)
                    due = time.monotonic() + 60
                self.cache[key] = (value, due)
        return value

    def _get(self, url, **params):
        r = self.session.get(url, timeout=8, params=params)
        r.raise_for_status()
        return r.json()

    def week(self):
        """Every game in the current NFL week."""
        return self._cached(
            "week", lambda: parse_games(self._get(API + "/scoreboard").get("events", [])),
            lambda games: LIVE_TTL_S if any(g["view"] == "live" for g in games) else IDLE_TTL_S) or []

    def next_game(self, team):
        """The team's next scheduled game, for after this week's or on a bye."""
        def fetch():
            events = self._get("%s/teams/%d/schedule" % (API, team)).get("events", [])
            later = [g for g in parse_games(events) if g["view"] == "pre" and g["start"] > time.time()]
            return dict(later[0], view="next") if later else None

        return self._cached(("next", team), fetch, NEXT_TTL_S)

    def standings(self, team):
        """The division containing `team`: {"title": "NFC WEST", "rows": [...]}."""
        def fetch():
            for conference in self._get(STANDINGS, level=3).get("children", []):
                for division in conference.get("children", []):
                    entries = (division.get("standings") or {}).get("entries", [])
                    if not any(_number(e["team"]["id"]) == team for e in entries):
                        continue
                    rows = []
                    for entry in entries:
                        stats = {s.get("name"): s for s in entry.get("stats", [])}
                        count = lambda name: _number(stats.get(name, {}).get("value"))  # noqa: E731
                        number = _number(entry["team"]["id"])
                        rows.append({"abbr": TEAMS.get(number, ("?",))[0], "favorite": number == team,
                                     "wins": count("wins"), "losses": count("losses"),
                                     "ties": count("ties"),
                                     "gb": stats.get("gamesBehind", {}).get("displayValue", "-")})
                    rows.sort(key=lambda r: -(r["wins"] + r["ties"] / 2) /
                              max(1, r["wins"] + r["losses"] + r["ties"]))
                    return {"title": "%s %s" % (conference.get("abbreviation", ""),
                                                division.get("abbreviation", "")), "rows": rows}
            return None

        return self._cached(("standings", team), fetch, STANDINGS_TTL_S)
