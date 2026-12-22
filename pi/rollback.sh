#!/usr/bin/env bash
# Stop the new panel service and bring the old matrix-agent back.
set -euo pipefail
sudo systemctl disable --now matrix-panel
sudo systemctl enable --now matrix-agent
echo "Back on the old system."
