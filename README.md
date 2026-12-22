# Matrix panel

A 64x64 Adafruit LED panel on a Raspberry Pi Zero 2 W with the RGB Matrix Bonnet.

```
web/  (your phone)  ->  server/  (a VM or Render)  <-  pi/  (any number of panels)
```

The server decides what is on screen, in this order: a finished timer, sleep, a
message from another panel, your team's live game, the schedule, then whatever
you picked. The Pi draws it, and only redraws when something changes.

## Set up a new Pi

You need the server running first ([Run the server](#run-the-server)), and a key
for the new panel from its admin page (`/admin.html` > Add a Pi).

**1. Flash the card.** In Raspberry Pi Imager pick Raspberry Pi OS Lite
(Bookworm, the version this was tested on) and set your Wi-Fi, a username and SSH.

**2. Let the Pi read this private repo** (once per Pi). Paste on the Pi:

```bash
sudo apt-get update && sudo apt-get install -y git
[ -f ~/.ssh/id_ed25519 ] || ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
cat ~/.ssh/id_ed25519.pub
```

Copy the line it prints into
<https://github.com/dodgeraj13/matrix-panel/settings/keys/new>. Leave "Allow
write access" off.

**3. Install.** Paste on the Pi, and answer yes if asked to trust github.com:

```bash
git clone git@github.com:dodgeraj13/matrix-panel.git ~/matrix-panel
bash ~/matrix-panel/pi/install.sh
sudo reboot
```

It asks for the server address, the panel key, and whether the GPIO4-GPIO18
jumper is soldered. If the LED library is missing it builds it, which is slow on
a Zero.

**Update a Pi** after pushing changes:

```bash
bash ~/matrix-panel/pi/update.sh
```

**Without GitHub:** the server can hand out the code itself. Run
`curl -fsSL http://<server>:8000/setup | bash` on the Pi instead of steps 2 and 3,
and again to update.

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
| Always there | Weekly schedule, sleep, night dimming, Wi-Fi setup, fade or slide transitions |
| Admin (`/admin.html`) | Every panel and its status, adding Pis, keys, the public gallery |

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
| The admin page | `web/js/admin.js`, `server/api_admin.py` |
| Panels and their keys | `server/registry.py` |

**Adding a feature:** a `Feature` in `server/features/` (list it in `__init__.py`
and add its mode to `server/modes.py`), a screen in
`pi/panel/screens/`, and a file in `web/js/features/` listed in `web/js/main.js`.

## Try it on a computer

```bash
pip install -r server/requirements.txt
python server/dev.py
```

Open http://127.0.0.1:8765; the throwaway keys are in `server/dev.py`. To run a
pretend Pi, put `{"server_url": "http://127.0.0.1:8765", "key": "<that key>"}` in
`pi/config.json`, then from `pi/` run `python -m panel --sim ../sim` and look at
`sim/panel.png`.

To try a real Pi before deploying, run `python server/lan.py` and use
`http://<this computer's address>:8766` as the server URL. The keys it creates
are in `sim/lan-key.txt` and `sim/admin-key.txt`. Plain HTTP, so home network only.

Tests: `python -m unittest discover -s tests`

## Run the server

**On a Debian or Ubuntu VM** (1 core, 1 GB, 10 GB is plenty):

```bash
git clone git@github.com:dodgeraj13/matrix-panel.git ~/matrix-panel
sudo bash ~/matrix-panel/server/install.sh
```

The VM needs access to the private repo too: add its key as in step 2 of
[Set up a new Pi](#set-up-a-new-pi). The server starts at boot, and the script
prints where the admin page is and how to read the admin key. Data is one SQLite file, `/var/lib/matrix-panel/data.db`; back that up. To
update: `git pull`, then run the script again. To reach it from outside your
home, or to link Spotify from another device, put it behind a tunnel that gives
it an `https` address (Cloudflare Tunnel or Tailscale) and enter that address
under Service keys on the admin page.

**Or on Render** (`render.yaml` describes it): set `ADMIN_KEY` to a new random
secret and `REDIS_URL` to your Redis (without it everything is lost on restart).

Settings, all optional apart from one of the first two:

| Variable | Value |
|---|---|
| `ADMIN_KEY` | Turns on the admin page. 16+ random characters |
| `PANEL_KEYS` | `name:key,name:key`, for panels fixed in settings instead of added on the admin page |
| `PUBLIC_URL` | The address people use, for Spotify sign-in |
| `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `MAPBOX_TOKEN` | Can be entered on the admin page instead |

In the Spotify developer dashboard, add the redirect address the admin page shows.

Panel keys and service keys entered on the admin page are stored in the data
file, so anyone who has that file or the admin key has all of them.

## About the Pi

The first install applies `pi/tune.sh`: sound off, one core reserved for the
LEDs, Wi-Fi power saving off, logs capped at 100 MB, and a reboot if the Pi ever
freezes. Updates leave these alone; `bash ~/matrix-panel/pi/tune.sh` applies them
again. The admin page shows which Pis are behind.

Check how fast frames draw:

```bash
sudo systemctl stop matrix-panel && cd ~/matrix-panel/pi && sudo python3 -m panel --bench
```

Then `sudo systemctl start matrix-panel`. If the picture flickers or ghosts, try
`gpio_slowdown` 3 in `pi/config.json`. Logs:
`sudo journalctl -u matrix-panel -u matrix-wifi -f`.

## Not moved over

The Iron Man look and the old MLB news ticker. Data saved in the old system isn't imported.
