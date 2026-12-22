"""Weather, Clock, Stocks and Map."""

import time
from typing import List, Literal, Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from ..auth import current_panel
from ..panel import Panel
from .base import Feature


class Location(BaseModel):
    name: str = Field(max_length=60)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class WeatherSettings(BaseModel):
    location: Optional[Location] = None
    units: Optional[Literal["imperial", "metric"]] = None


class Weather(Feature):
    name = screen = "weather"
    defaults = {"location": None, "units": "imperial"}

    def refresh(self, panel):
        state = self.state(panel)
        if state["location"]:
            self.hub.providers["weather"].get(state["location"], state["units"])

    def data(self, panel):
        state = self.state(panel)
        if not state["location"]:
            return {"error": "NO CITY SET"}
        cached = self.hub.providers["weather"].cached(state["location"], state["units"])
        return cached or {"error": "NO SIGNAL"}

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            return {**self.state(panel), "now": self.data(panel)}

        @router.post("")
        async def settings(change: WeatherSettings, panel: Panel = Depends(current_panel)):
            return await self.apply(panel, change.model_dump(exclude_none=True))

        @router.get("/cities")
        def cities(q: str, panel: Panel = Depends(current_panel)):
            try:
                return {"cities": self.hub.providers["weather"].search(q[:60])}
            except Exception:
                raise HTTPException(502, "City search is unavailable")


class ClockSettings(BaseModel):
    face: Literal["analog", "digital"]


class Clock(Feature):
    name = screen = "clock"
    defaults = {"face": "analog"}

    def data(self, panel):
        return {"face": self.state(panel)["face"]}

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            return self.state(panel)

        @router.post("")
        async def settings(change: ClockSettings, panel: Panel = Depends(current_panel)):
            return await self.apply(panel, change.model_dump())


class StockSettings(BaseModel):
    symbols: Optional[List[str]] = Field(None, min_length=1, max_length=10)
    cycle: Optional[int] = Field(None, ge=2, le=60)

    @field_validator("symbols")
    @classmethod
    def tidy(cls, symbols):
        if symbols is None:
            return symbols
        cleaned = [s.strip().upper() for s in symbols if s.strip()]
        if not cleaned or any(len(s) > 10 or not all(c.isalnum() or c in ".-^=" for c in s)
                              for s in cleaned):
            raise ValueError("Use ticker symbols like AAPL or BTC-USD")
        return cleaned


class Stocks(Feature):
    name = screen = "stocks"
    defaults = {"symbols": ["AAPL", "MSFT", "BTC-USD"], "cycle": 5}

    def refresh(self, panel):
        self.hub.providers["stocks"].refresh(self.state(panel)["symbols"])

    def data(self, panel):
        state = self.state(panel)
        provider = self.hub.providers["stocks"]
        return {"cycle": state["cycle"],
                "quotes": [provider.cached(s) or {"symbol": s} for s in state["symbols"]]}

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            return self.state(panel)

        @router.post("")
        async def settings(change: StockSettings, panel: Panel = Depends(current_panel)):
            return await self.apply(panel, change.model_dump(exclude_none=True))


class MapSettings(BaseModel):
    origin: Optional[str] = Field(None, max_length=120)
    destination: Optional[str] = Field(None, max_length=120)
    label: Optional[str] = Field(None, max_length=14)
    view: Optional[Literal["basic", "map", "alternate"]] = None


class Map(Feature):
    name = screen = "map"
    defaults = {"origin": "", "destination": "", "label": "", "view": "alternate"}

    def _route(self, panel):
        state = self.state(panel)
        if not state["origin"] or not state["destination"]:
            return None
        return self.hub.providers["maps"].cached(state["origin"], state["destination"])

    def _units(self, panel):
        return self.hub.features["weather"].state(panel)["units"]

    def refresh(self, panel):
        state = self.state(panel)
        if state["origin"] and state["destination"]:
            route = self.hub.providers["maps"].route(state["origin"], state["destination"])
            if "lat" in route:
                self.hub.providers["weather"].get(self._place(route), self._units(panel))

    @staticmethod
    def _place(route):
        return {"name": "destination", "lat": route["lat"], "lon": route["lon"]}

    def data(self, panel):
        state = self.state(panel)
        if not state["origin"] or not state["destination"]:
            return {"error": "SET ADDRESSES"}
        label = state["label"] or state["destination"].split(",")[0]
        route = self._route(panel)
        if not route or "error" in route:
            return {"error": (route or {}).get("error", "LOADING"), "label": label}
        weather = self.hub.providers["weather"].cached(self._place(route), self._units(panel)) or {}
        return {"label": label, "view": state["view"], "minutes": route["minutes"],
                "asset": panel.asset(route["picture"]),
                **{k: weather.get(k) for k in ("temp", "high", "low", "units")}}

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            data = self.data(panel)
            return {**self.state(panel), "minutes": data.get("minutes"), "error": data.get("error")}

        @router.post("")
        async def settings(change: MapSettings, panel: Panel = Depends(current_panel)):
            values = {k: v.strip() for k, v in change.model_dump(exclude_none=True).items()}
            return await self.apply(panel, values)
