"""On-demand Street View Static display only.

The caller must authenticate the viewer, require an explicit action, serve
image/jpeg with Cache-Control: no-store, and display the whole original image
with attribution. Never put the result in case media, reports or model inputs.
https://developers.google.com/maps/documentation/streetview/policies
"""

import http.client
import io
import time
from urllib.parse import urlencode

from PIL import Image

import street_availability

_SIZE = (640, 400)
_MAX_BYTES = 2 * 1024 * 1024
_LIMIT = 8
_ERROR = "Street View image unavailable. Check coverage and access."


def _location(case):
    if case.mode != "live" or case.cancel.is_set() or case.engine.active is not case:
        raise ValueError("Choose a current live case.")
    lat, lng = case.lat, case.lng
    if (
        type(lat) not in (float, int)
        or type(lng) not in (float, int)
        or not (-90 <= lat <= 90 and -180 <= lng <= 180)
    ):
        raise ValueError("Invalid case location.")
    return f"{lat:.7f},{lng:.7f}"


def _fetch(params):
    # One fixed TLS connection. No redirects, retries, query logs or HTTP cache.
    conn = http.client.HTTPSConnection("maps.googleapis.com", timeout=7)
    try:
        conn.set_debuglevel(0)
        conn.request(
            "GET",
            "/maps/api/streetview?" + urlencode(params),
            headers={"Accept": "image/jpeg", "Cache-Control": "no-store"},
        )
        response = conn.getresponse()
        if (
            response.status != 200
            or response.headers.get_content_type() != "image/jpeg"
        ):
            raise ValueError
        if int(response.headers.get("Content-Length", "0")) > _MAX_BYTES:
            raise ValueError
        deadline = time.monotonic() + 8
        body = bytearray()
        while time.monotonic() < deadline:
            chunk = response.read1(65536)
            if not chunk:
                break
            if len(body) + len(chunk) > _MAX_BYTES:
                raise ValueError
            body.extend(chunk)
        else:
            raise ValueError
    finally:
        conn.close()

    if not body.startswith(b"\xff\xd8") or not body.endswith(b"\xff\xd9"):
        raise ValueError
    with Image.open(io.BytesIO(body), formats=("JPEG",)) as image:
        if image.size != _SIZE:
            raise ValueError
        image.load()
    return bytes(body)


def get(case, heading, pitch):
    """Return one fresh, unmodified JPEG for a deliberate viewer request."""
    if type(heading) is not int or heading not in range(0, 360, 45):
        raise ValueError("Choose one of the eight compass directions.")
    if type(pitch) is not int or pitch not in (-10, 0, 10, 20):
        raise ValueError("Choose a supported viewing angle.")

    with case.lock:
        location = _location(case)
        if getattr(case, "_street_busy", False):
            raise ValueError("A Street View request is already in progress.")
        count = getattr(case, "_street_requests", 0)
        if count >= _LIMIT:
            raise ValueError("This case has reached its eight Street View requests.")
        key = street_availability._key()
        if not key:
            raise ValueError("Street View is not configured.")
        # Charge the attempt before dispatch, even if Google fails or times out.
        if _location(case) != location:
            raise ValueError("The case changed.")
        case._street_requests = count + 1
        case._street_busy = True

    try:
        try:
            raw = _fetch(
                {
                    "location": location,
                    "heading": heading,
                    "pitch": pitch,
                    "size": f"{_SIZE[0]}x{_SIZE[1]}",
                    "source": "outdoor",
                    "radius": 50,
                    "fov": 90,
                    "return_error_code": "true",
                    "key": key,
                }
            )
        except (
            OSError,
            http.client.HTTPException,
            ValueError,
            SyntaxError,
            Image.DecompressionBombError,
        ):
            raise ValueError(_ERROR) from None
        with case.lock:
            if _location(case) != location:
                raise ValueError("The case changed.")
            return raw
    finally:
        with case.lock:
            case._street_busy = False
