#!/usr/bin/env bash
# Get the latest code from GitHub and restart:   bash ~/matrix-panel/pi/update.sh
set -euo pipefail
cd "$(dirname "$0")/.."
git pull --ff-only
exec bash pi/install.sh
