"""Quotes and sparklines from Yahoo Finance (the same source as before)."""

import threading
import time
from urllib.parse import quote

import requests

URL = "https://query1.finance.yahoo.com/v8/finance/chart/"
HEADERS = {"User-Agent": "Mozilla/5.0"}
TTL_S = 90
POINTS = 48


def thin(values, points=POINTS):
    values = [round(v, 5) for v in values if v is not None]
    if len(values) <= points:
        return values
    step = (len(values) - 1) / (points - 1)
    return [values[int(round(i * step))] for i in range(points)]


class Stocks:
    def __init__(self, session=None):
        self.session = session or requests.Session()
        self.cache = {}            # symbol -> (quote, due)
        self.lock = threading.Lock()

    def _chart(self, symbol, interval, span):
        r = self.session.get(URL + quote(symbol), headers=HEADERS, timeout=8, params={
            "interval": interval, "range": span, "includePrePost": "false"})
        r.raise_for_status()
        result = r.json()["chart"]["result"][0]
        closes = (result.get("indicators", {}).get("quote") or [{}])[0].get("close") or []
        return result.get("meta", {}), closes

    def _fetch(self, symbol):
        meta, day = self._chart(symbol, "5m", "1d")
        price = meta["regularMarketPrice"]
        before = meta.get("chartPreviousClose") or meta.get("previousClose")
        _, week = self._chart(symbol, "1h", "5d")
        return {"symbol": symbol, "price": price,
                "pct": round((price - before) / before * 100, 2) if before else 0.0,
                "day": thin(day), "week": thin(week)}

    def refresh(self, symbols):
        """Fetch any stale symbols. Blocking."""
        with self.lock:
            for symbol in symbols:
                value, due = self.cache.get(symbol, (None, 0))
                if time.monotonic() < due:
                    continue
                try:
                    value, wait = self._fetch(symbol), TTL_S
                except Exception as error:
                    print("[stocks] %s: %r" % (symbol, error), flush=True)
                    wait = 60
                self.cache[symbol] = (value, time.monotonic() + wait)

    def cached(self, symbol):
        return self.cache.get(symbol, (None, 0))[0]
