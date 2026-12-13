"""Local building-number hints for a human reviewing licensed public photos.

Call match(image, address_rows) on the same oriented image used for review.
Supply the complete public list from addresses.lookup, never business-search
rows. Do not auto-select an address. Matching digits cannot prove the building
or distinguish every sign from a vehicle, advertisement or unrelated number.
No network calls. The optional Tesseract CLI needs English language data.
"""
from collections import defaultdict
import io
import math
import os
import re
import shutil
import subprocess
import threading

from PIL import Image

_SLOT = threading.BoundedSemaphore(1)
_SOURCES = frozenset(('US DOT National Address Database', 'DataSF Enterprise Addressing System',
                      'LA County CAMS', '© OpenStreetMap contributors via Photon'))
_NUMBER = re.compile(r'([1-9][0-9]{1,4}) ([^,]+), [^,]+, [A-Z]{2} [0-9]{5}(?:-[0-9]{4})?')
_HEIGHT_LIMIT = 1800
_WIDTH_LIMIT = 2560
_SUFFIXES = {
    'street': 'st', 'avenue': 'ave', 'boulevard': 'blvd', 'drive': 'dr',
    'court': 'ct', 'road': 'rd', 'lane': 'ln', 'place': 'pl', 'parkway': 'pkwy',
    'highway': 'hwy', 'terrace': 'ter', 'circle': 'cir', 'square': 'sq',
}


def _street(tokens):
    # Only the final word can be a suffix. "St John" must not become "Street John".
    words = tuple(t.casefold().removesuffix('.') for t in tokens)
    if len(words) > 1:
        words = (*words[:-1], _SUFFIXES.get(words[-1], words[-1]))
    return words


def _candidates(rows):
    # Same digits may identify several streets. Never break that tie with distance.
    choices = defaultdict(set)
    for row in rows:
        if (not isinstance(row, dict) or row.get('complete') is not True
                or not isinstance(row.get('source'), str) or row['source'] not in _SOURCES
                or not isinstance(row.get('address'), str)):
            continue
        label = row['address']
        m = _NUMBER.fullmatch(label)
        if m and any(c.isalpha() for c in m[2]):
            choices[m[1]].add((label, _street(m[2].split())))
    return {n: next(iter(pairs)) for n, pairs in choices.items() if len(pairs) == 1}


def _ocr(image, executable):
    stream = io.BytesIO()
    image.save(stream, format='PPM')
    # Tesseract receives only pixels. It never sees the candidate numbers or case data.
    env = {k: os.environ[k] for k in ('PATH', 'LANG', 'TESSDATA_PREFIX', 'SystemRoot')
           if k in os.environ}
    env['OMP_THREAD_LIMIT'] = '1'
    process = subprocess.run(
        [executable, 'stdin', 'stdout', '-l', 'eng', '--psm', '11', 'tsv'],
        input=stream.getvalue(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        timeout=1.5, env=env, check=True)
    return process.stdout


def _readable(token, width, height):
    left, top, w, h = map(int, token[6:10])
    return (88 <= float(token[10]) <= 100 and min(w, h) > 0
            and left >= 2 and top >= 2 and left + w < width - 1 and top + h < height - 1)


def _read(tsv, choices, size, crop):
    # Group words by OCR line. Only standalone digits or a number followed by
    # the corroborating street name can survive. Never expose the rest of a line.
    lines = defaultdict(list)
    for raw in tsv.splitlines():
        cells = raw.split(b'\t', 11)
        if len(cells) == 12 and cells[0] == b'5':
            lines[tuple(cells[1:5])].append(cells)
    width, height = size
    x0, y0, x1, y1 = crop
    sx, sy = (x1 - x0) / width, (y1 - y0) / height
    matches = defaultdict(list)
    for words in lines.values():
        word = words[0]
        number = word[11].decode('ascii', 'replace')
        if number not in choices:
            continue
        address, street = choices[number]
        year = 1900 <= int(number) <= 2099
        if len(words) == 1 and (year or len(number) < 3):
            continue  # Dates and short sign numbers need an exact street on this line.
        if len(words) > 1:
            following = _street(w[11].decode('utf8', 'replace') for w in words[1:])
            if following != street:
                continue
        try:
            if not all(_readable(token, width, height) for token in words):
                continue
            left, top, w, h = map(int, word[6:10])
        except (ValueError, OverflowError):
            continue
        if (not 12 <= h <= height * .35
                or not .2 <= w / (len(number) * h) <= 1.1):
            continue
        box = [x0 + math.floor(left * sx), y0 + math.floor(top * sy),
               x0 + math.ceil((left + w) * sx), y0 + math.ceil((top + h) * sy)]
        # The returned label and number both come from a public address record.
        hint = dict(address=address, matched_number=address.split()[0], box=box)
        if year:
            # Only store the matched public label, never arbitrary OCR output.
            hint['matched_street'] = address.partition(',')[0].partition(' ')[2]
        matches[number].append(hint)
    return [rows[0] for rows in matches.values() if len(rows) == 1][:5]


def match(image: Image.Image, addresses: list[dict]) -> list[dict]:
    """Return review hints in native top-left pixels or [] if unavailable or uncertain."""
    if not isinstance(image, Image.Image) or not addresses:
        return []
    if not _SLOT.acquire(blocking=False):
        return []
    try:
        choices = _candidates(addresses)
        executable = shutil.which('tesseract')
        width, height = image.size
        if not choices or not executable or min(width, height) < 100 or width * height > 50_000_000:
            return []
        # Skip sky and the foreground road band. This sacrifices coverage by design.
        crop = (0, round(height * .12), width, round(height * .70))
        patch = image.crop(crop).convert('L')
        patch.thumbnail((_WIDTH_LIMIT, _HEIGHT_LIMIT), Image.Resampling.LANCZOS)
        return _read(_ocr(patch, executable), choices, patch.size, crop)
    except (OSError, ValueError, subprocess.SubprocessError):
        # Timeouts, unavailable English data and unreadable photos yield no hint.
        return []
    finally:
        _SLOT.release()
