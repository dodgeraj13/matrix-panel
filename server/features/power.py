"""Auto-sleep and night dimming. Neither changes your mode or your brightness
setting; they only decide what's applied while they're in force."""

from typing import Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from .. import when
from ..auth import current_panel
from ..panel import Panel
from .base import Feature

CLOCK = r"^([01]\d|2[0-3]):[0-5]\d$"


class Window(BaseModel):
    enabled: Optional[bool] = None
    start: Optional[str] = Field(None, pattern=CLOCK)
    end: Optional[str] = Field(None, pattern=CLOCK)


class SleepIn(BaseModel):
    minutes: int = Field(ge=1, le=24 * 60)


class Dimming(Window):
    brightness: Optional[int] = Field(None, ge=0, le=100)


class Daily(Feature):
    """Shared by both: a window that repeats each day and can be set aside
    until it next ends."""

    def check(self, panel, change):
        values = change.model_dump(exclude_none=True)
        merged = {**self.state(panel), **values}
        if merged["start"] == merged["end"]:
            raise HTTPException(400, "The start and end times can't be the same")
        return {**values, "set_aside_until": 0}

    def in_window(self, panel):
        state = self.state(panel)
        return state["enabled"] and when.in_daily(self.hub.week_minute(panel) % when.DAY,
                                                  state["start"], state["end"])

    def window_end(self, panel):
        ahead = when.until_daily(self.hub.week_minute(panel) % when.DAY, self.state(panel)["end"])
        return when.epoch_at(self.hub.now(), ahead)

    def in_force(self, panel):
        return self.in_window(panel) and self.hub.now() >= self.state(panel)["set_aside_until"]

    def window(self, panel):
        state = self.state(panel)
        return {k: state[k] for k in ("enabled", "start", "end")}

    def set_aside(self, panel):
        """Ignore the window for the rest of this time round."""
        if self.in_window(panel):
            self.state(panel)["set_aside_until"] = self.window_end(panel)
            panel.save(self.name)


class Sleep(Daily):
    """Turns the panel off: after a countdown, or every night."""

    name = "sleep"
    defaults = {"enabled": False, "start": "23:00", "end": "07:00", "at": None, "set_aside_until": 0}

    def timed_out(self, panel):
        at = self.state(panel)["at"]
        return at is not None and self.hub.now() >= at

    def asleep(self, panel):
        return self.timed_out(panel) or self.in_force(panel)

    def takes_over(self, panel):
        return "off" if self.asleep(panel) else None

    def wake(self, panel):
        if self.timed_out(panel):
            self.state(panel)["at"] = None
            panel.save(self.name)
        self.set_aside(panel)

    def mode_picked(self, panel):
        # Choosing something wakes a sleeping panel. A countdown still running
        # is left alone.
        if self.asleep(panel):
            self.wake(panel)

    def summary(self, panel):
        state = self.state(panel)
        asleep = self.asleep(panel)
        until = self.window_end(panel) if asleep and not self.timed_out(panel) else None
        return {**self.window(panel), "asleep": asleep, "until": until,
                "at": None if asleep else state["at"]}

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            return self.summary(panel)

        @router.post("")
        async def nightly(change: Window, panel: Panel = Depends(current_panel)):
            return await self.apply(panel, self.check(panel, change))

        @router.post("/in")
        async def countdown(request: SleepIn, panel: Panel = Depends(current_panel)):
            return await self.apply(panel, {"at": self.hub.now() + request.minutes * 60})

        @router.post("/cancel")
        async def cancel(panel: Panel = Depends(current_panel)):
            """Cancel a countdown, and wake the panel if it's asleep."""
            self.wake(panel)
            return await self.apply(panel, {"at": None})


class Dim(Daily):
    """Lower brightness during a nightly window."""

    name = "dim"
    defaults = {"enabled": False, "start": "22:00", "end": "07:00", "brightness": 10,
                "set_aside_until": 0}

    def limit(self, panel, brightness):
        return min(brightness, self.state(panel)["brightness"]) if self.in_force(panel) else brightness

    def brightness_picked(self, panel):
        # Moving the brightness slider at night wins until the night is over.
        self.set_aside(panel)

    def summary(self, panel):
        active = self.in_force(panel)
        return {**self.window(panel), "active": active,
                "until": self.window_end(panel) if active else None,
                "brightness": self.state(panel)["brightness"]}

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            return self.summary(panel)

        @router.post("")
        async def settings(change: Dimming, panel: Panel = Depends(current_panel)):
            return await self.apply(panel, self.check(panel, change))
