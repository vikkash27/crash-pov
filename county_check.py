"""Optional public LBRS address comparison. Never changes a candidate's trust."""
import math
import re
from urllib.parse import urlencode

import requests

from addresses import _address_key, _candidate, _clean, _offset, _point


_LAYER = ('https://gis.franklincountyohio.gov/hosting/rest/services/'
          'Addressing/LBRS/FeatureServer/0')
_SOURCE = 'Franklin County Auditor · LBRS Address Points'
_FIELDS = ('OBJECTID,ADDR_NUM,ADDR_HALF,PRE_DIR,PRE_TYPE,STR_NAME,STR_TYPE,'
           'SUF_DIR,USPS_CITY,STATE,ZIP,COUNTY,STATUS')
# LBRSstatus coded values. Undocumented records can agree in spelling only.
_STATUS = {1: 'Undocumented', 3: 'Recognized', 4: 'Recognized External',
           5: 'Recognized Zoning', 6: 'Certified'}
_RADIUS = 100


def _supported(lat, lng):
    """Deliberately conservative central service area, excluding border towns."""
    return 39.88 <= lat <= 40.08 and -83.16 <= lng <= -82.86


def _features(lat, lng):
    # Query a fixed ~500 m grid cell plus padding. Never send the exact point,
    # individual addresses, case identifiers, or user-entered strings.
    x, y = math.floor(lng * 200) / 200, math.floor(lat * 200) / 200
    params = dict(where="COUNTY='FRA' AND STATE='OH' AND STATUS IN (1,3,4,5,6)",
                  geometry=f'{x-.0015:.4f},{y-.0015:.4f},{x+.0065:.4f},{y+.0065:.4f}',
                  geometryType='esriGeometryEnvelope', inSR=4326, outSR=4326,
                  returnGeometry='true', outFields=_FIELDS, f='json',
                  orderByFields='OBJECTID ASC', resultRecordCount=2000)
    for start in (0, 2000, 4000):
        response = requests.get(_LAYER + '/query', params=dict(params, resultOffset=start),
                                allow_redirects=False, timeout=(2, 4))
        response.raise_for_status()
        if response.is_redirect is True:
            raise ValueError('Unexpected redirect')
        data = response.json()
        if (not isinstance(data, dict) or 'error' in data
                or not isinstance(data.get('features'), list)):
            raise ValueError('Bad county response')
        yield from data['features']
        if not data.get('exceededTransferLimit'):
            return
    raise ValueError('Incomplete county response')


def _county_row(origin, feature):
    if not isinstance(feature, dict):
        return
    a, g = feature.get('attributes'), feature.get('geometry')
    if not isinstance(a, dict) or not isinstance(g, dict):
        return
    code = a.get('STATUS')
    if (type(code) is not int or code not in _STATUS or a.get('COUNTY') != 'FRA'
            or a.get('STATE') != 'OH' or not _clean(a.get('STR_NAME'))):
        return
    street = ' '.join(_clean(a.get(k)) for k in
                      ('PRE_DIR', 'PRE_TYPE', 'STR_NAME', 'STR_TYPE', 'SUF_DIR'))
    number = _clean(a.get('ADDR_NUM'))
    if not number:
        return
    number += ' ' + _clean(a.get('ADDR_HALF'))
    url = _LAYER
    oid = _clean(a.get('OBJECTID'))
    if oid.isdigit():
        url += '/query?' + urlencode(dict(objectIds=oid, outFields=_FIELDS,
                                         returnGeometry='false', f='pjson'))
    row = _candidate(origin, g.get('y'), g.get('x'),
                     (number, street, a.get('USPS_CITY'), 'OH', a.get('ZIP')),
                     _SOURCE, url, radius=_RADIUS)
    if row:
        return {**row, 'county_status': _STATUS[code]}


def _primary_rows(origin, rows):
    result = {}
    for row in rows:
        if not isinstance(row, dict) or row.get('complete') is False:
            continue
        address = _clean(row.get('address'))
        if not re.fullmatch(r'[0-9][^,<>@;]+, [^,<>@;]+, OH [0-9]{5}(-[0-9]{4})?', address, re.I):
            continue
        try:
            point = _point(row.get('lat'), row.get('lng'))
        except ValueError:
            continue
        if math.hypot(*_offset(origin, point)) <= _RADIUS:
            result.setdefault(_address_key(address), (address, point))
    return result


def lookup(lat, lng, addr_rows):
    """Compare unique, in-radius primary premises, retaining original labels.

    Match means recognized/certified text agreement only. LBRS and the primary
    feed may share upstream data. Offsets compare two address points, never
    the position of a device or a specific building entrance.
    """
    result = dict(status='unsupported', checked=0, matched=0, conflicts=0,
                  undocumented=0, source_url='', source='', matches=[], details=[])
    try:
        origin = _point(lat, lng)
    except ValueError:
        return result
    if not _supported(*origin):
        return result
    result.update(source=_SOURCE, source_url=_LAYER)
    primary = _primary_rows(origin, addr_rows or [])
    if not primary:
        return dict(result, status='ok')
    by_street = {}
    try:
        for feature in _features(*origin):
            row = _county_row(origin, feature)
            if row:
                key = _address_key(row['address'])
                by_street.setdefault(key.partition(',')[0], []).append((key, row))
    except (requests.RequestException, ValueError, OverflowError):
        return dict(result, status='unavailable')

    for key, (address, point) in primary.items():
        detail = dict(address=address, status='unmatched', distance=None,
                      offset_m=None, source_url=_LAYER, county_status='')
        options = by_street.get(key.partition(',')[0], [])
        if options:
            def rank(item):
                k, r = item
                offset = math.hypot(*_offset(point, (r['lat'], r['lng'])))
                return k != key, r['county_status'] == _STATUS[1], offset

            best = min(options, key=rank)
            conflict, undocumented, offset = rank(best)
            row = best[1]
            if conflict:
                status = 'conflict'
                result['conflicts'] += 1
            elif undocumented:
                status = 'undocumented'
                result['undocumented'] += 1
            else:
                status = 'matched'
                result['matches'].append(address)
            detail.update(status=status, distance=round(row['distance'], 2),
                          offset_m=round(offset, 2), source_url=row['source_url'],
                          county_status=row['county_status'])
        result['details'].append(detail)
    return dict(result, status='ok', checked=len(primary), matched=len(result['matches']))
