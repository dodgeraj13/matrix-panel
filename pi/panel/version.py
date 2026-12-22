"""A short fingerprint of the panel code, so the admin page can tell which Pis
are behind the server."""

import hashlib
import os


def code_version(folder=os.path.dirname(os.path.abspath(__file__))):
    digest = hashlib.sha1()
    for current, folders, files in os.walk(folder):
        folders[:] = sorted(f for f in folders if f != "__pycache__")
        for name in sorted(files):
            if name.endswith(".py"):
                path = os.path.join(current, name)
                digest.update(os.path.relpath(path, folder).replace(os.sep, "/").encode())
                with open(path, "rb") as f:
                    digest.update(f.read().replace(b"\r\n", b"\n"))
    return digest.hexdigest()[:8]
