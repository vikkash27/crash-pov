"""Optional Mapillary metadata for human review. Never supplies pixels to detection."""

import json
import math
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic
from urllib.parse import quote, urlencode

import requests

_API = "https://graph.mapillary.com/images"
_VIEWER = "https://www.mapillary.com/app/"
_FIELDS = "id,geometry,computed_geometry,captured_at,compass_angle,camera_type,creator"
_RADIUS = 100
_EARTH = 6_371_009
_MAX_ROWS = 100


def _coords(lat, lng):
    lat, lng = float(lat), float(lng)
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise ValueError("Invalid coordinates")
    return lat, lng


def map_url(lat: float, lng: float) -> str:
    """Build an operator link locally. Following it discloses the location to Mapillary."""
    lat, lng = _coords(lat, lng)
    return _VIEWER + "?" + urlencode({"lat": f"{lat:.6f}", "lng": f"{lng:.6f}", "z": 18})


def _token():
    # A configured token alone does not enable outbound searches.
    if os.getenv("MAPILLARY_REVIEW") != "1":
        return ""
    value = os.getenv("MAPILLARY_TOKEN")
    if value is None:
        try:
            with Path(__file__).with_name(".env.local").open(encoding="utf-8") as lines:
                for line in lines:
                    key, _, raw = line.partition("=")
                    if key.strip() == "MAPILLARY_TOKEN":
                        value = raw.strip().strip("\"'")
                        break
        except (OSError, UnicodeError):
            return ""
    return value if value and re.fullmatch(r"[!-~]{1,4096}", value) else ""


def review_enabled() -> bool:
    """Local configuration status only. This does not validate the token remotely."""
    return bool(_token())


def _fetch(lat, lng, token):
    # One small bounding box in west, south, east, north order. The final circular
    # distance test below uses the reported camera position.
    dy = math.degrees(_RADIUS / _EARTH)
    dx = dy / max(0.001, math.cos(math.radians(lat)))
    bounds = (max(-180, lng - dx), max(-90, lat - dy), min(180, lng + dx), min(90, lat + dy))
    params = {"bbox": ",".join(f"{v:.8f}" for v in bounds), "fields": _FIELDS, "limit": _MAX_ROWS}
    start = monotonic()
    try:
        with requests.get(
            _API,
            params=params,
            headers={"Authorization": "OAuth " + token},
            timeout=(2, 3),
            allow_redirects=False,
            stream=True,
        ) as response:
            if response.status_code != 200:
                return []
            payload = bytearray()
            for chunk in response.iter_content(16384):
                payload.extend(chunk)
                if len(payload) > 512 * 1024 or monotonic() - start > 6:
                    return []
            result = json.loads(payload)
            if (
                isinstance(result, dict)
                and "error" not in result
                and isinstance(result.get("data"), list)
            ):
                return result["data"][:_MAX_ROWS]
    except (requests.RequestException, ValueError, RecursionError):
        pass  # Never copy remote diagnostics, request headers or pagination URLs into case output.
    return []


def _metres(lat, lng, other_lat, other_lng):
    dy = math.sin(math.radians(other_lat - lat) / 2)
    dx = math.sin(math.radians(other_lng - lng) / 2)
    h = dy * dy + math.cos(math.radians(lat)) * math.cos(math.radians(other_lat)) * dx * dx
    return 2 * _EARTH * math.asin(math.sqrt(min(1, h)))


def _link(row, lat, lng):
    if not isinstance(row, dict):
        return
    key = str(row.get("id", ""))
    position = row.get("geometry") or row.get("computed_geometry")
    if not re.fullmatch(r"[1-9][0-9]{0,24}", key) or not isinstance(position, dict):
        return
    coords = position.get("coordinates")
    if position.get("type") != "Point" or not isinstance(coords, list) or len(coords) < 2:
        return
    try:
        a, b = _coords(coords[1], coords[0])
        distance = _metres(lat, lng, a, b)
        if distance > _RADIUS:
            return
        captured = row.get("captured_at")
        date = (
            datetime.fromtimestamp(float(captured) / 1000, UTC).date().isoformat() if captured else ""
        )
        angle = row.get("compass_angle")
        angle = float(angle) if angle is not None else None
    except (ValueError, TypeError, OverflowError, OSError):
        return
    creator = row.get("creator")
    name = creator.get("username") if isinstance(creator, dict) else None
    if not isinstance(name, str) or not re.fullmatch(r"[\w.-]{1,100}", name) or name in (".", ".."):
        name = ""
    pano = row.get("camera_type") in ("spherical", "equirectangular")
    return {
        "id": "mly-" + key,
        "source": "Mapillary",
        "source_url": f"{_VIEWER}?pKey={key}&focus=photo",
        "credit": name or "Mapillary contributor",
        "credit_url": _VIEWER + "user/" + quote(name, safe="") if name else "",
        "license": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "lat": a,
        "lng": b,
        "distance_m": round(distance, 1),
        "heading": angle if not pano and angle is not None and 0 <= angle < 360 else None,
        "date": date,
        "is_pano": pano,
        "inference_allowed": False,
    }


def review_links(lat: float, lng: float, limit: int = 4) -> list[dict]:
    """Return up to eight Mapillary viewer links. Empty also covers unavailable service."""
    lat, lng = _coords(lat, lng)
    if limit <= 0 or not (token := _token()):
        return []
    options = [_link(row, lat, lng) for row in _fetch(lat, lng, token)]
    ordered = sorted(filter(None, options), key=lambda p: p["distance_m"])
    # Prefer recent panoramic images within each 25 m band. Separate nearby
    # candidates to avoid showing four consecutive views of the same doorstep.
    ordered.sort(key=lambda p: (-(p["distance_m"] // 25), p["is_pano"], p["date"]), reverse=True)
    picked = []
    for item in ordered:
        if any(
            item["id"] == prev["id"] or _metres(item["lat"], item["lng"], prev["lat"], prev["lng"]) < 10
            for prev in picked
        ):
            continue
        picked.append(item)
        if len(picked) >= min(limit, 8):
            break
    return picked


def iter_views(lat: float, lng: float, limit: int = 4):
    """Fail closed for the detector. No contract for automated analysis has been verified."""
    _coords(lat, lng)
    return iter(())


if __name__ == "__main__":
    # Read a public practice point interactively to keep coordinates out of shell history.
    try:
        latitude, longitude = _coords(*input("Latitude, longitude > ").split(","))
    except (ValueError, TypeError, EOFError):
        raise SystemExit("Enter latitude and longitude as two comma-separated numbers.") from None
    print("Open the location in Mapillary", map_url(latitude, longitude))
    if review_enabled():
        links = review_links(latitude, longitude)
        for item in links:
            print(item["date"] or "Undated", item["credit"], item["license"], item["source_url"])
        if not links:
            print("No links returned. Coverage or API access may be unavailable.")
    else:
        print("Metadata lookup disabled. No network request sent.")
