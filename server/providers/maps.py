"""Addresses, driving routes and a 64x64 route picture.

With MAPBOX_TOKEN set this uses live traffic and your map style. Without it,
routes come from OSRM and are drawn on a plain dark background.
"""

import io
import math
import threading
import time

import requests
from PIL import Image, ImageDraw

NOMINATIM = "https://nominatim.openstreetmap.org/search"
OSRM = "https://router.project-osrm.org/route/v1/driving/"
MAPBOX_DIRECTIONS = "https://api.mapbox.com/directions/v5/mapbox/driving-traffic/"
MAPBOX_STATIC = "https://api.mapbox.com/styles/v1/"
TTL_S = 300
FREE = (30, 120, 255)
CONGESTION = {"low": (30, 200, 100), "moderate": (255, 200, 0),
              "heavy": (255, 100, 0), "severe": (220, 50, 50)}


def _speed_color(mps):
    kmh = mps * 3.6
    return (30, 200, 100) if kmh > 80 else (255, 200, 0) if kmh > 40 else (220, 50, 50)


def _fit(coords, tile=64):
    """Centre and zoom (Web Mercator, 512px world) that fit the route."""
    lons, lats = [c[0] for c in coords], [c[1] for c in coords]
    pad_lon = max((max(lons) - min(lons)) * 0.18, 0.005)
    pad_lat = max((max(lats) - min(lats)) * 0.18, 0.005)
    lon, lat = (min(lons) + max(lons)) / 2, (min(lats) + max(lats)) / 2
    zoom_lon = math.log2(tile * 360 / (512 * (max(lons) - min(lons) + 2 * pad_lon)))
    zoom_lat = math.log2(tile * 360 * math.cos(math.radians(lat))
                         / (512 * (max(lats) - min(lats) + 2 * pad_lat)))
    return lon, lat, max(1, min(14, math.floor(min(zoom_lon, zoom_lat))))


def draw_route(image, coords, colors, lon, lat, zoom):
    """Draw onto a 128x128 image (the 2x version of the 64x64 view)."""
    scale = 512 * (2 ** zoom) * 2

    def merc(d):
        return math.log(math.tan(math.pi / 4 + math.radians(d) / 2))

    points = [((x - lon) * scale / 360 + 64, -(merc(y) - merc(lat)) * scale / (2 * math.pi) + 64)
              for x, y in coords]
    d = ImageDraw.Draw(image)
    for i in range(len(points) - 1):
        d.line((points[i], points[i + 1]), fill=colors[i] if i < len(colors) else FREE, width=3)
    for (x, y), fill in ((points[0], (220, 60, 60)), (points[-1], (60, 210, 90))):
        d.ellipse((x - 7, y - 7, x + 7, y + 7), fill=(255, 255, 255))
        d.ellipse((x - 5, y - 5, x + 5, y + 5), fill=fill)


class Maps:
    def __init__(self, token="", style="", session=None):
        self.token, self.style = token, style
        self.session = session or requests.Session()
        self.places, self.routes = {}, {}
        self.lock = threading.Lock()

    def _geocode(self, address):
        if address not in self.places:
            r = self.session.get(NOMINATIM, timeout=8, headers={"User-Agent": "matrix-panel/1.0"},
                                 params={"q": address, "format": "json", "limit": 1})
            r.raise_for_status()
            hits = r.json()
            if not hits:
                raise ValueError("address not found")
            self.places[address] = (float(hits[0]["lat"]), float(hits[0]["lon"]))
        return self.places[address]

    def _directions(self, a, b):
        pair = "%.6f,%.6f;%.6f,%.6f" % (a[1], a[0], b[1], b[0])
        if self.token:
            r = self.session.get(MAPBOX_DIRECTIONS + pair, timeout=12, params={
                "geometries": "geojson", "overview": "full", "annotations": "congestion",
                "access_token": self.token})
        else:
            r = self.session.get(OSRM + pair, timeout=12, params={
                "overview": "full", "geometries": "geojson", "annotations": "speed"})
        r.raise_for_status()
        route = r.json()["routes"][0]
        notes = route["legs"][0].get("annotation", {})
        colors = ([CONGESTION.get(c, FREE) for c in notes.get("congestion", [])] if self.token
                  else [_speed_color(s) for s in notes.get("speed", [])])
        return route["duration"], route["geometry"]["coordinates"], colors

    def _picture(self, coords, colors):
        # Thin long routes so the line stays clean at this size.
        step = max(1, len(coords) // 60)
        coords, colors = coords[::step] + [coords[-1]], colors[::step]
        lon, lat, zoom = _fit(coords)
        image = None
        if self.token and self.style:
            try:
                r = self.session.get("%s%s/static/%.5f,%.5f,%d,0/64x64@2x" %
                                     (MAPBOX_STATIC, self.style, lon, lat, zoom), timeout=12,
                                     params={"attribution": "false", "logo": "false",
                                             "access_token": self.token})
                r.raise_for_status()
                image = Image.open(io.BytesIO(r.content)).convert("RGB").resize((128, 128))
            except Exception as error:
                print("[maps] background failed: %r" % type(error).__name__, flush=True)
        image = image or Image.new("RGB", (128, 128), (8, 12, 20))
        draw_route(image, coords, colors, lon, lat, zoom)
        return image.resize((64, 64), Image.LANCZOS).tobytes()

    def route(self, origin, destination):
        """{minutes, picture, lat, lon} or {error}. Cached for five minutes."""
        with self.lock:
            key = (origin, destination)
            value, due = self.routes.get(key, (None, 0))
            if time.monotonic() >= due:
                try:
                    a, b = self._geocode(origin), self._geocode(destination)
                    seconds, coords, colors = self._directions(a, b)
                    value = {"minutes": round(seconds / 60), "picture": self._picture(coords, colors),
                             "lat": b[0], "lon": b[1]}
                    due = time.monotonic() + TTL_S
                except Exception as error:
                    print("[maps] %s" % type(error).__name__, flush=True)
                    value = value or {"error": "NOT FOUND" if isinstance(error, ValueError) else "NO ROUTE"}
                    due = time.monotonic() + 60
                self.routes[key] = (value, due)
        return value

    def cached(self, origin, destination):
        return self.routes.get((origin, destination), (None, 0))[0]
