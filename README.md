# Matrix panel

A 64x64 Adafruit LED panel on a Raspberry Pi Zero 2 W with the RGB Matrix Bonnet.
Spotify album art, drawing and weather, with pop-up notifications over any of them.

```
web/  (your phone)  ->  server/  (Render)  <-  pi/  (the panel)
```

## Where things live

| To change... | Edit |
|---|---|
| How a screen looks | `pi/panel/screens/` (one file each) |
| Transitions, idle behaviour | `pi/panel/engine.py` |
| The pop-up banner | `pi/panel/overlay.py` |
| LED hardware settings | `pi/panel/display.py`, `pi/config.json` |
| Spotify or weather data | `server/spotify.py`, `server/weather.py` |
| What the web page calls | `server/api_web.py` |
| The web page | `web/` (one JS file per tab) |

**Adding a screen:** write `pi/panel/screens/yours.py` with `view()` and `render()`,
list it in `screens/__init__.py`, add the mode name to `Settings` in
`server/api_web.py`, and add a button and tab in `web/`.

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
| `PANEL_KEYS` | `main:` followed by a new random secret (`python -c "import secrets; print(secrets.token_urlsafe(24))"`) |
| `REDIS_URL` | Your existing Redis. Without it, settings are lost on each restart |
| `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET` | From your Spotify app |

In the Spotify developer dashboard add the redirect URI
`https://<your-service>.onrender.com/api/spotify/callback`.

## Set up the Pi

```bash
git clone <this repo> ~/matrix-panel
bash ~/matrix-panel/pi/install.sh
```

It asks for the server URL and key, stops the old `matrix-agent` and starts
`matrix-panel`. To go back: `bash ~/matrix-panel/pi/rollback.sh`.

Check how fast frames draw on the Pi (stop the service first):

```bash
sudo systemctl stop matrix-panel && cd ~/matrix-panel/pi && sudo python3 -m panel --bench
```

Then `sudo systemctl start matrix-panel`.

If the picture flickers or ghosts, try `gpio_slowdown` 3 in `pi/config.json`.
`hardware_mapping` is `adafruit-hat-pwm` (needs the GPIO4-GPIO18 solder bridge,
which your old setup used).

## Not moved over yet

MLB, clock, stocks, timer, stopwatch, text, pictures, GIFs, map, screensaver,
pinned "custom music", paired-display messages, schedules, auto-sleep and
Wi-Fi setup hotspot. Old saved drawings are not imported.
