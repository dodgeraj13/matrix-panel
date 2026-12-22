"""The connection to the server, on background threads so drawing never waits.

Long-polling over plain HTTPS: the server holds each request until something
changes. Standard library only.
"""

import gzip
import json
import threading
import time
from http.client import HTTPConnection, HTTPSConnection
from urllib.parse import quote, urlsplit

from . import FRAME_BYTES, health

MAX_BACKOFF = 30
KEEP_IMAGES = 6
MAX_FRAMES = 100          # the longest GIF the server sends


def wanted_assets(value, found=None):
    """Every "asset" id mentioned anywhere in the server's document."""
    found = [] if found is None else found
    if isinstance(value, dict):
        if value.get("asset"):
            found.append(value["asset"])
        for item in value.values():
            wanted_assets(item, found)
    return found


class Http:
    """One reused connection, so we only pay the TLS handshake once."""

    def __init__(self, base_url, key, timeout):
        url = urlsplit(base_url)
        self.cls = HTTPSConnection if url.scheme == "https" else HTTPConnection
        self.host, self.prefix = url.netloc, url.path.rstrip("/")
        self.key, self.timeout, self.conn = key, timeout, None

    def request(self, method, path, body=None, extra=None):
        if self.conn is None:
            self.conn = self.cls(self.host, timeout=self.timeout)
        headers = {"Authorization": "Bearer " + self.key, "Accept-Encoding": "gzip", **(extra or {})}
        if body is not None:
            headers["Content-Type"] = "application/octet-stream"
        try:
            self.conn.request(method, self.prefix + path, body=body, headers=headers)
            response = self.conn.getresponse()
            data = response.read()
            if response.getheader("Content-Encoding") == "gzip":
                data = gzip.decompress(data)
        except Exception:
            self.close()
            raise
        if response.status != 200:
            raise IOError("HTTP %s for %s" % (response.status, path.split("?")[0]))
        return data

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None


class Link:
    def __init__(self, server_url, key):
        self.server = urlsplit(server_url).netloc
        self.poll_http = Http(server_url, key, timeout=40)
        self.send_http = Http(server_url, key, timeout=15)
        self.state = None
        self.received_at = 0.0
        self.images = {}
        self.changed = threading.Event()
        self._tag = ""
        self._frame = None
        self._frame_ready = threading.Event()

    def start(self):
        threading.Thread(target=self._poll_loop, daemon=True).start()
        threading.Thread(target=self._send_loop, daemon=True).start()

    def report(self, frame_bytes):
        """Hand over what the panel is showing, for the web preview."""
        self._frame = frame_bytes
        self._frame_ready.set()

    def poll_once(self):
        offset = time.localtime().tm_gmtoff // 60       # follows daylight saving
        doc = json.loads(self.poll_http.request(
            "GET", "/api/device/poll?tag=%s&offset=%d" % (quote(self._tag), offset),
            extra={"X-Panel-Info": json.dumps(health.snapshot(self.server), separators=(",", ":"))}))
        received = time.monotonic()
        # Download pictures before publishing the state that refers to them.
        wanted = wanted_assets(doc)
        images = dict(self.images)
        for image_id in wanted:
            if image_id not in images:
                data = self.poll_http.request("GET", "/api/device/image/" + image_id)
                if data and len(data) % FRAME_BYTES == 0 and len(data) <= MAX_FRAMES * FRAME_BYTES:
                    images[image_id] = data
        for old in [i for i in images if i not in wanted][:-KEEP_IMAGES or None]:
            del images[old]
        self.images = images
        self.state, self.received_at = doc, received
        self._tag = doc.get("tag", "")
        self.changed.set()

    def _poll_loop(self):
        backoff = 1
        while True:
            try:
                self.poll_once()
                backoff = 1
            except Exception as error:
                print("[link] %s (retry in %ss)" % (error, backoff), flush=True)
                time.sleep(backoff)
                backoff = min(MAX_BACKOFF, backoff * 2)

    def _send_loop(self):
        while True:
            self._frame_ready.wait()
            self._frame_ready.clear()
            try:
                self.send_http.request("POST", "/api/device/frame", body=self._frame)
            except Exception:
                pass                    # the preview is a nicety, never retry hard
            time.sleep(2)               # at most one upload every two seconds
