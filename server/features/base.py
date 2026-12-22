from fastapi import APIRouter, HTTPException, Request

from ..panel import FRAME_BYTES


class Feature:
    """One thing the user can do. Override what you need.

    name      used for /api/<name> and for saved state
    screen    the Pi screen this feeds, if any
    defaults  starting state for a new panel
    """

    name = ""
    screen = None
    defaults = {}

    def __init__(self, hub):
        self.hub = hub
        self.router = APIRouter(prefix="/api/" + self.name)
        self.routes(self.router)

    def state(self, panel):
        return panel.state(self.name, self.defaults)

    def changed(self, panel):
        """Save and push to the panel. Call from async routes."""
        panel.save(self.name)
        panel.wake()

    async def apply(self, panel, values):
        """Store new settings, fetch anything they need, and push."""
        self.state(panel).update(values)
        panel.save(self.name)
        await self.hub.refresh(panel)
        panel.wake()
        return {"ok": True}

    def routes(self, router):
        pass

    def refresh(self, panel):
        """Fetch outside data. Blocking; only called while this is showing."""

    def data(self, panel):
        """What the Pi screen needs. No network. `now_` keys don't wake the Pi."""
        return {}

    def watch(self, panel):
        """For takeover features: blocking check made on every poll."""

    def takes_over(self, panel):
        """Return a screen name to grab the panel, else None."""
        return None

    def mode_picked(self, panel):
        """The user chose a mode by hand."""

    def forget(self, panel):
        """A panel is being removed: drop anything others hold about it."""


async def read_pixels(request: Request):
    body = await request.body()
    if len(body) != FRAME_BYTES:
        raise HTTPException(400, "A picture is %d bytes (64x64 RGB)" % FRAME_BYTES)
    return body
