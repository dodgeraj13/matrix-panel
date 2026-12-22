"""Screens: one file per thing the panel can show.

A screen is a module-level object with:

    view(ctx)    -> (scene, key)  cheap. A new `scene` crossfades; a new `key`
                                  just redraws. Unchanged means do nothing.
    render(ctx)  -> 64x64 RGB image

To add a feature, write a file here and add it to SCREENS.
"""

from . import draw, spotify, status, weather

SCREENS = {
    "connecting": status.Connecting(),
    "off": status.Off(),
    "spotify": spotify.Spotify(),
    "draw": draw.Draw(),
    "weather": weather.Weather(),
}
