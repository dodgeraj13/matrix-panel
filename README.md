# Matrix panel

A 64x64 Adafruit LED panel on a Raspberry Pi Zero 2 W with the RGB Matrix Bonnet.

```
web/  (your phone)  ->  server/  (Render)  <-  pi/  (the panel)
```

The server decides what is on screen: a message from another panel, then a
finished timer, then your team's live game, then whatever you picked. The Pi
draws it, and only redraws when something changes.

## Features

| Group | What's in it |
|---|---|
| Music | Spotify (live), custom album art with rotation |
| Art | Draw, picture upload, private and public galleries, guest drawing page (`/guest.html`) |
| Info | Weather, clock, stocks, MLB, commute map |
| General | Text, GIF, timer, stopwatch, screensaver |
| Messages | Pair two panels, send text or pictures, see whether it was dismissed, unsend |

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
| A feature's controls on the web page | `web/js/features/` |

**Adding a feature:** a `Feature` in `server/features/` (list it in `__init__.py`
and add its mode to `Mode` in `server/api_web.py`), a screen in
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
`matrix-panel`. To go back: `bash ~/matrix-panel/pi/rollback.sh`.

Check how fast frames draw on the Pi:

```bash
sudo systemctl stop matrix-panel && cd ~/matrix-panel/pi && sudo python3 -m panel --bench
```

Then `sudo systemctl start matrix-panel`. If the picture flickers or ghosts, try
`gpio_slowdown` 3 in `pi/config.json`. `hardware_mapping` is `adafruit-hat-pwm`
(needs the GPIO4-GPIO18 solder bridge, which your old setup used).

## Not moved over

Mode schedules, auto-sleep, night dimming, the Wi-Fi setup hotspot, the Iron Man
look, and the old MLB news ticker. Data saved in the old system isn't imported.
