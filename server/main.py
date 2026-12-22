"""Run locally:  uvicorn server.main:create_app --factory"""

import os

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from . import api_pi, api_web
from .config import Config
from .panel import Panel
from .spotify import SpotifyClient
from .store import open_store
from .weather import Weather

WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def create_app(config=None):
    config = config or Config()
    app = FastAPI(title="Matrix panel", docs_url=None, redoc_url=None, openapi_url=None)
    store = open_store(config)
    app.state.config = config
    app.state.panels = {name: Panel(name, store) for name in config.keys.values()}
    app.state.weather = Weather()
    app.state.spotify = SpotifyClient(config.spotify_id, config.spotify_secret,
                                      config.public_url + "/api/spotify/callback")
    app.state.logins = {}
    app.state.hold_s = api_pi.HOLD_S
    app.include_router(api_pi.router)
    app.include_router(api_web.router)
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app
