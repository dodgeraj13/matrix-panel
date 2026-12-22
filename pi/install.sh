#!/usr/bin/env bash
# Install or update the panel software on a Raspberry Pi. Run as your normal user:
#   bash pi/install.sh [server URL]
# Skip the system settings (tune.sh):  NO_TUNE=1 bash pi/install.sh
# Go back to the old system:           bash pi/rollback.sh
set -euo pipefail
PI_DIR="$(cd "$(dirname "$0")" && pwd)"
SERVER="${1:-}"

# Reuse an interpreter that already has the LED library, so the Zero does not
# have to spend ages compiling it again.
find_python() {
    for candidate in /usr/bin/python3 \
        "$HOME/matrix-agent/matrix-agent/.venv/bin/python" \
        "$HOME/rpi-spotify-matrix-display/.venv/bin/python"; do
        if [ -x "$candidate" ] && sudo "$candidate" -c "import rgbmatrix, PIL" 2>/dev/null; then
            echo "$candidate"
            return
        fi
    done
}

PY="$(find_python)"
if [ -z "$PY" ]; then
    echo "Building the LED library. On a Pi Zero this takes a long while."
    sudo apt-get update
    sudo apt-get install -y python3-dev python3-pip python3-pil cython3 git cmake
    sudo /usr/bin/python3 -m pip install --break-system-packages \
        git+https://github.com/hzeller/rpi-rgb-led-matrix
    PY="$(find_python)"
    [ -n "$PY" ] || { echo "The LED library didn't install; see the messages above." >&2; exit 1; }
fi
echo "Using $PY"

setting() {   # setting <name>: read one value from config.json
    "$PY" -c 'import json,sys; print(json.load(open(sys.argv[1])).get(sys.argv[2], ""))' "$PI_DIR/config.json" "$1"
}

if [ -f "$PI_DIR/config.json" ] && [ -n "$SERVER" ] && [ "$(setting server_url)" != "$SERVER" ]; then
    answer=n
    read -rp "Move this panel from $(setting server_url) to $SERVER? [y/N] " answer || true
    if [ "${answer,,}" = y ]; then
        read -rsp "Panel key on that server (Enter keeps the current one): " key
        echo
        URL="$SERVER" KEY="$key" "$PY" - "$PI_DIR/config.json" <<'PYTHON'
import json, os, sys
path = sys.argv[1]
config = json.load(open(path))
config["server_url"] = os.environ["URL"].rstrip("/")
config["key"] = os.environ["KEY"] or config["key"]
json.dump(config, open(path, "w"), indent=2)
PYTHON
    fi
fi

if [ ! -f "$PI_DIR/config.json" ]; then
    url="$SERVER"
    [ -n "$url" ] || read -rp "Server URL: " url
    read -rsp "Panel key: " key
    echo
    read -rp "Is the GPIO4-GPIO18 jumper soldered on the bonnet? [y/N] " jumper
    mapping=adafruit-hat
    [ "${jumper,,}" = y ] && mapping=adafruit-hat-pwm
    slowdown=2
    grep -q "Raspberry Pi 4" /proc/device-tree/model 2>/dev/null && slowdown=4
    ( umask 077
      URL="$url" KEY="$key" MAPPING="$mapping" SLOW="$slowdown" "$PY" -c '
import json, os
e = os.environ
print(json.dumps({"server_url": e["URL"].rstrip("/"), "key": e["KEY"],
                  "hardware_mapping": e["MAPPING"], "gpio_slowdown": int(e["SLOW"])}, indent=2))' \
        > "$PI_DIR/config.json" )
fi

# Only one program may drive the panel.
if systemctl list-unit-files matrix-agent.service >/dev/null 2>&1; then
    sudo systemctl disable --now matrix-agent 2>/dev/null || true
    sudo pkill -f 'controller_v3\.py|_display\.py|mlb-led-scoreboard/main\.py' || true
fi

# No waiting for the network: the panel shows what's happening while it connects.
sudo tee /etc/systemd/system/matrix-panel.service >/dev/null <<UNIT
[Unit]
Description=Matrix panel

[Service]
WorkingDirectory=$PI_DIR
ExecStart=$PY -m panel
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT

# Wi-Fi setup hotspot (needs NetworkManager, the default on Raspberry Pi OS).
# It replaces the old matrix-wifi-provision service.
if command -v nmcli >/dev/null; then
    sudo systemctl disable --now matrix-wifi-provision 2>/dev/null || true
    sudo tee /etc/systemd/system/matrix-wifi.service >/dev/null <<UNIT
[Unit]
Description=Matrix panel Wi-Fi setup
Wants=NetworkManager.service
After=NetworkManager.service

[Service]
WorkingDirectory=$PI_DIR
ExecStart=$PY -m panel.wifi
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
    WIFI=matrix-wifi
else
    echo "nmcli not found, skipping Wi-Fi setup."
    WIFI=""
fi

sudo systemctl daemon-reload
sudo systemctl enable matrix-panel $WIFI
sudo systemctl restart matrix-panel $WIFI
[ -n "${NO_TUNE:-}" ] || bash "$PI_DIR/tune.sh"
echo "Installed. Logs: sudo journalctl -u matrix-panel -u matrix-wifi -f"
