"""Live, upcoming and finished games, plus the division table between them."""

import time

from PIL import ImageDraw

from .. import font
from .base import Screen, blank, clock_text

WHITE, DIM, GOLD = (255, 255, 255), (130, 140, 160), (255, 210, 90)
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
PAGE_S = 8


def team_row(d, y, team, score):
    d.rectangle((0, y, 63, y + 12), fill=tuple(team["color"]))
    font.draw(d, 3, y + 2, team["abbr"], WHITE, 2)
    if score is not None:
        text = str(score)
        font.draw(d, 61 - font.width(text, 2), y + 2, text, WHITE, 2)


def diamond(d, x, y, filled):
    d.polygon([(x, y - 4), (x + 4, y), (x, y + 4), (x - 4, y)],
              fill=GOLD if filled else None, outline=GOLD if filled else DIM)


def live(d, g):
    team_row(d, 1, g["away"], g["away"]["score"])
    team_row(d, 15, g["home"], g["home"]["score"])
    between = g.get("state") in ("Middle", "End")
    half = g.get("state", "")[:3].upper() if between else ("▲" if g.get("top") else "▼")
    font.draw(d, 2, 33, "%s%s" % (half, g.get("inning") or ""), WHITE, 1 if between else 2)
    first, second, third = g.get("bases") or (False, False, False)
    diamond(d, 52, 36, first)
    diamond(d, 45, 31, second)
    diamond(d, 38, 36, third)
    font.draw(d, 2, 51, "%d-%d" % (g.get("balls", 0), g.get("strikes", 0)), WHITE, 2)
    font.draw(d, 36, 50, "OUT", DIM)
    for i in range(3):
        x = 37 + i * 7
        d.ellipse((x, 57, x + 4, 61), fill=(230, 70, 70) if i < g.get("outs", 0) else None,
                  outline=(230, 70, 70))


def final(d, g):
    team_row(d, 8, g["away"], g["away"]["score"])
    team_row(d, 22, g["home"], g["home"]["score"])
    innings = g.get("inning") or 9
    font.centered(d, 42, "FINAL" if innings == 9 else "FINAL/%d" % innings, GOLD, 1)


def upcoming(d, g):
    start = time.localtime(g["start"])
    team_row(d, 1, g["away"], None)
    team_row(d, 15, g["home"], None)
    for y, team in ((3, g["away"]), (17, g["home"])):
        font.draw(d, 62 - font.width(team["pitcher"][:8]), y + 2, team["pitcher"][:8], WHITE)
    if g["view"] == "next":
        font.centered(d, 34, "NEXT GAME", DIM)
        font.centered(d, 43, "%s %d" % (MONTHS[start.tm_mon - 1], start.tm_mday), GOLD, 2)
        font.centered(d, 56, clock_text(start), WHITE)
    else:
        font.centered(d, 34, "FIRST PITCH", DIM)
        font.centered(d, 44, clock_text(start), GOLD, 3)


def table(d, rows):
    font.centered(d, 1, "DIVISION", DIM)
    d.line((0, 8, 63, 8), fill=(45, 50, 65))
    for i, row in enumerate(rows[:5]):
        y = 12 + i * 10
        color = GOLD if row.get("favorite") else WHITE
        font.draw(d, 2, y, row["abbr"], color)
        record = "%d-%d" % (row["wins"], row["losses"])
        font.draw(d, 18, y, record, color)
        font.draw(d, 63 - font.width(row["gb"]), y, row["gb"], DIM)


class Mlb(Screen):
    def _page(self, ctx):
        """"next game" and the table take turns when nothing is on."""
        g = ctx.data
        rows = g.get("table") or []
        if rows and (g.get("view") == "none" or int(ctx.now // PAGE_S) % 2):
            return "table"
        return g.get("view", "none")

    def view(self, ctx):
        g, page = ctx.data, self._page(ctx)
        away, home = g.get("away") or {}, g.get("home") or {}
        return ("mlb", page), (g.get("id"), away.get("score"), home.get("score"), g.get("inning"),
                               g.get("state"), g.get("top"), g.get("outs"), g.get("balls"),
                               g.get("strikes"), tuple(g.get("bases") or ()), g.get("note"))

    def fps(self, ctx):
        return 2

    def render(self, ctx):
        img = blank()
        d = ImageDraw.Draw(img)
        g, page = ctx.data, self._page(ctx)
        if page == "table":
            table(d, g["table"])
        elif page in ("live", "final"):
            (live if page == "live" else final)(d, g)
        elif page in ("pre", "next"):
            upcoming(d, g)
        else:
            font.centered(d, 20, "MLB", WHITE, 2)
            font.centered(d, 38, g.get("note") or "LOADING", DIM)
        return img
