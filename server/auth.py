import hmac

from fastapi import Header, HTTPException, Request


def bearer(authorization):
    return authorization[len("Bearer "):] if authorization.startswith("Bearer ") else ""


def current_panel(request: Request, authorization: str = Header("")):
    """The panel that the caller's key belongs to."""
    panel = request.app.state.registry.find(bearer(authorization))
    if not panel:
        raise HTTPException(401, "Wrong or missing key")
    return panel


def admin(request: Request, authorization: str = Header("")):
    """Only the admin key gets past this."""
    key = request.app.state.config.admin_key
    if not key:
        raise HTTPException(403, "The admin page is off. Set ADMIN_KEY on the server.")
    if not hmac.compare_digest(bearer(authorization).encode(), key.encode()):
        raise HTTPException(401, "Wrong or missing admin key")
