"""Aggregate public point locations for a live case. No provider requests.

Photos count geotagged viewpoints. Heading, detections and review decisions are
deliberately ignored. These counts say nothing about camera visibility, which
premises were photographed or whether recordings exist. Multiple viewpoints
may share one coordinate. A zero is a count in this snapshot, not proof that
nothing exists there. A silent provider failure can look like an empty result.
"""
from datetime import date
from math import asin, atan2, cos, degrees, radians, sin, sqrt


_DIRECTIONS = ('N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW')
_RADIUS = 100


def _point(row):
    if not isinstance(row, dict):
        return None
    lat, lng = row.get('lat'), row.get('lng')
    if isinstance(lat, bool) or isinstance(lng, bool):
        return None
    try:
        lat, lng = float(lat), float(lng)
    except (ValueError, TypeError, OverflowError):
        return None
    if -90 <= lat <= 90 and -180 <= lng <= 180:
        return radians(lat), radians(lng)
    return None


def _sector(origin, point):
    if point is None:
        return None
    lat, lng = origin
    y, x = point
    delta = x - lng
    h = sin((y - lat) / 2)**2 + cos(lat) * cos(y) * sin(delta / 2)**2
    metres = 2 * 6371009 * asin(sqrt(min(1., h)))
    if metres < 1e-6 or metres > _RADIUS + 1e-6:
        return None
    east = sin(delta) * cos(y)
    north = cos(lat) * sin(y) - sin(lat) * cos(y) * cos(delta)
    return int(((degrees(atan2(east, north)) + 22.5) % 360) // 45) % 8


def _day(value):
    if isinstance(value, str):
        try:
            day = date.fromisoformat(value).isoformat()
            if day == value:
                return day
        except ValueError:
            pass
    return ''


def _status(stage, total, unplaced, outage=False, empty=False):
    if stage in ('pending', 'running', 'loading'):
        return 'loading'
    if outage or (stage in ('failed', 'unavailable') and not empty):
        return 'partial' if total else 'unavailable'
    if unplaced or stage == 'partial':
        return 'partial'
    if total:
        return 'ready'
    if empty or stage in ('done', 'ready', 'empty'):
        return 'empty'
    return 'unknown'


def summarize(state, shops=None):
    """Use a Case.snapshot() and optional independent open_business.lookup rows.

    Omitting shops leaves its status unknown. Passing [] records a completed
    empty search. An optional stages.shops or stages.open_business can signal
    loading or failure. No contact panel data or lookup status is consumed.
    """
    keys = ('photos', 'addresses', 'shops')
    result = dict(available=False, sectors=[], radius_m=_RADIUS,
                  unplaced=dict.fromkeys(keys, 0), status=dict.fromkeys(keys, 'unknown'))
    origin = _point(state)
    if origin is None or state.get('mode') != 'live':
        return result

    result['available'] = True
    sectors = result['sectors']
    for direction in _DIRECTIONS:
        sectors.append(dict(direction=direction, photos=0, analysed=0,
                            addresses=0, shops=0, newest=''))

    totals = dict.fromkeys(keys, 0)
    for key, items in (('photos', state.get('frames')), ('addresses', state.get('addresses')),
                       ('shops', shops)):
        for row in items or ():
            if key == 'addresses' and (not isinstance(row, dict) or row.get('complete') is not True):
                continue
            totals[key] += 1
            index = _sector(origin, _point(row))
            if index is None:
                result['unplaced'][key] += 1
                continue
            sector = sectors[index]
            sector[key] += 1
            if key == 'photos':
                sector['analysed'] += int(row.get('analysed') is True)
                sector['newest'] = max(sector['newest'], _day(row.get('date')))

    stages = state.get('stages') or {}
    messages = [msg.casefold() for msg in state.get('messages') or () if isinstance(msg, str)]

    def reported(*prefixes):
        return any(msg.startswith(prefixes) for msg in messages)

    missing = result['unplaced']
    # Case._gather also sets "failed" on zero usable frames without an exception.
    result['status']['photos'] = _status(
        stages.get('imagery'), totals['photos'], missing['photos'],
        outage=reported('kartaview was unavailable', 'wikimedia commons was unavailable',
                        'imagery unavailable'),
        empty=reported('no usable views returned'))
    result['status']['addresses'] = _status(
        stages.get('addresses'), totals['addresses'], missing['addresses'],
        outage=(reported('address lookup unavailable') or state.get('addresses_partial') is True
                or getattr(state.get('addresses'), 'partial', False)),
        empty=reported('no address candidates returned'))
    shop_stage = stages.get('shops', stages.get('open_business'))
    result['status']['shops'] = _status(
        shop_stage, totals['shops'], missing['shops'],
        outage=reported('independent business search unavailable', 'independent shop search unavailable'),
        empty=shops is not None and not totals['shops'] and shop_stage is None)
    return result
