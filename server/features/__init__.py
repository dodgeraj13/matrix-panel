"""Every feature the server offers. To add one, write it and list it here."""

from .art import Draw, Gif, Picture
from .custom import Custom
from .gallery import Gallery
from .general import Screensaver, Stopwatch, Text, Timer
from .info import Clock, Map, Stocks, Weather
from .messages import Messages
from .mlb import Mlb
from .nfl import Nfl
from .power import Dim, Sleep
from .schedule import Schedule
from .spotify import Spotify
from .visit import Visit

ALL = [Spotify, Custom, Draw, Picture, Gallery, Weather, Clock, Stocks, Mlb, Nfl, Map,
       Text, Gif, Timer, Stopwatch, Screensaver, Messages, Visit,
       Schedule, Sleep, Dim]

# Features that can grab the panel, highest priority first. A finished timer is
# an alarm, so it rings even while asleep; messages wait until you're awake.
# Below all of these comes the schedule, then the mode you picked.
TAKEOVERS = ["timer", "sleep", "visit", "messages", "mlb", "nfl"]
