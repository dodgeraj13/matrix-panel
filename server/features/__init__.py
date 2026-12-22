"""Every feature the server offers. To add one, write it and list it here."""

from .art import Draw, Gif, Picture
from .custom import Custom
from .gallery import Gallery
from .general import Screensaver, Stopwatch, Text, Timer
from .info import Clock, Map, Stocks, Weather
from .messages import Messages
from .mlb import Mlb
from .spotify import Spotify

ALL = [Spotify, Custom, Draw, Picture, Gallery, Weather, Clock, Stocks, Mlb, Map,
       Text, Gif, Timer, Stopwatch, Screensaver, Messages]

# Features that can grab the panel, highest priority first.
TAKEOVERS = ["messages", "timer", "mlb"]
