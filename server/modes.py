"""The modes a person (or the schedule) can put on the panel."""

from typing import Literal

MODE_NAMES = {
    "off": "Off", "spotify": "Live Music", "custom": "Custom Music", "draw": "Draw",
    "picture": "Picture", "weather": "Weather", "clock": "Clock", "stocks": "Stocks", "mlb": "MLB", "nfl": "NFL",
    "map": "Map", "text": "Text", "gif": "GIF", "timer": "Timer", "stopwatch": "Stopwatch",
    "screensaver": "Screensaver",
}

Mode = Literal["off", "spotify", "custom", "draw", "picture", "weather", "clock", "stocks", "mlb", "nfl",
               "map", "text", "gif", "timer", "stopwatch", "screensaver"]
