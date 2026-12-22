"""A few facts about this Pi for the admin page. Anything unavailable is left out."""

import socket

from .version import code_version

VERSION = code_version()


def _read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return ""


def _address(server):
    """The address this Pi uses on the network it reaches the server through."""
    host, _, port = server.rpartition(":") if server.count(":") == 1 else (server, "", "443")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((host, int(port)))          # sends nothing
            return s.getsockname()[0]
    except (OSError, ValueError):
        return ""


def snapshot(server):
    info = {"version": VERSION, "host": socket.gethostname()[:40]}
    model = _read("/proc/device-tree/model").strip("\0\n ")
    if model:
        info["model"] = model[:60]
    temp = _read("/sys/class/thermal/thermal_zone0/temp").strip()
    if temp.isdigit():
        info["temp"] = round(int(temp) / 1000)
    uptime = _read("/proc/uptime").split()
    if uptime:
        info["uptime"] = int(float(uptime[0]))
    for line in _read("/proc/net/wireless").splitlines():
        if line.strip().startswith("wlan0:"):
            info["signal"] = int(float(line.split()[3]))       # dBm
    address = _address(server)
    if address:
        info["ip"] = address
    return info
