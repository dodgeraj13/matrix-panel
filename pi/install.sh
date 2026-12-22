#!/usr/bin/env bash
# Install the new panel service on the Pi and switch over to it.
# Run as your normal user:   bash pi/install.sh
# Go back to the old system: bash pi/rollback.sh
set -euo pipefail
PI_DIR="$(cd "$(dirname "$0")" && pwd)"

# Reuse an interpreter that already has the LED library, so the Zero does not
# have to spend ages compiling it again.
PY=""
for candidate in /usr/bin/python3 \
    "$HOME/matrix-agent/matrix-agent/.venv/bin/python" \
    "$HOME/rpi-spotify-matrix-display/.venv/bin/python"; do
    if [ -x "$candidate" ] && sudo "$candidate" -c "import rgbmatrix, PIL" 2>/dev/null; then
        PY="$candidate"
        break
    fi
done
if [ -z "$PY" ]; then
    echo "No Python here has both rgbmatrix and Pillow." >&2
    echo "Install them first (the old setup.sh in pi-matrix does this)." >&2
    exit 1
fi
echo "Using $PY"

if [ ! -f "$PI_DIR/config.json" ]; then
    read -rp "Server URL (https://...): " url
    read -rsp "Panel key: " key
    echo
    ( umask 077
      URL="$url" KEY="$key" "$PY" -c 'import json,os; print(json.dumps({"server_url": os.environ["URL"].rstrip("/"), "key": os.environ["KEY"]}, indent=2))' > "$PI_DIR/config.json" )
fi

# Only one program may drive the panel.
if systemctl list-unit-files matrix-agent.service >/dev/null 2>&1; then
    sudo systemctl disable --now matrix-agent || true
    sudo pkill -f 'controller_v3\.py|_display\.py|mlb-led-scoreboard/main\.py' || true
fi

sudo tee /etc/systemd/system/matrix-panel.service >/dev/null <<EOF
[Unit]
Description=Matrix panel
Wants=network-online.target
After=network-online.target

[Service]
WorkingDirectory=$PI_DIR
ExecStart=$PY -m panel
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable matrix-panel
sudo systemctl restart matrix-panel
echo "Installed. Logs: sudo journalctl -u matrix-panel -f"
