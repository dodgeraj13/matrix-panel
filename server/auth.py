import hmac

from fastapi import Header, HTTPException, Request


def current_panel(request: Request, authorization: str = Header("")):
    """The panel that the caller's key belongs to."""
    offered = authorization[len("Bearer "):] if authorization.startswith("Bearer ") else ""
    for key, name in request.app.state.config.keys.items():
        if hmac.compare_digest(offered.encode(), key.encode()):
            return request.app.state.panels[name]
    raise HTTPException(401, "Wrong or missing key")
