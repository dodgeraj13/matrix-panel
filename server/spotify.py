"""Spotify sign-in and "what is playing", with album art pre-shrunk to 64x64 so
the Pi only has to copy pixels."""

import hashlib
import io
import threading
import time
from urllib.parse import urlencode

import requests
from PIL import Image

ACCOUNTS = "https://accounts.spotify.com"
NOW_PLAYING = "https://api.spotify.com/v1/me/player/currently-playing"
SCOPES = "user-read-currently-playing user-read-playback-state"
SAMPLE_S = 3           # how often to ask Spotify while a panel is watching
SEEK_MS = 3000         # a jump bigger than this counts as a change


class SignedOut(Exception):
    pass


class SpotifyClient:
    def __init__(self, client_id, secret, redirect_uri, session=None):
        self.id, self.secret, self.redirect_uri = client_id, secret, redirect_uri
        self.session = session or requests.Session()

    @property
    def ready(self):
        return bool(self.id and self.secret)

    def authorize_url(self, state):
        return ACCOUNTS + "/authorize?" + urlencode({
            "client_id": self.id, "response_type": "code", "scope": SCOPES,
            "redirect_uri": self.redirect_uri, "state": state})

    def _token(self, data):
        r = self.session.post(ACCOUNTS + "/api/token", data=data,
                              auth=(self.id, self.secret), timeout=10)
        if r.status_code == 400 and "invalid_grant" in r.text:
            raise SignedOut()
        r.raise_for_status()
        body = r.json()
        body["expires_at"] = time.time() + body.get("expires_in", 3600) - 60
        return body

    def exchange(self, code):
        return self._token({"grant_type": "authorization_code", "code": code,
                            "redirect_uri": self.redirect_uri})

    def refreshed(self, tokens):
        """Tokens that are still valid; returns the same object if unchanged."""
        if tokens.get("expires_at", 0) > time.time():
            return tokens
        new = self._token({"grant_type": "refresh_token",
                           "refresh_token": tokens["refresh_token"]})
        new.setdefault("refresh_token", tokens["refresh_token"])
        return new

    def now_playing(self, tokens):
        r = self.session.get(NOW_PLAYING, timeout=10,
                             headers={"Authorization": "Bearer " + tokens["access_token"]})
        if r.status_code == 204:
            return None
        r.raise_for_status()
        body = r.json()
        item = body.get("item")
        if not item:
            return None
        album = item.get("album") or {}
        images = album.get("images") or item.get("images") or []
        big_enough = sorted((i for i in images if (i.get("width") or 640) >= 64),
                            key=lambda i: i.get("width") or 640)
        return {
            "track": item.get("id") or item.get("name"),
            "title": item.get("name", ""),
            "artist": ", ".join(a["name"] for a in item.get("artists", [])[:2]),
            "playing": bool(body.get("is_playing")),
            "progress_ms": body.get("progress_ms") or 0,
            "duration_ms": item.get("duration_ms") or 0,
            "art_url": big_enough[0]["url"] if big_enough else None,
        }

    def art(self, url):
        r = self.session.get(url, timeout=10)
        r.raise_for_status()
        image = Image.open(io.BytesIO(r.content)).convert("RGB")
        if image.size != (64, 64):
            image = image.resize((64, 64), Image.LANCZOS)
        return image.tobytes()


class Player:
    """The latest Spotify sample for one panel."""

    def __init__(self):
        self.lock = threading.Lock()
        self.track = None
        self.playing = False
        self.title = self.artist = ""
        self.duration_ms = self.progress_ms = 0
        self.sampled_at = 0.0
        self.next_sample = 0.0
        self.art_url = self.art_id = None
        self.images = {}             # art id -> raw bytes, newest last
        self.seq = 0                 # bumps on track change, pause or seek

    def progress(self):
        extra = (time.monotonic() - self.sampled_at) * 1000 if self.playing else 0
        return int(min(self.duration_ms, self.progress_ms + extra))

    def refresh(self, client, panel):
        """Ask Spotify if it is time to. Blocking. Errors keep the last sample."""
        with self.lock:
            tokens = panel.data.get("spotify")
            if not tokens or time.monotonic() < self.next_sample:
                return
            self.next_sample = time.monotonic() + SAMPLE_S
            try:
                fresh = client.refreshed(tokens)
                if fresh is not tokens:
                    panel.data["spotify"] = fresh
                    panel.save()
                self._take(client, client.now_playing(fresh))
            except SignedOut:
                panel.data["spotify"] = None
                panel.save()
            except Exception as error:
                response = getattr(error, "response", None)
                wait = 15
                if response is not None and response.status_code == 429:
                    wait = int(response.headers.get("Retry-After", 30))
                self.next_sample = time.monotonic() + wait
                print("[spotify] %r" % error, flush=True)

    def _take(self, client, sample):
        if sample is None:               # nothing playing: keep the last art
            if self.playing:
                self.progress_ms, self.playing = self.progress(), False
                self.seq += 1
            return
        expected = self.progress()
        if ((sample["track"], sample["playing"]) != (self.track, self.playing)
                or abs(sample["progress_ms"] - expected) > SEEK_MS):
            self.seq += 1
        if sample["art_url"] and sample["art_url"] != self.art_url:
            raw = client.art(sample["art_url"])
            self.art_url = sample["art_url"]
            self.art_id = hashlib.sha1(raw).hexdigest()[:16]
            self.images[self.art_id] = raw
            while len(self.images) > 4:
                del self.images[next(iter(self.images))]
        elif not sample["art_url"]:
            self.art_url = self.art_id = None
        for field in ("track", "playing", "title", "artist", "duration_ms", "progress_ms"):
            setattr(self, field, sample[field])
        self.sampled_at = time.monotonic()

    def view(self, linked):
        return {"linked": linked, "playing": linked and self.playing, "art": self.art_id,
                "title": self.title, "artist": self.artist, "seq": self.seq,
                "duration_ms": self.duration_ms, "progress_ms": self.progress()}
