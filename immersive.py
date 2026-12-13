"""Google viewer in a dedicated document. No server credentials in the browser."""
import os
import re
import secrets
import threading
from pathlib import Path

import street_frame

BASE = Path(__file__).resolve().parent
CSP = ("default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; "
       "script-src 'self' 'unsafe-eval' https://maps.googleapis.com https://maps.gstatic.com blob:; "
       "img-src 'self' https://tiles.openfreemap.org data: blob: https://*.googleapis.com https://*.gstatic.com https://*.google.com https://*.googleusercontent.com https://*.ggpht.com; "
       "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
       "worker-src 'self' blob:; frame-src https://*.google.com https://www.openstreetmap.org; "
       "connect-src 'self' https://tiles.openfreemap.org https://*.googleapis.com https://*.google.com https://*.gstatic.com data: blob:")


ATLAS_CSP = ("default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; "
             "worker-src 'self' blob:; connect-src 'self' https://tiles.openfreemap.org; "
             "img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'")


def browser_key():
    data = {}
    try:
        for line in (BASE / ".env.local").read_text().splitlines():
            name, _, value = line.partition("=")
            data[name.strip()] = value.strip().strip("\"'")
    except (OSError, UnicodeError):
        pass
    name = "GOOGLE_MAPS_BROWSER_KEY"
    key = os.getenv(name, data.get(name, "")).strip()
    if not re.fullmatch(r"AIza[\w-]{35}", key, flags=re.ASCII):
        return ""
    if any(value == key and field != name for cfg in (os.environ, data) for field, value in cfg.items()):
        return ""
    return key


class Viewer:
    """A separate, ephemeral pairing code for this computer's private session."""
    def __init__(self):
        self.code = secrets.token_hex(5)
        self.misses = 0
        self.lock = threading.Lock()

    def frame(self, engine, body):
        with self.lock:
            if self.misses >= 10:
                raise ValueError("Restart Sightline to unlock Street View.")
            code = body.get("code")
            if not isinstance(code, str) or not code.isascii() or not secrets.compare_digest(code, self.code):
                self.misses += 1
                raise ValueError("Use the viewer code from the terminal running Sightline.")
        case = engine.current(body.get("run_id") or "")
        data = street_frame.get(case, body.get("heading"), body.get("pitch"))
        engine.current(case.id)
        return data


def config(engine):
    case = engine.current()
    return {"id": case.id, "point": {"lat":case.lat,"lng":case.lng} if case.mode == "live" else None,
            "browser": browser_key()}
