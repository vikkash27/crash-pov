"""Independent public US storefronts within 100 m. No app state or credentials.

Display © OpenStreetMap contributors with a link to ATTRIBUTION_URL. For data
distribution retain ODbL notices and link LICENSE_URL. Keep this source separate
from proprietary lists. See OPEN_BUSINESS.md for coverage and review limits.
"""
from math import asin, cos, radians, sin, sqrt
import re
from urllib.parse import urlsplit

import requests


ATTRIBUTION = "© OpenStreetMap contributors"
ATTRIBUTION_URL = "https://www.openstreetmap.org/copyright"
LICENSE_URL = "https://opendatacommons.org/licenses/odbl/1-0/"
_BASE = "https://services6.arcgis.com/Do88DoK2xjTUCXd1/arcgis/rest/services/OSM_NA_"
_FIELDS = ("osm_id2,name,building,addr_country,addr_housenumber,addr_street,"
           "addr_unit,addr_city,addr_state,addr_postcode,phone,website")
_AMENITIES = frozenset("""
    restaurant fast_food cafe ice_cream pub bar bakery food_court biergarten
    bank pharmacy car_rental car_wash fuel theatre cinema nightclub casino
""".split())
_EXCLUDED_SHOPS = frozenset("""
    no vacant abandoned disused closed construction proposed demolished
    house home private residential outpost vacant_shop
""".split())
_STATES = set("""
    AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN
    MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA
    WV WI WY AS GU MP PR VI
""".split())
_CAP = 80


def _point(lat, lng):
    if isinstance(lat, bool) or isinstance(lng, bool):
        raise ValueError("Invalid coordinates")
    lat, lng = float(lat), float(lng)
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise ValueError("Invalid coordinates")
    return lat, lng


def _distance(origin, target):
    lat, lng = origin
    x, y = target
    h = sin(radians(x-lat)/2)**2 + cos(radians(lat))*cos(radians(x))*sin(radians(y-lng)/2)**2
    return 12742018 * asin(sqrt(min(1., h)))


def _clean(value):
    if not isinstance(value, str) or re.search(r"[<>\x00-\x1f]", value):
        return ""
    value = value.strip()
    return "" if value.casefold() in {"unknown", "none", "n/a", "null", "no"} else value


def _website(value):
    try:
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        if (parsed.scheme in ("http", "https") and host == parsed.netloc.lower()
                and re.fullmatch(r"(?:[a-z0-9][a-z0-9-]*\.)+[a-z]{2,24}", host)
                and not re.search(r"\s|\\|@|;|\bgoogle\b|googlemaps|googleapis|goo\.gl|g\.page", value, re.I)):
            return value
    except ValueError:
        pass
    return ""


def _candidate(feature, origin, category):
    try:
        loc = feature["geometry"]
        distance = _distance(origin, _point(loc["y"], loc["x"]))
        tags = feature["attributes"]
        if distance > 100 or not isinstance(tags, dict):
            return
    except (TypeError, ValueError, KeyError, OverflowError):
        return
    osm_id = _clean(tags.get("osm_id2"))
    name = _clean(tags.get("name"))
    kind = _clean(tags.get(category)).lower()
    if not name or not re.fullmatch("[1-9][0-9]{0,18}", osm_id) or not kind:
        return
    if ((category == "shop" and kind in _EXCLUDED_SHOPS)
            or (category == "amenity" and kind not in _AMENITIES)
            or _clean(tags.get("building")).lower() in {"house", "apartments", "residential", "detached"}
            or _clean(tags.get("addr_country")).upper() not in {"", "US", "USA", "UNITED STATES"}):
        return

    number, street, unit, city, state, zipcode = (
        _clean(tags.get("addr_" + part))
        for part in ("housenumber", "street", "unit", "city", "state", "postcode"))
    postal = (re.fullmatch(r"[0-9][a-zA-Z0-9 /.-]*", number) and any(c.isalpha() for c in street)
              and any(c.isalpha() for c in city) and state.upper() in _STATES
              and re.fullmatch(r"(?!00000)[0-9]{5}(-[0-9]{4})?", zipcode))
    line = " ".join(filter(None, (number, street)))
    if unit and line:
        line += " " + (unit if re.match(r"(#|suite|ste\b|unit)", unit, re.I) else "#" + unit)
    address = ", ".join(filter(None, (line, city, " ".join(filter(None, (state, zipcode))))))
    phone = _clean(tags.get("phone"))
    if not re.fullmatch(r"(?:\+?1)?[2-9]\d{2}[2-9]\d{6}(?:(?:ext|x)\d+)?",
                        re.sub(r"[.\s()-]", "", phone), re.I):
        phone = ""
    website = _website(_clean(tags.get("website")))
    return dict(name=name, address=address, phone=phone, website=website, email="",
                source=ATTRIBUTION, source_url="https://www.openstreetmap.org/node/" + osm_id,
                complete=bool(postal and phone and website), distance=round(distance, 1),
                lat=float(loc["y"]), lng=float(loc["x"]))


def _query(origin, layer):
    lat, lng = origin
    category = "shop" if layer == "Shops" else "amenity"
    where = "name IS NOT NULL"
    if category == "amenity":
        where += " AND amenity IN (" + ",".join(f"'{t}'" for t in sorted(_AMENITIES)) + ")"
    params = dict(f="json", geometry=f"{lng:.7f},{lat:.7f}", geometryType="esriGeometryPoint",
                  inSR=4326, outSR=4326, distance=100, units="esriSRUnit_Meter",
                  spatialRel="esriSpatialRelIntersects", where=where, resultRecordCount=_CAP,
                  outFields=f"{_FIELDS},{category}", returnGeometry="true")
    response = requests.get(_BASE + layer + "/FeatureServer/0/query", params=params,
                            timeout=(2.5, 4), allow_redirects=False,
                            headers={"User-Agent": "Sightline-public-business/1.0"})
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict) or data.get("error") or not isinstance(data.get("features"), list):
        raise ValueError("Unavailable public layer")
    return [row for feature in data["features"][:_CAP] if (row := _candidate(feature, origin, category))]


def lookup(lat, lng):
    """Search shops first. Use commercial amenities as a fallback. No retries."""
    origin = _point(lat, lng)
    failure = False
    for layer in ("Shops", "Amenities"):
        try:
            rows = _query(origin, layer)
        except (requests.RequestException, ValueError):
            failure = True
            continue
        if rows:
            unique = {row["source_url"]: row for row in rows}
            return sorted(unique.values(), key=lambda r: (r["distance"], r["name"]))
    if failure:
        raise RuntimeError("Independent business search unavailable or incomplete.")
    return []
