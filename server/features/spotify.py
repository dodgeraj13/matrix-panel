"""Live Music: what's playing on the linked Spotify account."""

import secrets
import time
from typing import Literal, Optional

from fastapi import Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from ..auth import current_panel
from ..panel import Panel
from ..providers.spotify import Player
from .base import Feature


class IdleSettings(BaseModel):
    idle_brightness: Optional[int] = Field(None, ge=0, le=100)
    idle_delay: Optional[int] = Field(None, ge=0, le=3600)
    idle_show: Optional[Literal["weather", "clock", "art", "custom", "off"]] = None


class Account:
    """Gives the player read/write access to one panel's Spotify tokens."""

    def __init__(self, feature, panel):
        self.feature, self.panel = feature, panel

    @property
    def tokens(self):
        return self.feature.state(self.panel)["tokens"]

    @tokens.setter
    def tokens(self, value):
        self.feature.state(self.panel)["tokens"] = value
        self.panel.save(self.feature.name)


class Spotify(Feature):
    name = screen = "spotify"
    defaults = {"tokens": None, "idle_brightness": 20, "idle_delay": 30, "idle_show": "weather"}

    def __init__(self, hub):
        super().__init__(hub)
        self.players, self.logins = {}, {}

    @property
    def client(self):
        return self.hub.providers["spotify"]

    def player(self, panel):
        return self.players.setdefault(panel.name, Player())

    def access_token(self, panel):
        """The linked account's token if there is one, else an app-only token."""
        account = Account(self, panel)
        if account.tokens:
            fresh = self.client.refreshed(account.tokens)
            if fresh is not account.tokens:
                account.tokens = fresh
            return fresh["access_token"]
        return self.client.app_token()

    def refresh(self, panel):
        if self.client.ready:
            self.player(panel).refresh(self.client, Account(self, panel))

    def data(self, panel):
        player = self.player(panel)
        data = player.view(bool(self.state(panel)["tokens"]))
        art = player.images.get(data.pop("art"))
        data["asset"] = panel.asset(art) if art else None
        return data

    def routes(self, router):
        @router.get("")
        def status(panel: Panel = Depends(current_panel)):
            state = self.state(panel)
            return {"ready": self.client.ready, "linked": bool(state["tokens"]),
                    "music": self.data(panel),
                    **{k: state[k] for k in ("idle_brightness", "idle_delay", "idle_show")}}

        @router.post("")
        async def settings(change: IdleSettings, panel: Panel = Depends(current_panel)):
            return await self.apply(panel, change.model_dump(exclude_none=True))

        @router.post("/login")
        def login(panel: Panel = Depends(current_panel)):
            if not self.client.ready:
                raise HTTPException(503, "The server has no Spotify client id and secret")
            for old in [k for k, (_, until) in self.logins.items() if until < time.time()]:
                del self.logins[old]
            state = secrets.token_urlsafe(24)
            self.logins[state] = (panel.name, time.time() + 600)
            return {"url": self.client.authorize_url(state)}

        @router.get("/callback")
        def callback(request: Request, state: str = "", code: str = ""):
            # No key here: Spotify sends the browser. The one-time state is the proof.
            name, until = self.logins.pop(state, (None, 0))
            if not name or until < time.time() or not code:
                raise HTTPException(400, "That sign-in link has expired, start again")
            panel = self.hub.panels[name]
            try:
                Account(self, panel).tokens = self.client.exchange(code)
            except Exception as error:
                print("[spotify] sign-in failed: %r" % error, flush=True)
                raise HTTPException(502, "Spotify refused the sign-in. Check the server's client "
                                         "id, client secret and redirect address")
            self.player(panel).next_sample = 0
            return RedirectResponse("/")

        @router.post("/unlink")
        async def unlink(panel: Panel = Depends(current_panel)):
            self.state(panel)["tokens"] = None
            self.changed(panel)
            return {"ok": True}
