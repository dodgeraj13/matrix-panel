"""The General section: Text, Timer, Stopwatch and Screensaver."""

import time
from typing import List, Literal, Optional

from fastapi import Depends
from pydantic import BaseModel, Field

from ..auth import current_panel
from ..panel import Panel
from .base import Feature

ALERT_S = 120         # how long a finished timer holds the panel


class TextSettings(BaseModel):
    text: Optional[str] = Field(None, max_length=300)
    color: Optional[str] = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    size: Optional[int] = Field(None, ge=1, le=3)
    scroll: Optional[bool] = None
    speed: Optional[int] = Field(None, ge=1, le=10)


class Text(Feature):
    name = screen = "text"
    defaults = {"text": "HELLO", "color": "#ffffff", "size": 2, "scroll": False, "speed": 4}

    def data(self, panel):
        return dict(self.state(panel))

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            return self.state(panel)

        @router.post("")
        async def settings(change: TextSettings, panel: Panel = Depends(current_panel)):
            return await self.apply(panel, change.model_dump(exclude_none=True))


class Start(BaseModel):
    seconds: int = Field(ge=1, le=99 * 3600)


class Timer(Feature):
    name = screen = "timer"
    defaults = {"end": 0, "duration": 0, "seen": True}

    def data(self, panel):
        state = self.state(panel)
        return {"end": state["end"], "duration": state["duration"],
                "now_remaining": max(0, round(state["end"] - time.time(), 1)) if state["end"] else 0}

    def takes_over(self, panel):
        state = self.state(panel)
        finished = state["end"] and not state["seen"] and 0 <= time.time() - state["end"] < ALERT_S
        return "timer" if finished else None

    def mode_picked(self, panel):
        state = self.state(panel)
        if state["end"] and time.time() >= state["end"] and not state["seen"]:
            state["seen"] = True
            panel.save(self.name)

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            return self.data(panel)

        @router.post("/start")
        async def start(request: Start, panel: Panel = Depends(current_panel)):
            panel.settings["mode"] = "timer"
            panel.save("panel")
            return await self.apply(panel, {"end": time.time() + request.seconds,
                                            "duration": request.seconds, "seen": False})

        @router.post("/stop")
        async def stop(panel: Panel = Depends(current_panel)):
            return await self.apply(panel, {"end": 0, "duration": 0, "seen": True})


class Stopwatch(Feature):
    name = screen = "stopwatch"
    defaults = {"started": None, "banked": 0}

    def data(self, panel):
        state = self.state(panel)
        running = state["started"] is not None
        elapsed = state["banked"] + (time.time() - state["started"] if running else 0)
        return {"running": running, "started": state["started"], "banked": state["banked"],
                "now_elapsed": round(elapsed, 1)}

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            return self.data(panel)

        @router.post("/{action}")
        async def act(action: Literal["start", "pause", "reset"], panel: Panel = Depends(current_panel)):
            state = self.state(panel)
            if action == "start":
                values = {"started": state["started"] or time.time()}
                panel.settings["mode"] = "stopwatch"
                panel.save("panel")
            elif action == "pause":
                values = {"started": None, "banked": self.data(panel)["now_elapsed"]}
            else:
                values = {"started": None, "banked": 0}
            return await self.apply(panel, values)


class SaverSettings(BaseModel):
    animations: Optional[List[Literal["rain", "fire", "plasma"]]] = Field(None, min_length=1)
    cycle: Optional[int] = Field(None, ge=5, le=600)
    fade: Optional[float] = Field(None, ge=0, le=5)


class Screensaver(Feature):
    name = screen = "screensaver"
    defaults = {"animations": ["rain", "fire", "plasma"], "cycle": 25, "fade": 2.0}

    def data(self, panel):
        return dict(self.state(panel))

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            return self.state(panel)

        @router.post("")
        async def settings(change: SaverSettings, panel: Panel = Depends(current_panel)):
            return await self.apply(panel, change.model_dump(exclude_none=True))
