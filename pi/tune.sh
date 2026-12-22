#!/usr/bin/env bash
# Pi settings that make the panel steadier and harder to knock offline.
# Safe to run again. install.sh runs it; on its own: bash pi/tune.sh
set -euo pipefail
BOOT=/boot/firmware
[ -f "$BOOT/config.txt" ] || BOOT=/boot
reboot_needed=""

# The LED library can't share the sound hardware.
if ! grep -q '^dtparam=audio=off' "$BOOT/config.txt"; then
    if grep -q '^dtparam=audio=on' "$BOOT/config.txt"; then
        sudo sed -i 's/^dtparam=audio=on/dtparam=audio=off/' "$BOOT/config.txt"
    else
        printf '\n[all]\ndtparam=audio=off\n' | sudo tee -a "$BOOT/config.txt" >/dev/null
    fi
    reboot_needed=1
fi
echo 'blacklist snd_bcm2835' | sudo tee /etc/modprobe.d/blacklist-rgb-matrix.conf >/dev/null

# Keep one processor core free for driving the LEDs (steadier picture).
# Only the first line of cmdline.txt counts; some guides leave it on a second one.
if [ "$(nproc)" -ge 4 ] && ! head -n 1 "$BOOT/cmdline.txt" | grep -q isolcpus; then
    sudo cp "$BOOT/cmdline.txt" "$BOOT/cmdline.txt.before-matrix"
    sudo sed -i -e '1 s/[[:space:]]*$/ isolcpus=3/' \
        -e '2,$ { /^[[:space:]]*isolcpus=[0-9,-]*[[:space:]]*$/d }' "$BOOT/cmdline.txt"
    reboot_needed=1
fi

# Wi-Fi power saving makes small Pis drop off the network.
if [ -d /etc/NetworkManager/conf.d ]; then
    printf '[connection]\nwifi.powersave = 2\n' | sudo tee /etc/NetworkManager/conf.d/matrix-powersave.conf >/dev/null
    sudo iw dev wlan0 set power_save off 2>/dev/null || true
fi

# Logs: keep the last 100 MB, to spare the SD card.
sudo install -d /etc/systemd/journald.conf.d
printf '[Journal]\nSystemMaxUse=100M\n' | sudo tee /etc/systemd/journald.conf.d/matrix.conf >/dev/null
sudo systemctl restart systemd-journald

# Reboot by itself if it ever freezes completely.
sudo install -d /etc/systemd/system.conf.d
printf '[Manager]\nRuntimeWatchdogSec=15\n' | sudo tee /etc/systemd/system.conf.d/matrix.conf >/dev/null
sudo systemctl daemon-reexec

echo "Pi settings applied."
[ -z "$reboot_needed" ] || echo "Reboot to finish: sudo reboot"
