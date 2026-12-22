"""Run locally:  uvicorn server.main:create_app --factory"""

import os

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from . import api_pi, api_web, features
from .config import Config
from .hub import Hub
from .panel import Panel
from .providers.maps import Maps
from .providers.mlb import Mlb
from .providers.spotify import SpotifyClient
from .providers.stocks import Stocks
from .providers.weather import Weather
from .store import open_store

WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def create_app(config=None):
    config = config or Config()
    app = FastAPI(title="Matrix panel", docs_url=None, redoc_url=None, openapi_url=None)
    store = open_store(config)
    providers = {
        "weather": Weather(), "mlb": Mlb(), "stocks": Stocks(),
        "maps": Maps(config.mapbox_token, config.mapbox_style),
        "spotify": SpotifyClient(config.spotify_id, config.spotify_secret,
                                 config.public_url + "/api/spotify/callback"),
    }
    panels = {name: Panel(name, store) for name in config.keys.values()}
    hub = Hub(config, store, panels, providers)
    for cls in features.ALL:
        hub.add(cls(hub))
    hub.takeovers = [hub.features[name] for name in features.TAKEOVERS]

    app.state.config, app.state.panels, app.state.hub = config, panels, hub
    app.state.hold_s = api_pi.HOLD_S
    app.include_router(api_pi.router)
    app.include_router(api_web.router)
    for feature in hub.features.values():
        app.include_router(feature.router)
    app.include_router(hub.features["gallery"].guest_router)
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app
