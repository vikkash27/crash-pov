"""Public street photos for manual review. GPS describes the photographer only."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor, TimeoutError, wait
from dataclasses import dataclass
from datetime import date
from io import BytesIO
from math import asin, atan2, cos, degrees, hypot, pi, radians, sin, sqrt, tan
from threading import Event, Semaphore
from time import monotonic
from urllib.parse import urlparse

import requests
from PIL import Image, ImageOps, ImageStat

_API = "https://api.kartaview.org/2.0/photo/"
_LICENSE = "https://creativecommons.org/licenses/by-sa/4.0/"
# One decoded 13k panorama alone can occupy over 320 MiB. Queue compressed bytes.
_DECODE = Semaphore(1)


class KartaViewUnavailable(RuntimeError):
    """A provider failure left this search without any views."""


def _distance(a, b, c, d):
    h = sin(radians(c - a) / 2) ** 2 + cos(radians(a)) * cos(radians(c)) * sin(radians(d - b) / 2) ** 2
    return 12742018 * asin(sqrt(min(1.0, h)))


@dataclass(frozen=True)
class _Photo:
    id: str
    seq: str
    index: int
    url: str
    creator: str
    date: str
    lat: float
    lng: float
    heading: float | None
    sphere: bool
    distance: float
    source: str = "KartaView"
    daylight: float = 0.0
    resolution: float = 0.0


def _photo(row, lat, lng, creator=""):
    try:
        if row["visibility"] != "public" or row["status"] != "active":
            return
        if row["projection"] not in ("PLANE", "SPHERE"):
            return
        a, b = float(row["lat"]), float(row["lng"])
        if not (-90 <= a <= 90 and -180 <= b <= 180):
            return
        dist = _distance(lat, lng, a, b)
        if dist > 100 or not row.get("imageProcUrl"):
            return
        angle = float(row["heading"]) if row.get("heading") not in ("", None) else None
        username = (row.get("user") or {}).get("username") or creator
        if not isinstance(username, str) or not isinstance(row["imageProcUrl"], str):
            return
        try:
            taken = date.fromisoformat((row.get("shotDate") or "")[:10]).isoformat()
        except (ValueError, TypeError):
            taken = ""
        # Approximate local solar time from longitude. Capture clocks may be
        # wrong, so this is only a preference, never a reason to drop a view.
        try:
            hour = (int(row["shotDate"][11:13]) + int(row["shotDate"][14:16]) / 60 + b / 15) % 24
            daylight = 4 if 8 <= hour <= 16 else (-10 if hour < 6 or hour > 18 else 0)
        except (KeyError, TypeError, ValueError, IndexError):
            daylight = 0
        try:
            resolution = max(0, min(5, (int(row["width"]) - 1600) / 300))
        except (KeyError, TypeError, ValueError, OverflowError):
            resolution = 0
        return _Photo(
            str(int(row["id"])),
            str(int(row["sequenceId"])),
            int(row["sequenceIndex"]),
            row["imageProcUrl"],
            username,
            taken,
            a,
            b,
            angle if angle is not None and 0 <= angle < 360 else None,
            row["projection"] == "SPHERE",
            dist,
            daylight=daylight,
            resolution=resolution,
        )
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return


def _metadata(*, attempts=2, metadata_failed=None, **params):
    for attempt in range(attempts):
        try:
            r = requests.get(_API, params=params, timeout=(3, 5))
            if r.status_code >= 500 and not attempt:
                continue
            r.raise_for_status()
            body = r.json()
            rows = body["result"]["data"]
            if int(body["status"]["apiCode"]) == 600 and isinstance(rows, list):
                return rows
            break
        except requests.HTTPError:
            break
        except (requests.RequestException, KeyError, TypeError, ValueError, OverflowError):
            continue
    if metadata_failed is not None:
        metadata_failed.set()
    return []


def _local_photos(lat, lng, metadata_failed=None):
    # The radial query can collapse a whole drive into one result. A tight
    # bounding box returns individual positions, independent of sequence pages.
    dy = degrees(100 / 6_371_009)
    dx = dy / max(0.001, cos(radians(lat)))
    rows = _metadata(
        metadata_failed=metadata_failed,
        nwLat=min(90, lat + dy),
        nwLng=max(-180, lng - dx),
        seLat=max(-90, lat - dy),
        seLng=min(180, lng + dx),
        itemsPerPage=150,
        orderBy="id",
        orderDirection="desc",
        join="user",
        attempts=1,
    )
    photos = {p.id: p for row in rows if (p := _photo(row, lat, lng))}
    if not photos or len(rows) >= 150:
        # A dense first page can be dominated by a single route. Also try the
        # radius search if the box was empty or unavailable.
        routes = _metadata(
            metadata_failed=metadata_failed,
            lat=lat,
            lng=lng,
            radius=100,
            itemsPerPage=30,
            orderBy="id",
            orderDirection="desc",
            join="user",
            attempts=1,
        )
        photos.update({p.id: p for row in routes if (p := _photo(row, lat, lng))})
    return photos


def _adjacent(seed, lat, lng, metadata_failed=None):
    # Page boundaries are approximate: deleted photos leave holes in sequenceIndex.
    # Pick a page size that puts our target as close to the middle as possible.
    size = min((60, 80, 100, 120, 150), key=lambda n: abs(seed.index % n - n / 2))
    rows = _metadata(
        metadata_failed=metadata_failed, sequenceId=seed.seq, page=1 + seed.index // size, itemsPerPage=size
    )
    return [p for row in rows if (p := _photo(row, lat, lng, seed.creator)) and p.seq == seed.seq]


def _download(photo):
    try:
        url = urlparse(photo.url)
        if url.scheme != "https" or url.hostname != "cdn.kartaview.org":
            return
        with requests.get(photo.url, timeout=(3, 8), stream=True, allow_redirects=False) as r:
            if r.status_code != 200:
                return
            data, started = bytearray(), monotonic()
            for chunk in r.iter_content(65536):
                data.extend(chunk)
                if len(data) > 24 * 1024**2 or monotonic() - started > 15:
                    return
            return data
    except (requests.RequestException, ValueError, TypeError):
        return


def _perspective(image, side):
    """80° rectilinear view, looking up 6°. PIL mesh maps pinhole rays to a sphere."""
    w, h = image.size
    width = min(3072, int(w * 80 / 360))
    height = round(width * 0.6)
    f = width / (2 * tan(radians(40)))
    pitch = radians(6)
    c, s = cos(pitch), sin(pitch)

    def ray(x, y):
        right, up = (x - width / 2) / f, (height / 2 - y) / f
        forward, vertical = c - s * up, s + c * up
        return (
            w * (0.5 + side / 4 + atan2(right, forward) / (2 * pi)),
            h * (0.5 - atan2(vertical, hypot(right, forward)) / pi),
        )

    mesh = []
    step = max(8, width // 100)
    for y in range(0, height, step):
        for x in range(0, width, step):
            a, b = min(x + step, width), min(y + step, height)
            mesh.append(((x, y, a, b), ray(x, y) + ray(x, b) + ray(a, b) + ray(a, y)))
    return image.transform((width, height), Image.Transform.MESH, mesh, Image.Resampling.BILINEAR)


def _usable(im):
    gray = ImageOps.grayscale(im.resize((96, 64)))
    # Reject nearly blank frames and failed captures; a reviewer judges sharpness.
    low, high = gray.getextrema()
    return high - low > 55 and ImageStat.Stat(gray).stddev[0] >= 13


def _inverted(im):
    # Some old dashcams store upright EXIF even with the dashboard at the top.
    # Only rotate if a broad dark rim and a much brighter lower sky coincide.
    thumb = ImageOps.grayscale(im.resize((80, 60)))
    rim = ImageStat.Stat(thumb.crop((0, 0, 80, 6)))
    lower = ImageStat.Stat(thumb.crop((0, 50, 80, 60))).mean[0]
    return rim.mean[0] < 55 and rim.stddev[0] < 46 and lower > 100 and lower > 1.8 * rim.mean[0]


def _views(photo, data):
    if not data:
        return []
    result = []
    try:
        with _DECODE, Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as im:
            if im.width * im.height > 89_000_000 or im.width < 800 or im.height < 480:
                return []
            if photo.sphere:
                if abs(im.width / im.height - 2) > 0.08 or im.width < 3600:
                    return []
                frames = [
                    (_perspective(im, side), label, f"Perspective from panorama ({label})")
                    for side, label in ((-1, "left"), (1, "right"))
                ]
            else:
                original_size = im.size
                if im.width * im.height > 24_000_000:
                    im.draft("RGB", (3000, 1800))
                changes = ["Reduced resolution"] if im.size != original_size else []
                if im.getexif().get(274, 1) != 1:
                    changes.append("EXIF orientation applied")
                frame = ImageOps.exif_transpose(im)
                if im.getexif().get(274, 1) == 1 and _inverted(frame):
                    frame = frame.transpose(Image.Transpose.ROTATE_180)
                    changes.append("Rotated 180°")
                frames = [(frame, "front", ", ".join(changes))]
        for image, label, change in frames:
            if not _usable(image):
                continue
            credit = "© Grab and KartaView Contributors"
            if photo.creator:
                credit += " · " + photo.creator
            result.append(
                {
                    "image": image if image.mode == "RGB" else image.convert("RGB"),
                    "id": f"kv-{photo.id}-{label}",
                    "source": photo.source,
                    "source_url": f"https://kartaview.org/details/{photo.seq}/{photo.index}/track-info",
                    "credit": credit,
                    "license": "CC BY-SA 4.0",
                    "license_url": _LICENSE,
                    "modification": change,
                    "date": photo.date,
                    "lat": photo.lat,
                    "lng": photo.lng,
                    # Capture heading doesn't establish alignment of a stitched panorama.
                    "heading": None if photo.sphere else photo.heading,
                }
            )
    except (ValueError, OSError, Image.DecompressionBombError, SyntaxError, EOFError):
        return []
    return result


def _score(p, chosen):
    year = int(p.date[:4]) if p.date[:4].isdigit() else 2015
    score = (
        (year - 2015) * 2.7 - p.distance * 0.26 + (18 if p.sphere else 0) + p.daylight + p.resolution
    )
    for q in chosen:
        # A single pedestrian route sometimes shows only pavement. Try other
        # approaches early, but keep both sides of high-resolution panoramas.
        if p.seq == q.seq and not p.sphere:
            score -= 8
        gap = _distance(p.lat, p.lng, q.lat, q.lng)
        different = (
            p.heading is not None
            and q.heading is not None
            and abs((p.heading - q.heading + 180) % 360 - 180) > 55
        )
        if different and not p.sphere and not q.sphere:
            continue
        score -= max(0, 30 - gap) * 1.7
    return score


def iter_views(lat: float, lng: float, limit: int = 12):
    """Yield public views within 100 m. Raise KartaViewUnavailable only on total failure."""
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise ValueError("Invalid coordinates")
    limit = min(24, int(limit))
    if limit <= 0:
        return
    deadline = monotonic() + 45
    metadata_failed = Event()  # Shared only with this search's adjacent-page workers.
    photos = _local_photos(lat, lng, metadata_failed)
    if not photos:
        if metadata_failed.is_set():
            raise KartaViewUnavailable("KartaView metadata unavailable")
        return
    downloaded = False
    pool = ThreadPoolExecutor(5)
    try:
        used, queue = [], []
        remaining = limit
        seeds = sorted(photos.values(), key=lambda p: _score(p, []), reverse=True)
        first = seeds[0]
        queue.append((first, pool.submit(_download, first)))
        used.append(photos.pop(first.id))
        dense = Counter(p.seq for p in seeds)
        sparse = {p.seq: p for p in reversed(seeds) if dense[p.seq] < 3}
        expand = sorted(sparse.values(), key=lambda p: _score(p, []), reverse=True)
        pending = [pool.submit(_adjacent, p, lat, lng, metadata_failed) for p in expand[:2]] if limit > 1 else []
        failed = Counter()
        missing = set()
        successful = set()
        first_round = True
        while remaining and monotonic() < deadline:
            if pending:
                # Allow a short head start, then wait only if all other options ran out.
                seconds = 3.5 if first_round else (4 if not queue and not photos else 0)
                first_round = False
                ready, pending = wait(pending, timeout=seconds)
                for job in ready:
                    for p in job.result():
                        if not any(p.id == old.id for old in used):
                            photos[p.id] = p
            while (
                photos
                and len(used) < limit + min(10, max(5, limit))
                and len(queue) < 4
                and sum(2 if p.sphere else 1 for p, _ in queue) < remaining
            ):
                available = [p for p in photos.values() if failed[p.seq] < 4]
                if not available:
                    photos.clear()
                    break
                # Missing storage should not count as a covered street. After
                # failures favour sequences proven to have working imagery.
                seen = [p for p in used if p.id not in missing]

                def priority(p, seen=seen):
                    bonus = 25 if len(missing) >= 2 and p.seq in successful else 0
                    return _score(p, seen) + bonus - 12 * failed[p.seq]

                p = max(available, key=priority)
                del photos[p.id]
                if any(q.seq == p.seq and _distance(p.lat, p.lng, q.lat, q.lng) < 9 for q in seen):
                    continue
                queue.append((p, pool.submit(_download, p)))
                used.append(p)
            if not queue:
                break
            p, future = queue.pop(0)
            try:
                data = future.result(timeout=max(0, deadline - monotonic()))
            except TimeoutError:
                break
            # A delivered photo rejected for quality is still a working download.
            downloaded = downloaded or bool(data)
            views = _views(p, data)
            if not views:
                failed[p.seq] += 1
                missing.add(p.id)
            else:
                successful.add(p.seq)
            for view in views[:remaining]:
                paused = monotonic()
                yield view
                deadline += monotonic() - paused  # exclude time spent in the consumer
                remaining -= 1
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    if remaining == limit and (metadata_failed.is_set() or not downloaded):
        raise KartaViewUnavailable("KartaView imagery unavailable")
