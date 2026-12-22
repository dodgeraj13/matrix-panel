"""Keys for outside services. What the admin page saves wins over the
environment; clearing a field there falls back to the environment again."""

FIELDS = ("spotify_id", "spotify_secret", "mapbox_token", "public_url")


def current(config, store):
    saved = store.load("server:keys")
    return {field: saved.get(field) or getattr(config, field) for field in FIELDS}


def apply(config, store, providers):
    """Hand the current keys to the providers that use them."""
    values = current(config, store)
    spotify, maps = providers.get("spotify"), providers.get("maps")
    if spotify:
        spotify.id, spotify.secret = values["spotify_id"], values["spotify_secret"]
        spotify.redirect_uri = values["public_url"].rstrip("/") + "/api/spotify/callback"
        spotify.app_tokens = {}
    if maps:
        maps.token = values["mapbox_token"]
        maps.routes.clear()


def save(config, store, providers, changes):
    saved = store.load("server:keys")
    saved.update({k: v.strip() for k, v in changes.items() if k in FIELDS and v is not None})
    store.save("server:keys", saved)
    apply(config, store, providers)


def masked(config, store):
    """Enough to recognise a key, never the whole secret."""
    values = current(config, store)
    saved = store.load("server:keys")

    def hint(field):
        value = values[field]
        return {"set": bool(value), "from_admin": bool(saved.get(field)),
                "ends": value[-4:] if len(value) > 8 else ""}

    return {"spotify_id": hint("spotify_id"), "spotify_secret": hint("spotify_secret"),
            "mapbox_token": hint("mapbox_token"), "public_url": values["public_url"],
            "spotify_redirect": values["public_url"].rstrip("/") + "/api/spotify/callback"}
