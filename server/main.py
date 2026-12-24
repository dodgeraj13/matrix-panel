"""Run locally:  uvicorn server.main:create_app --factory"""

import os

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from . import api_admin, api_pi, api_web, features, keys, pi_bundle
from .config import Config
from .hub import Hub
from .providers.maps import Maps
from .providers.mlb import Mlb
from .providers.nfl import Nfl
from .providers.spotify import SpotifyClient
from .providers.stocks import Stocks
from .providers.weather import Weather
from .registry import Registry
from .store import open_store

WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


class FreshFiles(StaticFiles):
    """The web page's files. Browsers must ask whether theirs is still current,
    so an update shows up on the next load instead of whenever their copy ages."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


def create_app(config=None):
    config = config or Config()
    app = FastAPI(title="Matrix panel", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(GZipMiddleware, minimum_size=1000)      # pictures shrink a lot
    store = open_store(config)
    providers = {
        "weather": Weather(), "mlb": Mlb(), "nfl": Nfl(), "stocks": Stocks(),
        "maps": Maps(style=config.mapbox_style),
        "spotify": SpotifyClient("", "", ""),
    }
    keys.apply(config, store, providers)
    registry = Registry(config, store)
    hub = Hub(config, store, registry.panels, providers)
    for cls in features.ALL:
        hub.add(cls(hub))
    hub.takeovers = [hub.features[name] for name in features.TAKEOVERS]

    app.state.config, app.state.panels, app.state.hub = config, registry.panels, hub
    app.state.registry, app.state.pi_version = registry, pi_bundle.latest_version()
    app.state.hold_s = api_pi.HOLD_S
    app.include_router(api_pi.router)
    app.include_router(api_web.router)
    app.include_router(api_admin.router)
    app.include_router(api_admin.open_router)
    for feature in hub.features.values():
        app.include_router(feature.router)
    app.include_router(hub.features["gallery"].guest_router)
    app.mount("/", FreshFiles(directory=WEB_DIR, html=True), name="web")
    return app
