#!/usr/bin/env bash
# Run the server on a Debian or Ubuntu machine (such as a VM), starting at boot:
#   sudo bash server/install.sh
# Running it again after updating the code restarts it with the new version.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo." >&2; exit 1; }
DIR="$(cd "$(dirname "$0")/.." && pwd)"
RUN_AS="${SUDO_USER:-root}"
DATA=/var/lib/matrix-panel
ENV_FILE=/etc/matrix-panel.env

apt-get update
apt-get install -y python3-venv
[ -d "$DIR/.venv" ] || sudo -u "$RUN_AS" python3 -m venv "$DIR/.venv"
sudo -u "$RUN_AS" "$DIR/.venv/bin/pip" install --quiet -r "$DIR/server/requirements.txt"

install -d -o "$RUN_AS" -m 700 "$DATA"
if [ ! -f "$ENV_FILE" ]; then
    ( umask 077
      echo "ADMIN_KEY=$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
      echo "DATA_FILE=$DATA/data.db" ) > "$ENV_FILE"
fi

cat > /etc/systemd/system/matrix-server.service <<UNIT
[Unit]
Description=Matrix panel server
Wants=network-online.target
After=network-online.target

[Service]
User=$RUN_AS
WorkingDirectory=$DIR
EnvironmentFile=$ENV_FILE
ExecStart="$DIR/.venv/bin/uvicorn" server.main:create_app --factory --host 0.0.0.0 --port 8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable matrix-server
systemctl restart matrix-server

ADDRESS="$(hostname -I | awk '{print $1}')"
echo
echo "Running. Admin page: http://$ADDRESS:8000/admin.html"
echo "Your admin key:      sudo grep ADMIN_KEY $ENV_FILE"
echo "Logs:                sudo journalctl -u matrix-server -f"
