"""Optional state suggestion from simplified U.S. Census Bureau boundaries.

No network. See STATE_HINT.md for attribution, scale and ambiguity limits.
Never substitute the suggestion for a verified address or jurisdiction.
"""

import gzip
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

_DATA = Path(__file__).with_name("state_boundaries.json.gz")
_SHA256 = "5ebcab25d8b30138647989503ade157cc514654981fb8dc60cadd9ec05abf283"
_MARGIN_M = 1050
_METRES_PER_DEGREE = 111_195


@lru_cache(maxsize=1)
def _load(path, mtime_ns, size):
    # Cache only the pinned file. A missing, replaced or truncated asset should
    # leave the state unselected even after a previous successful lookup.
    if size != 958_102:
        return None
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != _SHA256:
        return None
    data = json.loads(gzip.decompress(raw))
    return data["scale"], data["states"]


def _classify(deltas, x, y, mx, my):
    """Return 1 for inside, 0 for outside, -1 for near any edge of this ring.

    The horizontal ray uses half-open latitude intervals to count a vertex only
    once. Compute point-to-segment distance in a local plane beside the query.
    """
    inside = False
    limit = _MARGIN_M / my
    x0, y0 = deltas[:2]
    for i in range(2, len(deltas) + 2, 2):
        if i == len(deltas):
            x1, y1 = deltas[:2]
        else:
            x1, y1 = x0 + deltas[i], y0 + deltas[i + 1]
        if (y0 > y) != (y1 > y) and x < x0 + (y-y0) * (x1-x0) / (y1-y0):
            inside = not inside
        if not ((y0 > y+limit and y1 > y+limit) or (y0 < y-limit and y1 < y-limit)):
            ax, ay = (x0-x)*mx, (y0-y)*my
            dx, dy = (x1-x0)*mx, (y1-y0)*my
            length2 = dx*dx + dy*dy
            u = min(1, max(0, -(ax*dx + ay*dy) / length2)) if length2 else 0
            if (ax+u*dx)**2 + (ay+u*dy)**2 <= _MARGIN_M**2:
                return -1
        x0, y0 = x1, y1
    return int(inside)


def suggest(lat, lng):
    """Return a two-letter state or DC hint, otherwise an empty string."""
    if isinstance(lat, bool) or isinstance(lng, bool):
        return ""
    try:
        lat, lng = float(lat), float(lng)
    except (ValueError, TypeError, OverflowError):
        return ""
    # Includes western and eastern Aleutian Islands, including positive longitudes.
    if not (18 <= lat <= 72 and -180 <= lng <= 180):
        return ""
    try:
        stat = _DATA.stat()
        data = _load(_DATA, stat.st_mtime_ns, stat.st_size)
    except (OSError, ValueError, EOFError):
        return ""
    if not data:
        return ""
    scale, states = data
    x, y = lng * scale, lat * scale
    my = _METRES_PER_DEGREE / scale
    mx = my * math.cos(math.radians(lat))
    pad_x, pad_y = _MARGIN_M / mx, _MARGIN_M / my
    match = ""
    for code, rings in states.items():
        for west, south, east, north, deltas in rings:
            if not (west-pad_x <= x <= east+pad_x and south-pad_y <= y <= north+pad_y):
                continue
            position = _classify(deltas, x, y, mx, my)
            if position < 0 or (position and match and match != code):
                return ""
            if position:
                match = code
    return match
