"""The Pi software, served by this server so a new Pi needs one command and no
access to the code repository. Running the same command again updates it."""

import importlib.util
import io
import os
import shlex
import tarfile

PI_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi")
PRIVATE = {"config.json", "wifi-password"}          # never leave the machine they're on


def _load_version():
    spec = importlib.util.spec_from_file_location("panel_version", os.path.join(PI_DIR, "panel", "version.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.code_version()


def latest_version():
    return _load_version() if os.path.isdir(PI_DIR) else ""


def archive():
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for folder, folders, files in os.walk(PI_DIR):
            folders[:] = sorted(f for f in folders if f != "__pycache__")
            for name in sorted(files):
                if name in PRIVATE or name.endswith(".pyc"):
                    continue
                path = os.path.join(folder, name)
                with open(path, "rb") as f:
                    data = f.read().replace(b"\r\n", b"\n")       # a Windows checkout still runs
                info = tarfile.TarInfo("pi/" + os.path.relpath(path, PI_DIR).replace(os.sep, "/"))
                info.size, info.mode = len(data), 0o755 if name.endswith(".sh") else 0o644
                tar.addfile(info, io.BytesIO(data))
    return out.getvalue()


def setup_script(server_url):
    return """#!/usr/bin/env bash
# Installs or updates the panel software on a Raspberry Pi.
set -euo pipefail
SERVER=%s
DEST="$HOME/matrix-panel"
if [ -d "$DEST/.git" ]; then
    # Don't write over a checkout, or the next "git pull" would refuse.
    echo "This Pi takes its code from GitHub. Update with: bash ~/matrix-panel/pi/update.sh"
else
    new="$(mktemp -d)"
    # Download and unpack completely before touching what's installed.
    curl -fsSL "$SERVER/setup/pi.tar.gz" -o "$new/pi.tar.gz"
    tar xzf "$new/pi.tar.gz" -C "$new"
    mkdir -p "$DEST/pi"
    sudo chown -R "$(id -un):" "$DEST"      # an earlier sudo may have taken it over
    sudo rm -rf "$DEST/pi/panel"
    cp -r "$new/pi/." "$DEST/pi/"
    rm -rf "$new"
fi
# Questions are read from the keyboard, since this script itself arrived on stdin.
if (: </dev/tty) 2>/dev/null; then
    bash "$HOME/matrix-panel/pi/install.sh" "$SERVER" </dev/tty
else
    bash "$HOME/matrix-panel/pi/install.sh" "$SERVER" </dev/null
fi
""" % shlex.quote(server_url.rstrip("/"))
