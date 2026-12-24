"""Football: live games with down and field position, kickoffs, finals and the
division table. Several games take turns."""

import time

from PIL import ImageDraw

from .. import font
from .base import Screen, blank, clock_text

WHITE, DIM, GOLD, RED = (255, 255, 255), (130, 140, 160), (255, 210, 90), (240, 70, 60)
GRASS, BALL = (0, 75, 30), (170, 90, 40)
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
DAYS = "MON TUE WED THU FRI SAT SUN".split()
PAGE_S = 8
FIELD_LEFT, FIELD_WIDTH = 6, 52


def fitted(d, y, text, color):
    """Centred and large, or small if it wouldn't fit."""
    size = 2 if font.width(text, 2) <= 64 else 1
    font.centered(d, y + (0 if size == 2 else 2), text, color, size)


def team_row(d, y, team, right="", size=2):
    d.rectangle((0, y, 63, y + 12), fill=tuple(team["color"]))
    font.draw(d, 3, y + 2, team["abbr"], WHITE, 2)
    if right:
        font.draw(d, 61 - font.width(right, size), y + (2 if size == 2 else 4), right, WHITE, size)


def football(d, y):
    """Marks the row of the team with the ball."""
    d.ellipse((29, y + 2, 37, y + 8), fill=BALL, outline=WHITE)
    d.line((31, y + 5, 35, y + 5), fill=WHITE)


def timeouts(d, y, left):
    if left is None:
        return
    for i in range(min(3, left)):
        d.line((28 + i * 4, y + 11, 30 + i * 4, y + 11), fill=GOLD)


def clock_line(g):
    period = g.get("period") or 1
    if g.get("halftime"):
        return "HALFTIME"
    name = "Q%d" % period if period <= 4 else "OT" if period == 5 else "%dOT" % (period - 4)
    if g.get("period_over"):
        return "END " + name
    return "%s %s" % (name, g.get("clock", ""))


def field(d, g):
    """The away end zone is on the left. `spot` reads like "PHI 35" or "50"."""
    words = str(g.get("spot", "")).split()
    if not words or not words[-1].isdigit():
        return
    yard = int(words[-1])
    if yard != 50 and len(words) > 1 and words[0] == g["home"]["abbr"]:
        yard = 100 - yard
    d.rectangle((0, 61, FIELD_LEFT - 1, 63), fill=tuple(g["away"]["color"]))
    d.rectangle((64 - FIELD_LEFT, 61, 63, 63), fill=tuple(g["home"]["color"]))
    d.rectangle((FIELD_LEFT, 61, FIELD_LEFT + FIELD_WIDTH - 1, 63), fill=GRASS)
    x = FIELD_LEFT + round(max(0, min(100, yard)) / 100 * (FIELD_WIDTH - 1))
    d.rectangle((x - 1, 60, x + 1, 63), fill=GOLD)


def live(d, g):
    left = g.get("timeouts") or [None, None]
    for y, side, count in ((1, "away", left[0]), (15, "home", left[1])):
        team_row(d, y, g[side], str(g[side]["score"]))
        if g.get("possession") == side:
            football(d, y)
        timeouts(d, y, count)
    fitted(d, 31, clock_line(g), WHITE)
    if g.get("halftime") or g.get("period_over"):
        return
    if g.get("down"):
        fitted(d, 43, g["down"], RED if g.get("red_zone") else GOLD)
    if g.get("spot"):
        font.centered(d, 54, "ON " + g["spot"], DIM)
        field(d, g)


def final(d, g):
    team_row(d, 8, g["away"], str(g["away"]["score"]))
    team_row(d, 22, g["home"], str(g["home"]["score"]))
    fitted(d, 42, "FINAL/OT" if (g.get("period") or 4) > 4 else "FINAL", GOLD)


def upcoming(d, g):
    start = time.localtime(g["start"])
    for y, side in ((1, "away"), (15, "home")):
        team_row(d, y, g[side], g[side].get("record", ""), size=1)
    kickoff = "TBD" if g.get("tbd") else clock_text(start)
    if g["view"] == "next":
        font.centered(d, 31, "NEXT GAME", DIM)
        font.centered(d, 40, "%s %d" % (MONTHS[start.tm_mon - 1], start.tm_mday), GOLD, 2)
        font.centered(d, 55, "%s %s" % (DAYS[start.tm_wday], kickoff), WHITE)
    else:
        font.centered(d, 34, "KICKOFF", DIM)
        font.centered(d, 44, kickoff, GOLD, 3)


def table(d, division):
    font.centered(d, 1, division.get("title") or "DIVISION", DIM)
    d.line((0, 8, 63, 8), fill=(45, 50, 65))
    for i, row in enumerate(division["rows"][:4]):
        y = 13 + i * 11
        color = GOLD if row.get("favorite") else WHITE
        record = "%d-%d" % (row["wins"], row["losses"])
        if row.get("ties"):
            record += "-%d" % row["ties"]
        font.draw(d, 2, y, row["abbr"], color)
        font.draw(d, 18, y, record, color)
        font.draw(d, 63 - font.width(row["gb"]), y, row["gb"], DIM)


class Nfl(Screen):
    def _page(self, ctx):
        """(what to draw, its data): each game in turn, then the table."""
        pages = [(g["view"], g) for g in ctx.data.get("games") or []]
        if (ctx.data.get("table") or {}).get("rows"):
            pages.append(("table", ctx.data["table"]))
        if not pages:
            return "none", {}
        return pages[int(ctx.now // PAGE_S) % len(pages)]

    def view(self, ctx):
        page, g = self._page(ctx)
        away, home = g.get("away") or {}, g.get("home") or {}
        return ("nfl", page, g.get("id")), (
            away.get("score"), home.get("score"), g.get("period"), g.get("clock"),
            g.get("halftime"), g.get("period_over"), g.get("possession"), g.get("down"),
            g.get("spot"), g.get("red_zone"), tuple(g.get("timeouts") or ()),
            g.get("start"), ctx.data.get("note"))

    def fps(self, ctx):
        return 2

    def render(self, ctx):
        img = blank()
        d = ImageDraw.Draw(img)
        page, g = self._page(ctx)
        if page == "table":
            table(d, g)
        elif page == "live":
            live(d, g)
        elif page == "final":
            final(d, g)
        elif page in ("pre", "next"):
            upcoming(d, g)
        else:
            font.centered(d, 20, "NFL", WHITE, 2)
            font.centered(d, 38, ctx.data.get("note") or "LOADING", DIM)
        return img
