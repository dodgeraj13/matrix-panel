# Matrix panel

A 64x64 Adafruit LED panel on a Raspberry Pi Zero 2 W with the RGB Matrix Bonnet.

```
web/  (your phone)  ->  server/  (Render)  <-  pi/  (the panel)
```

The server decides what is on screen, in this order: a finished timer, sleep, a
message from another panel, your team's live game, the schedule, then whatever
you picked. The Pi draws it, and only redraws when something changes.

## Schedule, sleep and dimming

* **Schedule off:** the panel shows what you picked.
* **Schedule on:** the time slot for this moment decides. It never changes your
  settings, so switching it off puts you back on your own pick.
* **Picking something while it's on** pauses it until its next change (or press
  Resume). Just looking through the controls doesn't.
* **Sleep** turns the panel off nightly or after a countdown. Picking something
  wakes it for the rest of that night.
* **Night dimming** caps brightness in a window. Moving the slider overrides it
  until morning.

Times follow the Pi's time zone. These run on the server, so if the Pi loses its
connection it keeps showing the last screen until it's back.

## Wi-Fi setup

If the Pi can't get onto any Wi-Fi (45 seconds after starting, or 3 minutes after
losing it), the panel shows a `Matrix-Setup` network and its password. Join it
from a phone, pick your Wi-Fi on the page that pops up (or go to `10.42.0.1`).
It keeps retrying saved networks every 5 minutes, and never edits or deletes
them. An internet outage with the router still up does nothing.

## Features

| Group | What's in it |
|---|---|
| Music | Spotify (live), custom album art with rotation |
| Art | Draw, picture upload, private and public galleries, guest drawing page (`/guest.html`) |
| Info | Weather, clock, stocks, MLB, commute map |
| General | Text, GIF, timer, stopwatch, screensaver |
| Messages | Pair two panels, send text or pictures, see whether it was dismissed, unsend |
| Always there | Weekly schedule, sleep, night dimming, Wi-Fi setup |

## Where things live

| To change... | Edit |
|---|---|
| How a screen looks | `pi/panel/screens/` |
| Transitions, idle behaviour | `pi/panel/engine.py` |
| The pop-up banner | `pi/panel/overlay.py` |
| LED hardware settings | `pi/panel/display.py`, `pi/config.json` |
| A feature's settings and routes | `server/features/` |
| Spotify, MLB, stocks, weather, map data | `server/providers/` |
| Which feature wins the screen | `TAKEOVERS` in `server/features/__init__.py` |
| Schedule rules / sleep and dimming | `server/features/schedule.py` / `power.py` |
| Wi-Fi setup | `pi/panel/wifi.py` |
| A feature's controls on the web page | `web/js/features/` |

**Adding a feature:** a `Feature` in `server/features/` (list it in `__init__.py`
and add its mode to `server/modes.py`), a screen in
`pi/panel/screens/`, and a file in `web/js/features/` listed in `web/js/main.js`.

## Try it on a computer

```bash
pip install -r server/requirements.txt
python server/dev.py
```

Open http://127.0.0.1:8765; the throwaway key is in `server/dev.py`. To run a
pretend Pi, put `{"server_url": "http://127.0.0.1:8765", "key": "<that key>"}` in
`pi/config.json`, then from `pi/` run `python -m panel --sim ../sim` and look at
`sim/panel.png`.

To try a real Pi before deploying, run `python server/lan.py` and use
`http://<this computer's address>:8766` as the server URL. The key it creates is
in `sim/lan-key.txt`. Plain HTTP, so home network only.

Tests: `python -m unittest discover -s tests`

## Deploy the server (Render)

Create a web service from this repo (`render.yaml` describes it) and set:

| Variable | Value |
|---|---|
| `PANEL_KEYS` | `main:` plus a new random secret (`python -c "import secrets; print(secrets.token_urlsafe(24))"`). Add `,name:secret` for another panel |
| `REDIS_URL` | Your existing Redis. Without it everything is lost on each restart |
| `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET` | From your Spotify app |
| `MAPBOX_TOKEN` | Optional: live traffic and your map style. Without it the route is drawn on black |

In the Spotify developer dashboard add the redirect URI
`https://<your-service>.onrender.com/api/spotify/callback`.

## Set up the Pi

```bash
git clone <this repo> ~/matrix-panel
bash ~/matrix-panel/pi/install.sh
```

It asks for the server URL and key, stops the old `matrix-agent` and starts
`matrix-panel` and `matrix-wifi`. To go back: `bash ~/matrix-panel/pi/rollback.sh`.

Check how fast frames draw on the Pi:

```bash
sudo systemctl stop matrix-panel && cd ~/matrix-panel/pi && sudo python3 -m panel --bench
```

Then `sudo systemctl start matrix-panel`. If the picture flickers or ghosts, try
`gpio_slowdown` 3 in `pi/config.json`. `hardware_mapping` is `adafruit-hat-pwm`
(needs the GPIO4-GPIO18 solder bridge, which your old setup used).

## Not moved over

The Iron Man look and the old MLB news ticker. Data saved in the old system isn't imported.
