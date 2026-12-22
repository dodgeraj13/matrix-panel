"""Wi-Fi setup. Runs as its own root service:  python3 -m panel.wifi

When the Pi can't get onto any Wi-Fi, it opens a "Matrix-Setup" hotspot with a
sign-in style page for choosing a network. The panel shows how to join it.

* Only being off Wi-Fi counts. An internet outage with the router up does nothing.
* While the hotspot is open it keeps retrying the saved networks, so a router
  that comes back is picked up without anyone doing anything.
* Saved networks are never edited or deleted.
"""

import argparse
import html
import json
import os
import secrets
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

SSID = "Matrix-Setup"
ADDRESS = "10.42.0.1"
HOTSPOT = "matrix-hotspot"
NEW = "panel-new"
STATUS_FILE = "/run/matrix-wifi.json"
DNS_FILE = "/etc/NetworkManager/dnsmasq-shared.d/matrix-captive.conf"
PASSWORD_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "wifi-password")

BOOT_GRACE = 45          # seconds off Wi-Fi before the hotspot, just after boot
LOST_GRACE = 180         # the same, once it has been online: ride out router restarts
NUDGE_EVERY = 30         # ask NetworkManager to reconnect, in case it gave up
RETRY_EVERY = 300        # leave the hotspot this often to look for saved networks
IDLE_CLIENT = 600        # a phone left on the hotspot doesn't block that for ever


def split_terse(line):
    """Split one line of `nmcli -t` output, where ':' inside a value is escaped."""
    fields, current, escaped = [], "", False
    for char in line:
        if escaped:
            current, escaped = current + char, False
        elif char == "\\":
            escaped = True
        elif char == ":":
            fields.append(current)
            current = ""
        else:
            current += char
    return fields + [current]


class NetworkManager:
    def __init__(self, run=subprocess.run, sleep=time.sleep):
        self.run, self.sleep = run, sleep
        self.security = {}

    def _call(self, *args, timeout=45):
        try:
            done = self.run(list(args), capture_output=True, text=True, timeout=timeout)
            return done.returncode == 0, done.stdout
        except (OSError, subprocess.TimeoutExpired):
            return False, ""

    def _nm(self, *args, timeout=45):
        return self._call("nmcli", *args, timeout=timeout)

    def connected(self):
        ok, out = self._nm("-t", "-f", "DEVICE,STATE,CONNECTION", "device")
        if not ok:
            return True          # can't tell: never open a hotspot on a guess
        for line in out.splitlines():
            fields = split_terse(line)
            if len(fields) >= 3 and fields[0] == "wlan0":
                return fields[1].startswith("connected") and fields[2] != HOTSPOT
        return False

    def saved(self):
        ok, out = self._nm("-t", "-f", "NAME,TYPE", "connection", "show")
        return any(f[1] == "802-11-wireless" and f[0] not in (HOTSPOT, NEW)
                   for f in map(split_terse, out.splitlines()) if len(f) >= 2)

    def nudge(self):
        self._nm("-w", "20", "device", "connect", "wlan0")

    def scan(self):
        """Nearby network names, strongest first. Only works outside hotspot mode."""
        for attempt in range(3):
            ok, out = self._nm("-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list",
                               "--rescan", "yes")
            found = {}
            for fields in map(split_terse, out.splitlines()):
                if len(fields) >= 3 and fields[0] and fields[0] != SSID:
                    strength = int(fields[1]) if fields[1].isdigit() else 0
                    if strength >= found.get(fields[0], (-1,))[0]:
                        found[fields[0]] = (strength, fields[2])
            if found:
                self.security = {name: value[1] for name, value in found.items()}
                return sorted(found, key=lambda name: -found[name][0])
            self.sleep(3)
        return []

    def start_hotspot(self, password):
        try:
            os.makedirs(os.path.dirname(DNS_FILE), exist_ok=True)
            with open(DNS_FILE, "w") as f:
                f.write("address=/#/%s\n" % ADDRESS)       # makes phones pop up the page
        except OSError as error:
            print("[wifi] no sign-in pop-up: %s" % error, flush=True)
        self._nm("connection", "delete", HOTSPOT)
        added, _ = self._nm(
            "connection", "add", "type", "wifi", "ifname", "wlan0", "con-name", HOTSPOT,
            "autoconnect", "no", "ssid", SSID,
            "802-11-wireless.mode", "ap", "802-11-wireless.band", "bg",
            "ipv4.method", "shared", "ipv4.addresses", ADDRESS + "/24", "ipv6.method", "disabled",
            "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.proto", "rsn",
            "wifi-sec.pairwise", "ccmp", "wifi-sec.group", "ccmp", "wifi-sec.psk", password)
        up = added and self._nm("-w", "20", "connection", "up", HOTSPOT)[0]
        if not up:
            self.stop_hotspot()
        return up

    def stop_hotspot(self):
        self._nm("connection", "delete", HOTSPOT)        # also disconnects it
        try:
            os.remove(DNS_FILE)
        except OSError:
            pass

    def has_client(self):
        return bool(self._call("iw", "dev", "wlan0", "station", "dump")[1].strip())

    def join(self, ssid, password):
        """Try a new network. A failure leaves everything as it was."""
        self._nm("connection", "delete", NEW)
        args = ["connection", "add", "type", "wifi", "ifname", "wlan0", "con-name", NEW,
                "ssid", ssid, "connection.autoconnect-retries", "0"]
        if password:
            security = self.security.get(ssid, "")
            wpa3_only = "WPA3" in security and "WPA2" not in security
            args += ["wifi-sec.key-mgmt", "sae" if wpa3_only else "wpa-psk", "wifi-sec.psk", password]
        if ssid not in self.security:
            args += ["802-11-wireless.hidden", "yes"]
        if not (self._nm(*args)[0] and self._nm("-w", "30", "connection", "up", NEW)[0]):
            self._nm("connection", "delete", NEW)
            return False
        self._nm("connection", "delete", "panel-" + ssid)      # an older one of our own
        self._nm("connection", "modify", NEW, "connection.id", "panel-" + ssid)
        return True


PAGE = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Matrix Wi-Fi</title>
<style>body{background:#070b12;color:#e6eef8;font:16px system-ui,sans-serif;margin:0;padding:20px}
form{max-width:380px;margin:auto;display:flex;flex-direction:column;gap:10px}
input,select,button{font:inherit;padding:12px;border-radius:8px;border:1px solid #22314a;background:#101826;color:#e6eef8}
button{background:#5fd4ff;color:#04121a;font-weight:600}p{margin:0;color:#ffb454}</style></head>
<body>%s</body></html>"""


def form_page(networks, message):
    options = "".join("<option>%s</option>" % html.escape(n) for n in networks)
    return PAGE % (
        '<form method="post" action="/connect"><h2>Connect the panel to Wi-Fi</h2>%s'
        '<label>Network</label><select name="ssid">%s<option value="">Other (type below)</option></select>'
        '<input name="other" placeholder="Network name, if not listed" autocapitalize="none" autocorrect="off">'
        '<input name="password" type="password" placeholder="Wi-Fi password">'
        "<button>Connect</button></form>"
        % ("<p>%s</p>" % html.escape(message) if message else "", options))


def read_form(body):
    """(ssid, password) or a sentence saying what is wrong."""
    fields = {k: v[0] for k, v in parse_qs(body, keep_blank_values=True).items()}
    ssid = (fields.get("ssid") or fields.get("other", "")).strip()
    password = fields.get("password", "")
    if not ssid or len(ssid.encode()) > 32:
        return "Choose a network."
    if password and not 8 <= len(password) <= 63:
        return "Wi-Fi passwords are 8 to 63 characters."
    return ssid, password


class Portal:
    """The page served to phones on the hotspot. Listens only on the hotspot."""

    def __init__(self, address=(ADDRESS, 80)):
        self.address, self.server = address, None
        self.networks, self.message = [], ""
        self.pending, self.last_used = None, 0.0

    def start(self, networks, message=""):
        self.networks, self.message, self.pending = networks, message, None
        portal = self

        class Handler(BaseHTTPRequestHandler):
            timeout = 15

            def log_message(self, *args):
                pass

            def reply(self, page):
                body = page.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                # Every address gets the page, which is what triggers the pop-up.
                portal.last_used = time.monotonic()
                self.reply(form_page(portal.networks, portal.message))

            def do_POST(self):
                portal.last_used = time.monotonic()
                length = min(int(self.headers.get("Content-Length") or 0), 2000)
                result = read_form(self.rfile.read(length).decode("utf-8", "replace"))
                if isinstance(result, str):
                    return self.reply(form_page(portal.networks, result))
                self.reply(PAGE % (
                    "<h2>Connecting…</h2><p>Watch the panel. This hotspot closes now; "
                    "if it comes back, the password was wrong.</p>"))
                portal.pending = result

        try:
            self.server = ThreadingHTTPServer(self.address, Handler)
        except OSError as error:
            print("[wifi] setup page unavailable: %s" % error, flush=True)
            return False
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return True

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None

    def take(self):
        pending, self.pending = self.pending, None
        return pending


def publish(info, path=STATUS_FILE):
    """Tell the panel process what to show (nothing when info is None)."""
    try:
        if info is None:
            os.remove(path)
            return
        with open(path + ".tmp", "w") as f:
            json.dump(info, f)
        os.chmod(path + ".tmp", 0o644)
        os.replace(path + ".tmp", path)
    except FileNotFoundError:
        pass


class Setup:
    """Decides when to open and close the hotspot."""

    def __init__(self, net, portal, password, publish=publish, clock=time.monotonic, sleep=time.sleep):
        self.net, self.portal, self.password = net, portal, password
        self.publish, self.clock, self.sleep = publish, clock, sleep
        self.hotspot = False
        self.been_online = False
        self.lost_since = self.last_nudge = None
        self.opened = 0.0
        self.networks = []

    def tick(self):
        if self.hotspot:
            self._in_hotspot()
        else:
            self._watching()

    def _online(self):
        self.lost_since = None
        self.been_online = True
        self.publish(None)

    def _watching(self):
        now = self.clock()
        if self.net.connected():
            if self.lost_since is not None or not self.been_online:
                self._online()
            return
        if self.lost_since is None:
            self.lost_since = self.last_nudge = now
        saved = self.net.saved()
        grace = (LOST_GRACE if self.been_online else BOOT_GRACE) if saved else 10
        if now - self.lost_since >= grace:
            self.open()
        elif saved and now - self.last_nudge >= NUDGE_EVERY:
            self.last_nudge = now
            self.net.nudge()

    def open(self, message=""):
        self.networks = self.net.scan() or self.networks
        if not self.net.start_hotspot(self.password):
            self.lost_since = None               # start the wait again, then retry
            return
        self.hotspot, self.opened = True, self.clock()
        self.portal.start(self.networks, message)
        self.publish({"ssid": SSID, "password": self.password, "address": ADDRESS,
                      "message": "TRY AGAIN" if message else ""})

    def close(self):
        self.portal.stop()
        self.net.stop_hotspot()
        self.hotspot = False

    def _in_hotspot(self):
        request = self.portal.take()
        if request:
            return self._join(*request)
        now = self.clock()
        if now - self.opened < RETRY_EVERY or not self.net.saved():
            return
        if self.net.has_client() and now - max(self.opened, self.portal.last_used) < IDLE_CLIENT:
            return                               # someone is using the setup page
        self.close()
        if self.try_saved():
            self._online()
        else:
            self.open()

    def try_saved(self):
        for attempt in range(3):
            self.net.nudge()
            if self.net.connected():
                return True
            self.sleep(5)
        return False

    def _join(self, ssid, password):
        self.sleep(1.5)                          # let the reply reach the phone
        self.publish({"message": "CONNECTING"})
        self.close()
        if self.net.join(ssid, password):
            self._online()
        else:
            self.open("Couldn't join %s. Check the password and try again." % ssid)


def load_password(path=PASSWORD_FILE):
    """An 8-digit hotspot password, made once. Only shown on the panel itself."""
    try:
        with open(path) as f:
            saved = f.read().strip()
        if len(saved) >= 8:
            return saved
    except OSError:
        pass
    password = "%08d" % secrets.randbelow(10 ** 8)
    with open(path, "w") as f:
        f.write(password)
    os.chmod(path, 0o600)
    return password


def main():
    parser = argparse.ArgumentParser(prog="panel.wifi")
    parser.add_argument("--demo", type=int, metavar="SECONDS",
                        help="open the hotspot now for this long, then rejoin and exit")
    args = parser.parse_args()

    net = NetworkManager()
    setup = Setup(net, Portal(), load_password())
    net.stop_hotspot()                           # left over from a power cut
    publish(None)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        if args.demo:
            setup.open()
            print("[wifi] hotspot %s" % ("open" if setup.hotspot else "FAILED to open"), flush=True)
            end = time.monotonic() + args.demo
            while setup.hotspot and time.monotonic() < end:
                setup.tick()                     # so the setup page really works
                time.sleep(1)
            if setup.hotspot:
                setup.close()
            print("[wifi] back on Wi-Fi: %s" % setup.try_saved(), flush=True)
            return
        print("[wifi] watching", flush=True)
        while True:
            before = setup.hotspot
            try:
                setup.tick()
            except Exception as error:
                print("[wifi] %r" % error, flush=True)
            if setup.hotspot != before:
                print("[wifi] hotspot %s" % ("opened" if setup.hotspot else "closed"), flush=True)
            time.sleep(1 if setup.hotspot else 5)
    finally:
        if setup.hotspot:
            setup.close()
        publish(None)


if __name__ == "__main__":
    main()
