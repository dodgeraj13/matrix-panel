"""The weekly schedule.

Rules, so it stays predictable:

* Off means off: your chosen mode shows, and nothing here touches it.
* On with no times added behaves like off, so the switch alone can't blank the panel.
* On: the slot covering this moment decides. The schedule never rewrites your
  chosen mode or any other setting.
* Picking a mode by hand holds it until the schedule's next change, then the
  schedule carries on. Nothing else (brightness, reconnects, restarts) does that.
* What shows is worked out from the clock every time, so there is no state that
  can drift out of step.
"""

import uuid
from typing import List, Literal, Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from .. import when
from ..auth import current_panel
from ..modes import MODE_NAMES, Mode
from ..panel import Panel
from .base import Feature

MAX_SLOTS = 60


class Slot(BaseModel):
    id: Optional[str] = Field(None, max_length=32)
    mode: Mode
    days: List[int] = Field(min_length=1, max_length=7)
    start: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    end: str = Field(pattern=r"^(([01]\d|2[0-3]):[0-5]\d|24:00)$")


class Plan(BaseModel):
    slots: List[Slot] = Field(max_length=MAX_SLOTS)
    outside: Literal["off", "keep"] = "off"     # what shows between slots


class Enabled(BaseModel):
    enabled: bool


def check(slots):
    """Tidy the slots, or explain in plain words why they can't be saved."""
    tidy, pieces = [], []
    for slot in slots:
        days = sorted(set(slot.days))
        if any(d < 0 or d > 6 for d in days):
            raise HTTPException(400, "Days run from 0 (Monday) to 6 (Sunday)")
        mine = when.slot_intervals(slot.start, slot.end, days)
        if not mine:
            raise HTTPException(400, "A slot can't start and end at the same time")
        for other, theirs in zip(tidy, pieces):
            for a, b in mine:
                for c, d in theirs:
                    if a < d and c < b:
                        raise HTTPException(400, "That overlaps %s %s-%s on %s" % (
                            MODE_NAMES[other["mode"]], other["start"], other["end"],
                            when.DAY_NAMES[max(a, c) // when.DAY]))
        tidy.append({"id": slot.id or uuid.uuid4().hex[:10], "mode": slot.mode, "days": days,
                     "start": slot.start, "end": slot.end})
        pieces.append(mine)
    return sorted(tidy, key=lambda s: (s["days"][0], s["start"]))


def slot_at(slots, minute):
    for slot in slots:
        for a, b in when.slot_intervals(slot["start"], slot["end"], slot["days"]):
            if a <= minute < b:
                return slot
    return None


def next_change(slots, minute):
    """Minutes until a different slot (or a gap) takes over, or None if never."""
    edges = {edge % when.WEEK for s in slots
             for piece in when.slot_intervals(s["start"], s["end"], s["days"]) for edge in piece}
    now = slot_at(slots, minute)
    for ahead in sorted((edge - minute) % when.WEEK or when.WEEK for edge in edges):
        if slot_at(slots, (minute + ahead) % when.WEEK) is not now:
            return ahead
    return None


class Schedule(Feature):
    name = "schedule"
    defaults = {"enabled": False, "slots": [], "outside": "off", "hold": None}

    def _scheduled(self, panel, slot):
        if slot:
            return slot["mode"]
        return "off" if self.state(panel)["outside"] == "off" else panel.settings["mode"]

    def held(self, panel):
        hold = self.state(panel)["hold"]
        return bool(hold) and (hold["until"] is None or self.hub.now() < hold["until"])

    def current(self, panel):
        """The mode to show when nothing more urgent has taken the panel."""
        state = self.state(panel)
        if not state["enabled"] or not state["slots"] or self.held(panel):
            return panel.settings["mode"]
        return self._scheduled(panel, slot_at(state["slots"], self.hub.week_minute(panel)))

    def mode_picked(self, panel):
        state = self.state(panel)
        if not state["enabled"] or not state["slots"]:
            return
        ahead = next_change(state["slots"], self.hub.week_minute(panel))
        state["hold"] = {"until": None if ahead is None else when.epoch_at(self.hub.now(), ahead)}
        panel.save(self.name)

    def summary(self, panel):
        """One line's worth of facts for the web page."""
        state = self.state(panel)
        if not state["enabled"]:
            return {"enabled": False}
        minute = self.hub.week_minute(panel)
        slots = state["slots"]
        held = self.held(panel)
        ahead = next_change(slots, minute)
        if held:
            until = state["hold"]["until"]
            # What takes over when the hold ends.
            after = None if until is None else slot_at(
                slots, when.local_week_minute(until, self.hub.utc_offset(panel)))
        else:
            until = None if ahead is None else when.epoch_at(self.hub.now(), ahead)
            after = None if ahead is None else slot_at(slots, (minute + ahead) % when.WEEK)
        return {"enabled": True, "held": held, "mode": self.current(panel), "until": until,
                "next": None if until is None else self._scheduled(panel, after),
                "in_slot": slot_at(slots, minute) is not None, "empty": not slots}

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            state = self.state(panel)
            return {"enabled": state["enabled"], "slots": state["slots"], "outside": state["outside"],
                    "summary": self.summary(panel)}

        @router.post("/enabled")
        async def toggle(change: Enabled, panel: Panel = Depends(current_panel)):
            # Deliberately separate from saving slots: nothing can block the switch.
            return await self.apply(panel, {"enabled": change.enabled, "hold": None})

        @router.put("")
        async def save(plan: Plan, panel: Panel = Depends(current_panel)):
            slots = check(plan.slots)
            return await self.apply(panel, {"slots": slots, "outside": plan.outside, "hold": None})

        @router.post("/resume")
        async def resume(panel: Panel = Depends(current_panel)):
            return await self.apply(panel, {"hold": None})
