"""Run python3 prepare_map.py once for the public Manhattan replay.

No location input, server-side downloads or automatic refresh. OpenFreeMap
permits up to 3000 tiles, 50 MB and 4 parallel requests per offline download
with an identifying User-Agent (https://openfreemap.org/tos/). This fetches
9 tiles sequentially. Keep SOURCE attribution visible on the local map.
OpenStreetMap data is licensed under ODbL https://www.openstreetmap.org/copyright
"""
import gzip
import io
import json
import os
import re
import secrets
import stat
import sys
import zlib
from contextlib import contextmanager
from pathlib import Path

import requests
from urllib3.exceptions import HTTPError

_ROOT = Path(__file__).resolve().parent
_PLANET = "https://tiles.openfreemap.org/planet"
_AGENT = "Sightline-DemoMap/1.0 (+https://github.com/vikkash27/crash-pov)"
_MAX = 5_000_000  # Both on the wire and decoded, per tile.
# Web Mercator XYZ. The public demo at 40.74847, -73.98455 is in 14/4824/6157.
_TILES = {f"14-{x}-{y}.pbf": f"14/{x}/{y}.pbf"
          for x in range(4823, 4826) for y in range(6156, 6159)}
SOURCE = {
    "type": "vector",
    "tiles": ["/demo-map/{z}-{x}-{y}.pbf"],
    "minzoom": 14,
    "maxzoom": 14,
    "bounds": [-74.02587890625, 40.7306084778, -73.9599609375, 40.7805414318],
    "attribution": (
        '<a href="https://openfreemap.org" target="_blank" rel="noopener">OpenFreeMap</a> '
        '<a href="https://www.openmaptiles.org/" target="_blank" rel="noopener">© OpenMapTiles</a> '
        'Data from <a href="https://www.openstreetmap.org/copyright" target="_blank" '
        'rel="noopener">OpenStreetMap contributors</a>'
    ),
}


@contextmanager
def _directory(create=False):
    """Pin each directory by descriptor so a symlink cannot redirect I/O."""
    if os.name != "posix":
        raise OSError("The offline map cache requires a POSIX filesystem")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(_ROOT, flags)
    try:
        for name in (".cache", "demo-map"):
            if create:
                try:
                    os.mkdir(name, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(name, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _valid(data):
    """Check complete MVT layer envelopes and the two required demo layers."""
    if not 0 < len(data) <= _MAX:
        return False
    i = 0
    while i < len(data):
        if data[i] != 0x1a:  # repeated Layer layers = 3
            return False
        i += 1
        size = 0
        for shift in (0, 7, 14, 21):
            if i >= len(data):
                return False
            byte = data[i]
            i += 1
            size |= (byte & 127) << shift
            if byte < 128:
                break
        else:
            return False
        if not size or i + size > len(data):
            return False
        i += size
    return b"\x0a\x08building" in data and b"\x0a\x0etransportation" in data


def read_tile(filename):
    """Return uncompressed vector tile bytes from the fixed local allowlist."""
    if not isinstance(filename, str) or filename not in _TILES:
        return None
    try:
        with _directory() as directory:
            fd = os.open(filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                         dir_fd=directory)
            with os.fdopen(fd, "rb") as tile:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    return None
                data = tile.read(_MAX + 1)
                return data if _valid(data) else None
    except OSError:
        return None


def ready():
    return all(read_tile(name) is not None for name in _TILES)


def _fetch(session, url, limit):
    with session.get(url, timeout=(5, 15), stream=True, allow_redirects=False) as response:
        if response.status_code != 200:
            raise ValueError(f"OpenFreeMap returned HTTP {response.status_code}")
        raw = response.raw.read(limit + 1, decode_content=False)
    if len(raw) > limit:
        raise ValueError("Oversized OpenFreeMap response")
    if raw.startswith(b"\x1f\x8b"):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as packed:
            raw = packed.read(limit + 1)
    if not raw or len(raw) > limit:
        raise ValueError("Invalid OpenFreeMap response size")
    return raw


def _base(session):
    metadata = json.loads(_fetch(session, _PLANET, 256_000))
    tiles = metadata.get("tiles") if isinstance(metadata, dict) else None
    if not (isinstance(tiles, list) and len(tiles) == 1 and isinstance(tiles[0], str)
            and metadata.get("maxzoom") == 14 and metadata.get("scheme", "xyz") == "xyz"):
        raise ValueError("OpenFreeMap tileset changed")
    match = re.fullmatch(re.escape(_PLANET) +
                         r"/([0-9]{8}_[0-9]{6}_pt)/\{z\}/\{x\}/\{y\}\.pbf", tiles[0])
    if not match:
        raise ValueError("Unexpected OpenFreeMap tile address")
    return f"{_PLANET}/{match[1]}/"


def prepare():
    """Download missing or damaged tiles on explicit local invocation only."""
    missing = [name for name in _TILES if read_tile(name) is None]
    if not missing:
        return 0
    with _directory(create=True) as directory, requests.Session() as session:
        session.headers.update({"User-Agent": _AGENT, "Accept-Encoding": "gzip"})
        base = _base(session)
        for name in missing:
            data = _fetch(session, base + _TILES[name], _MAX)
            if not _valid(data):
                raise ValueError(f"Invalid or incomplete map tile {name}")
            temp = f".{secrets.token_hex(16)}.part"
            fd = os.open(temp, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600, dir_fd=directory)
            try:
                with os.fdopen(fd, "wb") as output:
                    output.write(data)
                os.replace(temp, name, src_dir_fd=directory, dst_dir_fd=directory)
            finally:
                try:
                    os.unlink(temp, dir_fd=directory)
                except FileNotFoundError:
                    pass
    if not ready():
        raise ValueError("Could not verify local map")
    return len(missing)


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("Usage: python3 prepare_map.py")
    try:
        count = prepare()
    except (OSError, ValueError, EOFError, zlib.error, HTTPError, requests.RequestException) as error:
        sys.exit(f"Map preparation failed. {error}")
    print(f"Manhattan demo ready. {count} downloaded, {len(_TILES) - count} reused.")
