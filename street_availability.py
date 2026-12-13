"""One user-initiated Street View metadata check for manual orientation only.

No image retrieval, storage, background checks or automated evidence. A link
opens Google Maps, which may substitute a nearby view if the panorama expires.
"""
import os
from pathlib import Path
import re
from urllib.parse import urlencode

import requests


_METADATA = 'https://maps.googleapis.com/maps/api/streetview/metadata'
_MAPS = 'https://www.google.com/maps/@?'
_PRIMARY = 'GOOGLE_STREETVIEW_API_KEY'
_FALLBACK = 'GOOGLE_PLACES_API_KEY'


def _key():
    primary = os.environ.get(_PRIMARY, '').strip()
    if primary:
        return primary
    fallback = os.environ.get(_FALLBACK, '').strip()
    try:
        with Path(__file__).with_name('.env.local').open(encoding='utf-8') as stream:
            for line in stream:
                name, _, value = line.partition('=')
                name = name.strip()
                if name not in (_PRIMARY, _FALLBACK):
                    continue
                value = value.strip().strip('"\'').strip()
                if name == _PRIMARY and value:
                    return value
                if name == _FALLBACK and not fallback:
                    fallback = value
    except (OSError, UnicodeError):
        pass
    return fallback


def _result(status, date='', url=''):
    return dict(status=status, date=date, url=url)


def check(lat, lng):
    """Return a fresh status, optional YYYY-MM and a key-free Google Maps URL."""
    if isinstance(lat, bool) or isinstance(lng, bool):
        return _result('unavailable')
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError, OverflowError):
        return _result('unavailable')
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return _result('unavailable')

    key = _key()
    if not key:
        return _result('disabled')
    location = f'{lat:.7f},{lng:.7f}'
    try:
        response = requests.get(_METADATA, params=dict(location=location, source='outdoor',
                                                        radius=50, key=key),
                                timeout=5, allow_redirects=False)
        if response.status_code in (401, 403):
            return _result('denied')
        if response.status_code != 200:
            return _result('unavailable')
        data = response.json()
    except (requests.RequestException, ValueError, OSError):
        # Request exceptions and provider error messages can contain the secret URL.
        return _result('unavailable')
    if not isinstance(data, dict) or not isinstance(data.get('status'), str):
        return _result('unavailable')
    status = data['status']
    if status in ('ZERO_RESULTS', 'NOT_FOUND'):
        return _result('empty')
    if status == 'REQUEST_DENIED':
        return _result('denied')
    pano = data.get('pano_id')
    # Outdoor metadata can end an otherwise URL-safe ID with a literal period.
    # Preserve it verbatim. It is part of the ID, not sentence punctuation.
    # Mirror this bounded subset in companion/orientation.js.
    if (status != 'OK' or not isinstance(pano, str) or len(pano) > 256
            or not re.fullmatch(r'[A-Za-z0-9_-]+\.?', pano) or key in pano):
        return _result('unavailable')
    month = data.get('date')
    if not isinstance(month, str) or not re.fullmatch(r'[1-9][0-9]{3}-(?:0[1-9]|1[0-2])', month):
        month = ''
    link = _MAPS + urlencode(dict(api=1, map_action='pano', viewpoint=location, pano=pano))
    return _result('available', month, link)
