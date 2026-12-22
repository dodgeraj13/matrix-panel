#!/usr/bin/env bash
# Stop the new panel service and bring the old matrix-agent back.
set -euo pipefail
sudo systemctl disable --now matrix-panel
sudo systemctl disable --now matrix-wifi 2>/dev/null || true
sudo systemctl enable matrix-wifi-provision 2>/dev/null || true
sudo systemctl enable --now matrix-agent
echo "Back on the old system."
