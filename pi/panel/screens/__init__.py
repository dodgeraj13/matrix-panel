"""Screens: what the panel can show. The names match the server's.

A screen has:

    view(ctx)    -> (scene, key)  cheap. A new `scene` crossfades; a new `key`
                                  just redraws. Unchanged means do nothing.
    fps(ctx)     -> how often to look again while something moves (0 = still)
    render(ctx)  -> 64x64 RGB image

To add one, write a file here and add it to SCREENS.
"""

from . import (clock, gif, map, message, mlb, nfl, screensaver, setup, spotify, status, still,
               stocks, text, timing, visit,
               weather)

SCREENS = {
    "connecting": status.Connecting(),
    "off": status.Off(),
    "setup": setup.Setup(),
    "spotify": spotify.Spotify(),
    "custom": still.Still("custom", missing="ALBUM"),
    "draw": still.Still("draw", fade=False),
    "visit": visit.Visit(),
    "picture": still.Still("picture", missing="PICTURE"),
    "weather": weather.Weather(),
    "clock": clock.Clock(),
    "stocks": stocks.Stocks(),
    "mlb": mlb.Mlb(),
    "nfl": nfl.Nfl(),
    "map": map.Map(),
    "text": text.Text(),
    "gif": gif.Gif(),
    "timer": timing.Timer(),
    "stopwatch": timing.Stopwatch(),
    "screensaver": screensaver.Screensaver(),
    "message": message.Message(),
}
