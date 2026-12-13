"""Supplementary Wikimedia Commons street photos for human review.

Selection uses uploader metadata. A GPS tag locates the photographer, not
necessarily the subject. Check the photo, age and premises independently.
Keep the credit, source and licence with each image and label any derivatives.
"""
from datetime import date, datetime
from hashlib import sha1
from html import unescape
from io import BytesIO
from math import asin, cos, radians, sin, sqrt
import re
from time import monotonic
from urllib.parse import urlsplit

from PIL import Image, ImageOps, ImageStat
import requests

_API = "https://commons.wikimedia.org/w/api.php"
_AGENT = f"Sightline/1.0 (https://github.com/vikkash27/crash-pov) requests/{requests.__version__}"
_MAX_BYTES = 16 * 1024**2
_FIELDS = ("GPSLatitude", "GPSLongitude", "DateTimeOriginal", "Artist", "Attribution",
           "Restrictions", "LicenseShortName", "LicenseUrl", "ImageDescription", "Categories")
_ENTRANCE = re.compile(r"\b(?:store ?fronts?|shop ?fronts?|fa[cç]ades?|exteriors?|entrances?|"
                       r"(?:main|front|side|rear) entr(?:y|ies)|entryways?|doorways?|front doors?|"
                       r"building fronts?|marquees?)\b", re.I)
# A venue name ending in "Entry" and a verb in a hyphenated event title
# are weak signals. Require a separate buildings/entrance cue in those cases.
_BUILDING = re.compile(r"\b(?:(?<!\w-)(?:buildings?|schools?)(?!-\w)|apartments?|houses?|"
                       r"hotels?|motels?|theat(?:er|re)s?|church(?:es)?|temples?|synagogues?|"
                       r"mosques?|stores?|shops?|"
                       r"banks?|restaurants?|gas stations?|streetscapes?|street views?)\b", re.I)
_DETAIL = re.compile(r"\b(?:(?:doorsteps?|threshold|floor|pavement|sidewalk) (?:mosaics?|art|tiles?|"
                     r"patterns?|lettering)|(?:mosaics?|tiles?) (?:on (?:the )?)?(?:floor|doorstep)s?|"
                     r"(?:close[ -]?up|detail) of (?:the |a |an )?(?:menus?|posters?|door ?knobs?|"
                     r"door ?handles?|nameplates?|flooring|tiles?|mosaics?|logos?))\b", re.I)
_EVENT = re.compile(r"\b(?:meetings?(?! (?:houses?|halls?)\b)|seminars?|webinars?|"
                    r"panel discussions?|press conferences?|"
                    r"award ceremonies|reunions?|group (?:photos?|pictures?)|attendees|"
                    r"live (?:at|on)|performing (?:at|in)|onstage|backstage)\b", re.I)
_EXCLUDE = re.compile(r"\b(?:aerial|drone|skyline[s]?|satellite|interiors?|indoor[s]?|inside|"
                      r"lobby|ceiling[s]?|auditorium|nave|subway|trains?|buses|portraits?|"
                      r"concert[s]?|parade[s]?|protest[s]?|performances?|on stage|statues?|"
                      r"sculptures?|plaques?|maps?|drawings?|renderings?|panorama[s]?|"
                      r"equirectangular|at night|demolished|illustrations?|postcards?|"
                      r"photo credit|please credit|credit line|link back|please link)\b", re.I)


def _plain(value):
    return " ".join(re.sub(r"<[^>]*>", " ", unescape(value)).split())


def _capture_date(value):
    # Never substitute the upload date for the date taken.
    match = re.match(r"(?:Taken on )?(\d{4}-\d\d-\d\d|\d{1,2} [A-Za-z]+ \d{4})(?=\b|T)", value)
    if match:
        day = match[1]
        return datetime.strptime(day, "%Y-%m-%d" if "-" in day else "%d %B %Y").date()


def _license(name, url):
    # Accept only matched, unported CC declarations, using canonical HTTPS links.
    match = re.fullmatch(r"CC BY(-SA)? (1\.0|2\.0|2\.5|3\.0|4\.0)", name)
    if match:
        path = f"/licenses/by{'-sa' if match[1] else ''}/{match[2]}"
    elif name == "CC0":
        path = "/publicdomain/zero/1.0"
    else:
        return
    if re.fullmatch(r"https?://creativecommons\.org" + re.escape(path) + r"(?:/deed\.en)?/?", url):
        return f"https://creativecommons.org{path}/"


def _distance(a, b, c, d):
    h = sin(radians(c-a)/2)**2 + cos(radians(a))*cos(radians(c))*sin(radians(d-b)/2)**2
    return 12742018 * asin(sqrt(min(1., h)))


def _valid_size(w, h):
    return min(w, h) >= 800 and max(w, h) <= 2.2 * min(w, h) and w * h <= 20_000_000


def _candidate(page, lat, lng):
    try:
        info = page["imageinfo"][0]
        pid = int(page["pageid"])
        url = urlsplit(info["url"])
        if (page["ns"] != 6 or pid <= 0 or info["mime"] != "image/jpeg"
                or url.scheme != "https" or url.netloc != "upload.wikimedia.org"
                or not url.path.startswith("/wikipedia/commons/")
                or not re.fullmatch("[0-9a-f]{40}", info["sha1"])
                or not _valid_size(info["width"], info["height"])
                or not 0 < info["size"] <= _MAX_BYTES):
            return
        meta = {k: _plain(v["value"]) for k, v in info["extmetadata"].items()
                if k in _FIELDS}
        a, b = float(meta["GPSLatitude"]), float(meta["GPSLongitude"])
        if not (-90 <= a <= 90 and -180 <= b <= 180):
            return
        distance = _distance(lat, lng, a, b)
        taken = _capture_date(meta["DateTimeOriginal"])
        today = date.today()
        if distance > 100 or not taken or not 0 <= (today - taken).days <= 15 * 365.25:
            return
        license_url = _license(meta["LicenseShortName"], meta["LicenseUrl"])
        author = meta.get("Attribution") or meta.get("Artist")
        if not license_url or not author or meta.get("Restrictions"):
            return
        title = _plain(page["title"].removeprefix("File:"))
        description = meta.get("ImageDescription", "").split("Camera location")[0].strip()
        subject = f"{title} {description} {meta.get('Categories', '')}".replace("_", " ")
        entrance = bool(_ENTRANCE.search(subject))
        if (_EXCLUDE.search(subject) or _DETAIL.search(subject)
                or (_EVENT.search(subject) and not entrance)
                or not (entrance or _BUILDING.search(subject))):
            return
        score = 40 * entrance - distance / 5 - (today - taken).days / 180
        if _BUILDING.search(f"{title} {description}"):
            score += 5
        record = dict(id=f"commons-{pid}", source="Wikimedia Commons",
                      source_url=f"https://commons.wikimedia.org/?curid={pid}",
                      credit=f"{author} · {title}", license=meta["LicenseShortName"],
                      license_url=license_url, date=taken.isoformat(), lat=a, lng=b,
                      heading=None, description=description[:400] or title, modification="")
        return score, info, record
    except (KeyError, IndexError, TypeError, ValueError, AttributeError, OverflowError):
        return


def _download(session, info, record, deadline):
    with session.get(info["url"], stream=True, timeout=(3, 6), allow_redirects=False) as r:
        if r.status_code in (401, 403, 429, 503):
            r.raise_for_status()
        if r.status_code != 200:
            return
        data = bytearray()
        for block in r.iter_content(65536):
            data.extend(block)
            if len(data) > info["size"] or monotonic() > deadline:
                return
    # A replacement between metadata lookup and download may have a different licence.
    if len(data) != info["size"] or sha1(data).hexdigest() != info["sha1"]:
        return
    try:
        with Image.open(BytesIO(data), formats=("JPEG",)) as im:
            if not _valid_size(*im.size):
                return
            if im.getexif().get(274, 1) != 1:
                ImageOps.exif_transpose(im, in_place=True)
                record["modification"] = "Applied EXIF orientation"
            if im.size != (info["width"], info["height"]):
                return
            if ImageStat.Stat(im.resize((96, 64)).convert("L")).stddev[0] < 13:
                return
            return im.convert("RGB")
    except (OSError, TypeError, ValueError, SyntaxError, Image.DecompressionBombError):
        return


def iter_views(lat: float, lng: float, limit: int = 4):
    """Yield geotagged exterior candidates within 100 m, or none on an API failure."""
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise ValueError("Invalid coordinates")
    remaining = min(8, int(limit))
    if remaining <= 0:
        return
    params = dict(action="query", generator="geosearch", ggsnamespace=6, ggslimit=50,
                  ggscoord=f"{lat:.7f}|{lng:.7f}", ggsradius=100, prop="imageinfo",
                  iiprop="url|size|mime|sha1|extmetadata", iiextmetadatafilter="|".join(_FIELDS),
                  iiextmetadatalanguage="en", format="json", formatversion=2)
    deadline = monotonic() + 30
    try:
        with requests.Session() as session:
            session.headers.update({"User-Agent": _AGENT})
            response = session.get(_API, params=params, timeout=(3, 7), allow_redirects=False)
            if response.status_code != 200:
                return
            pages = response.json()["query"]["pages"]
            candidates = [c for p in pages if (c := _candidate(p, lat, lng))]
            seen = set()
            for _, info, record in sorted(candidates, key=lambda c: -c[0]):
                if remaining <= 0 or monotonic() >= deadline or len(seen) >= 10:
                    break
                if info["sha1"] in seen:
                    continue
                seen.add(info["sha1"])
                image = _download(session, info, record, deadline)
                if image is not None:
                    yield dict(record, image=image)
                    remaining -= 1
    except (requests.RequestException, TypeError, ValueError, KeyError):
        return
