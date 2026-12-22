"""Scores, schedules and standings from MLB's public StatsAPI."""

import threading
import time
from datetime import datetime, timedelta, timezone

import requests

API = "https://statsapi.mlb.com/api/v1"
LIVE_TTL_S, IDLE_TTL_S, NEXT_TTL_S, STANDINGS_TTL_S = 15, 120, 6 * 3600, 3600
RECENT_S = 12 * 3600

# id: (abbreviation, name, colour)
TEAMS = {
    108: ("LAA", "Angels", (186, 0, 33)), 109: ("AZ", "D-backs", (167, 25, 48)),
    110: ("BAL", "Orioles", (223, 70, 1)), 111: ("BOS", "Red Sox", (189, 48, 57)),
    112: ("CHC", "Cubs", (14, 51, 134)), 113: ("CIN", "Reds", (198, 1, 31)),
    114: ("CLE", "Guardians", (0, 56, 93)), 115: ("COL", "Rockies", (80, 30, 140)),
    116: ("DET", "Tigers", (12, 35, 90)), 117: ("HOU", "Astros", (200, 90, 20)),
    118: ("KC", "Royals", (0, 70, 135)), 119: ("LAD", "Dodgers", (0, 90, 156)),
    120: ("WSH", "Nationals", (171, 0, 3)), 121: ("NYM", "Mets", (0, 45, 114)),
    133: ("ATH", "Athletics", (0, 90, 60)), 134: ("PIT", "Pirates", (150, 110, 10)),
    135: ("SD", "Padres", (80, 60, 45)), 136: ("SEA", "Mariners", (0, 92, 92)),
    137: ("SF", "Giants", (200, 70, 20)), 138: ("STL", "Cardinals", (196, 30, 58)),
    139: ("TB", "Rays", (9, 60, 110)), 140: ("TEX", "Rangers", (0, 50, 120)),
    141: ("TOR", "Blue Jays", (19, 74, 142)), 142: ("MIN", "Twins", (0, 43, 92)),
    143: ("PHI", "Phillies", (200, 24, 40)), 144: ("ATL", "Braves", (170, 17, 65)),
    145: ("CWS", "White Sox", (70, 70, 70)), 146: ("MIA", "Marlins", (0, 130, 180)),
    147: ("NYY", "Yankees", (20, 45, 80)), 158: ("MIL", "Brewers", (20, 50, 95)),
}


def _side(game, which):
    side = game["teams"][which]
    team = TEAMS.get(side["team"]["id"], (side["team"].get("abbreviation", "?"), "", (90, 90, 90)))
    return {"abbr": team[0], "color": list(team[2]), "score": side.get("score", 0),
            "pitcher": ((side.get("probablePitcher") or {}).get("fullName") or "").split(" ")[-1]}


def _start(game):
    return int(datetime.strptime(game["gameDate"], "%Y-%m-%dT%H:%M:%SZ")
               .replace(tzinfo=timezone.utc).timestamp())


def parse_game(game):
    state = game.get("status", {}).get("abstractGameState")
    view = {"Live": "live", "Final": "final"}.get(state, "pre")
    line = game.get("linescore") or {}
    offense = line.get("offense") or {}
    out = {"view": view, "id": game.get("gamePk"), "start": _start(game),
           "away": _side(game, "away"), "home": _side(game, "home"),
           "status": game.get("status", {}).get("detailedState", "")}
    if view != "pre":
        out.update(inning=line.get("currentInning"), top=line.get("isTopInning", True),
                   outs=line.get("outs", 0), balls=line.get("balls", 0),
                   strikes=line.get("strikes", 0), state=line.get("inningState", ""),
                   bases=[base in offense for base in ("first", "second", "third")])
    return out


def choose(games, now):
    """The game worth showing: live, else starting soon, else just finished."""
    games = sorted((g for g in games if "Postponed" not in g.get("status", {}).get("detailedState", "")),
                   key=_start)
    parsed = [parse_game(g) for g in games]
    for wanted in (lambda g: g["view"] == "live",
                   lambda g: g["view"] == "pre" and -3600 < g["start"] - now < RECENT_S,
                   lambda g: g["view"] == "final" and now - g["start"] < RECENT_S):
        found = [g for g in parsed if wanted(g)]
        if found:
            return found[-1] if found[-1]["view"] == "final" else found[0]
    return None


class Mlb:
    def __init__(self, session=None):
        self.session = session or requests.Session()
        self.cache = {}                  # key -> (value, due)
        self.lock = threading.Lock()

    def _cached(self, key, fetch, ttl):
        with self.lock:
            value, due = self.cache.get(key, (None, 0))
            if time.monotonic() >= due:
                try:
                    value = fetch()
                    due = time.monotonic() + (ttl(value) if callable(ttl) else ttl)
                except Exception as error:
                    print("[mlb] %r" % error, flush=True)
                    due = time.monotonic() + 60
                self.cache[key] = (value, due)
        return value

    def _schedule(self, teams, start, end, hydrate):
        r = self.session.get(API + "/schedule", timeout=8, params={
            "sportId": 1, "teamId": ",".join(str(t) for t in teams), "hydrate": hydrate,
            "startDate": start.isoformat(), "endDate": end.isoformat()})
        r.raise_for_status()
        return [g for day in r.json().get("dates", []) for g in day.get("games", [])]

    def game(self, teams):
        """Today's game for any of `teams`, or the next one, or None."""
        teams = tuple(sorted(teams))
        today = (datetime.now(timezone.utc) - timedelta(hours=8)).date()   # US Pacific-ish

        def current():
            games = self._schedule(teams, today - timedelta(days=1), today + timedelta(days=1),
                                   "linescore,team,probablePitcher")
            return choose(games, time.time())

        found = self._cached(("now", teams), current,
                             lambda g: LIVE_TTL_S if g and g["view"] == "live" else IDLE_TTL_S)
        if found:
            return found

        def upcoming():
            games = self._schedule(teams, today, today + timedelta(days=200), "team,probablePitcher")
            later = sorted((g for g in games if _start(g) > time.time()), key=_start)
            return dict(parse_game(later[0]), view="next") if later else None

        return self._cached(("next", teams), upcoming, NEXT_TTL_S)

    def standings(self, team):
        """The division table containing `team`."""
        def fetch():
            r = self.session.get(API + "/standings", timeout=8, params={
                "leagueId": "103,104", "standingsTypes": "regularSeason"})
            r.raise_for_status()
            for record in r.json().get("records", []):
                rows = record.get("teamRecords", [])
                if any(row["team"]["id"] == team for row in rows):
                    return [{"abbr": TEAMS.get(row["team"]["id"], ("?",))[0], "wins": row["wins"],
                             "losses": row["losses"], "gb": row.get("gamesBack", "-"),
                             "favorite": row["team"]["id"] == team} for row in rows]
            return []

        return self._cached(("standings", team), fetch, STANDINGS_TTL_S) or []
