"""Weather from Open-Meteo, which needs no API key."""

import threading
import time

import requests

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TTL_S = 600
RETRY_S = 60


def _clock(iso):
    """'2026-12-22T07:21' -> '7:21'"""
    hour, minute = iso.split("T")[1].split(":")[:2]
    return "%d:%s" % (int(hour) % 12 or 12, minute)


class Weather:
    def __init__(self, session=None):
        self.session = session or requests.Session()
        self.cache = {}          # (lat, lon, units) -> (data, next fetch time)
        self.lock = threading.Lock()

    def search(self, query):
        r = self.session.get(GEOCODE_URL, params={"name": query, "count": 6}, timeout=8)
        r.raise_for_status()
        return [{"name": p["name"], "lat": p["latitude"], "lon": p["longitude"],
                 "label": ", ".join(x for x in (p.get("name"), p.get("admin1"),
                                                p.get("country_code")) if x)}
                for p in r.json().get("results") or []]

    def _fetch(self, location, units):
        r = self.session.get(FORECAST_URL, params={
            "latitude": location["lat"], "longitude": location["lon"],
            "current": "temperature_2m,relative_humidity_2m,weather_code,is_day",
            "daily": "temperature_2m_max,temperature_2m_min,sunrise,sunset",
            "temperature_unit": "fahrenheit" if units == "imperial" else "celsius",
            "timezone": "auto", "forecast_days": 1,
        }, timeout=8)
        r.raise_for_status()
        body = r.json()
        now, day = body["current"], body["daily"]
        return {
            "temp": round(now["temperature_2m"]), "humidity": round(now["relative_humidity_2m"]),
            "code": now["weather_code"], "is_day": bool(now["is_day"]),
            "high": round(day["temperature_2m_max"][0]), "low": round(day["temperature_2m_min"][0]),
            "sunrise": _clock(day["sunrise"][0]), "sunset": _clock(day["sunset"][0]),
            "city": location["name"], "units": units, "updated": int(time.time()),
        }

    def get(self, location, units):
        """Current weather, fetched at most every ten minutes. Blocking."""
        if not location:
            return {"error": "NO CITY SET"}
        key = (location["lat"], location["lon"], units)
        with self.lock:
            data, due = self.cache.get(key, (None, 0))
            if time.monotonic() >= due:
                try:
                    data, due = self._fetch(location, units), time.monotonic() + TTL_S
                except Exception as error:
                    print("[weather] %r" % error, flush=True)
                    due = time.monotonic() + RETRY_S     # keep the last good reading
                self.cache[key] = (data, due)
        return data or {"error": "NO SIGNAL"}

    def cached(self, location, units):
        if not location:
            return None
        return self.cache.get((location["lat"], location["lon"], units), (None, 0))[0]
