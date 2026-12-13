"""Public, premises-level US postal address candidates. No automatic matches."""
import logging
import math
import re
from urllib.parse import urlencode

import requests


_NAD = ('https://services.arcgis.com/xOi1kZaI0eWDREZv/arcgis/rest/services/'
        'Address_Points_from_National_Address_Database_view/FeatureServer/0/query')
_LA = ('https://services.arcgis.com/RmCCgQtiZLDCtblq/arcgis/rest/services/'
       'eGIS_Addressing_ADDRESS_POINTSv2/FeatureServer/0/query')
_SF = 'https://data.sfgov.org/resource/3mea-di5p.json'
_PHOTON = 'https://photon.komoot.io/reverse'
# Photon uses full state names while NAD supplies two-letter abbreviations.
_STATES = {
    'Alabama': 'AL', 'Alaska': 'AK', 'Arizona': 'AZ', 'Arkansas': 'AR',
    'California': 'CA', 'Colorado': 'CO', 'Connecticut': 'CT', 'Delaware': 'DE',
    'Florida': 'FL', 'Georgia': 'GA', 'Hawaii': 'HI', 'Idaho': 'ID', 'Illinois': 'IL',
    'Indiana': 'IN', 'Iowa': 'IA', 'Kansas': 'KS', 'Kentucky': 'KY', 'Louisiana': 'LA',
    'Maine': 'ME', 'Maryland': 'MD', 'Massachusetts': 'MA', 'Michigan': 'MI',
    'Minnesota': 'MN', 'Mississippi': 'MS', 'Missouri': 'MO', 'Montana': 'MT',
    'Nebraska': 'NE', 'Nevada': 'NV', 'New Hampshire': 'NH', 'New Jersey': 'NJ',
    'New Mexico': 'NM', 'New York': 'NY', 'North Carolina': 'NC', 'North Dakota': 'ND',
    'Ohio': 'OH', 'Oklahoma': 'OK', 'Oregon': 'OR', 'Pennsylvania': 'PA',
    'Rhode Island': 'RI', 'South Carolina': 'SC', 'South Dakota': 'SD', 'Tennessee': 'TN',
    'Texas': 'TX', 'Utah': 'UT', 'Vermont': 'VT', 'Virginia': 'VA', 'Washington': 'WA',
    'West Virginia': 'WV', 'Wisconsin': 'WI', 'Wyoming': 'WY', 'District Of Columbia': 'DC',
    'American Samoa': 'AS', 'Guam': 'GU', 'Northern Mariana Islands': 'MP',
    'Puerto Rico': 'PR', 'United States Virgin Islands': 'VI',
}
_LOG = logging.getLogger(__name__)


class AddressResults(list):
    """Public address rows with a per-lookup warning about possible omissions."""

    def __init__(self, rows=(), *, partial=False):
        super().__init__(rows)
        self.partial = partial


class _LimitReached(Exception):
    """A provider has yielded its usable rows but may have more."""


def _point(lat, lng):
    if isinstance(lat, bool) or isinstance(lng, bool):
        raise ValueError('Invalid coordinates')
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError, OverflowError):
        raise ValueError('Invalid coordinates') from None
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise ValueError('Invalid coordinates')
    return lat, lng


def _offset(origin, target):
    """Local east and north distances, in metres, on a tangent plane."""
    lat, lng = origin
    y, x = target
    scale = math.pi * 6371008.8 / 180
    east = ((x - lng + 180) % 360 - 180) * scale * math.cos(math.radians((y + lat) / 2))
    return east, (y - lat) * scale


def _clean(value):
    if type(value) not in (str, int):
        return ''
    text = ' '.join(str(value).split())
    if text.lower() in ('unknown', 'none', 'null', 'n/a', 'not stated', 'unincorporated'):
        return ''
    return text


def _name(text):
    # Preserve mixed-case spellings and compass abbreviations.
    keep = ('NE', 'SE', 'SW', 'NW', 'US')
    return ' '.join(w.title() if w.isalpha() and w.isupper() and w not in keep else w
                    for w in text.split())


def _address_key(label):
    # Collapse sub-unit ZIP+4 differences, retain distinct house numbers and directions.
    key = re.sub(r'-[0-9]{4}$', '', label.casefold().replace('.', ''))
    replacements = {'street': 'st', 'avenue': 'ave', 'road': 'rd', 'drive': 'dr',
                    'boulevard': 'blvd', 'lane': 'ln', 'court': 'ct', 'place': 'pl'}
    street, comma, city = key.partition(',')
    stem, space, suffix = street.rpartition(' ')
    return stem + space + replacements.get(suffix, suffix) + comma + city


def _candidate(origin, lat, lng, parts, source, source_url, *, radius=100):
    try:
        point = _point(lat, lng)
    except ValueError:
        return
    distance = math.hypot(*_offset(origin, point))
    number, street, city, state, zipcode = map(_clean, parts)
    state = _STATES.get(state.title(), state.upper())
    if (distance > radius or not re.fullmatch(r'(?=.*[0-9])[A-Za-z0-9 /.-]+', number)
            or not any(c.isalpha() for c in street) or not any(c.isalpha() for c in city)
            or state not in _STATES.values()
            or not re.fullmatch(r'(?!00000)[0-9]{5}(-[0-9]{4})?', zipcode)
            or any(c in street + city for c in '<>;@')):
        return
    return dict(address=f'{number} {_name(street)}, {_name(city)}, {state} {zipcode}',
                lat=point[0], lng=point[1], distance=distance, source=source,
                source_url=source_url, complete=True)


def _get(url, params, timeout=(2.5, 5.5)):
    response = requests.get(url, params=params, timeout=timeout,
                            headers={'User-Agent': 'Swans-address-review/1.0'})
    response.raise_for_status()
    return response


def _municipality_hint(record):
    """Only use a longer spelling actually present in this NAD record."""
    postal = _clean(record.get('Post_City'))
    municipality = _clean(record.get('Inc_Muni'))
    census = _clean(record.get('Census_Plc'))
    if (re.fullmatch(r'[A-Z]{3}', postal)
            and re.fullmatch(r'[a-zA-Z]{5,}', municipality)
            and municipality.upper().startswith(postal)
            and (not census or census.casefold() == municipality.casefold())):
        return municipality
    return ''


def _arcgis(origin, url, *, radius=100):
    lat, lng = origin
    if url == _NAD:
        source = 'US DOT National Address Database'
        fields = ('OBJECTID,AddNo_Full,StNam_Full,Post_City,Inc_Muni,Census_Plc,'
                  'State,Zip_Code,Lifecycle')
    else:
        source = 'LA County CAMS'
        fields = 'OBJECTID,NumPrefix,NumberSuffix,FullName,PostComm1,ZipCode'
    params = dict(geometry=f'{lng},{lat}', geometryType='esriGeometryPoint',
                  inSR=4326, outSR=4326, distance=radius, units='esriSRUnit_Meter',
                  spatialRel='esriSpatialRelIntersects', returnGeometry='true', f='json',
                  outFields=fields, orderByFields='OBJECTID ASC', resultRecordCount=1000)
    for page in range(3):
        data = _get(url, dict(params, resultOffset=page * 1000)).json()
        if not isinstance(data, dict) or 'error' in data or not isinstance(data.get('features'), list):
            raise ValueError('ArcGIS query failed')
        for item in data['features']:
            if not isinstance(item, dict):
                continue
            a, g = item.get('attributes'), item.get('geometry')
            if not isinstance(a, dict) or not isinstance(g, dict):
                continue
            municipality = ''
            if url == _NAD:
                if _clean(a.get('Lifecycle')).lower() in ('potential', 'retired', 'proposed'):
                    continue
                municipality = _municipality_hint(a)
                parts = (a.get('AddNo_Full'), a.get('StNam_Full'), municipality or a.get('Post_City'),
                         a.get('State'), a.get('Zip_Code'))
            else:
                number = _clean(a.get('NumberSuffix'))
                if number:
                    number = _clean(a.get('NumPrefix')) + number
                parts = (number, a.get('FullName'), a.get('PostComm1'), 'CA', a.get('ZipCode'))
            link = url.rsplit('/', 1)[0]
            if _clean(a.get('OBJECTID')).isdigit():
                link = url + '?' + urlencode(dict(objectIds=a['OBJECTID'], outFields=fields,
                                                   outSR=4326, returnGeometry='true', f='pjson'))
            row = _candidate(origin, g.get('y'), g.get('x'), parts, source, link, radius=radius)
            if row and municipality:
                row.update(postal_city_original=_clean(a['Post_City']), city_source='NAD Inc_Muni')
            yield row
        if not data.get('exceededTransferLimit'):
            return
    raise _LimitReached(source)


def _san_francisco(origin):
    lat, lng = origin
    fields = ('eas_address_id,address_number,address_number_suffix,street_full_street_name,'
              'zip_code,latitude,longitude')
    params = {'$select': fields, '$where': f'within_circle(point,{lat},{lng},100)', '$limit': 1000}
    try:
        data = _get(_SF, params).json()
    except requests.Timeout:
        # Avoid dropping straight to crowdsourced ZIPs if the city's circle query stalls.
        # The box overshoots slightly. _candidate still applies the precise radius.
        dy = 0.00093
        dx = dy / math.cos(math.radians(lat))
        box = f'within_box(point,{lat+dy:.7f},{lng-dx:.7f},{lat-dy:.7f},{lng+dx:.7f})'
        data = _get(_SF, {**params, '$where': box}, timeout=(2, 3)).json()
    if not isinstance(data, list):
        raise ValueError('DataSF query failed')
    for item in data:
        if not isinstance(item, dict):
            continue
        number = _clean(item.get('address_number'))
        suffix = _clean(item.get('address_number_suffix'))
        if number and suffix:
            number += ' ' + suffix
        parts = (number, item.get('street_full_street_name'), 'San Francisco', 'CA',
                 item.get('zip_code'))
        link = 'https://data.sfgov.org/d/3mea-di5p'
        if _clean(item.get('eas_address_id')).isdigit():
            link = _SF + '?' + urlencode({'$select': fields, 'eas_address_id': item['eas_address_id']})
        yield _candidate(origin, item.get('latitude'), item.get('longitude'), parts,
                         'DataSF Enterprise Addressing System', link)
    if len(data) >= params['$limit']:
        raise _LimitReached('DataSF')


def _photon(origin):
    lat, lng = origin
    params = dict(lat=lat, lon=lng, radius=0.1, limit=50, layer='house', lang='en')
    data = _get(_PHOTON, params).json()
    if not isinstance(data, dict) or not isinstance(data.get('features'), list):
        raise ValueError('Photon query failed')
    for item in data['features']:
        if not isinstance(item, dict):
            continue
        a, g = item.get('properties'), item.get('geometry')
        if not isinstance(a, dict) or not isinstance(g, dict) or a.get('countrycode') != 'US':
            continue
        point = g.get('coordinates')
        if g.get('type') != 'Point' or not isinstance(point, list) or len(point) < 2:
            continue
        kind = {'N': 'node', 'W': 'way', 'R': 'relation'}.get(_clean(a.get('osm_type')))
        oid = _clean(a.get('osm_id'))
        if not kind or not oid.isdigit():
            continue
        link = f'https://www.openstreetmap.org/{kind}/{oid}'
        parts = (a.get('housenumber'), a.get('street'), a.get('city'),
                 a.get('state'), a.get('postcode'))
        yield _candidate(origin, point[1], point[0], parts,
                         '© OpenStreetMap contributors via Photon', link)
    if len(data['features']) >= params['limit']:
        raise _LimitReached('Photon')


def lookup(lat, lng):
    """Return nearest-first AddressResults. Check .partial even when empty."""
    origin = _point(lat, lng)
    lat, lng = origin
    providers = [_arcgis(origin, _NAD)]
    if 37.69 <= lat <= 37.84 and -122.53 <= lng <= -122.35:
        providers.append(_san_francisco(origin))
    if 32.7 <= lat <= 34.85 and -119 <= lng <= -117.63:
        providers.append(_arcgis(origin, _LA))
    providers.append(_photon(origin))
    return _collect(providers)


def lookup_extended(lat, lng):
    """Separate NAD review hints only, strictly over 100 m and at most 150 m."""
    origin = _point(lat, lng)
    return _collect([_arcgis(origin, _NAD, radius=150)], beyond=100)


def _collect(providers, *, beyond=None):
    partial = False
    for provider in providers:
        found = {}
        try:
            for row in provider:
                if row and (beyond is None or row['distance'] > beyond):
                    key = _address_key(row['address'])
                    if key not in found or row['distance'] < found[key]['distance']:
                        found[key] = row
        except _LimitReached as exc:
            partial = True
            _LOG.warning('%s address results may be truncated at the page limit', exc)
        except (requests.RequestException, ValueError) as exc:
            partial = True
            _LOG.warning('%s address lookup failed (%s)', provider.__name__, type(exc).__name__)
        if found:
            rows = sorted(found.values(), key=lambda r: (r['distance'], r['address']))
            return AddressResults(rows, partial=partial)
    return AddressResults(partial=partial)


def rank(addresses, view_lat, view_lng, heading=None):
    """Prioritise distinct points for review. Keep distance relative to the crash site."""
    view = _point(view_lat, view_lng)
    try:
        angle = float(heading)
        facing = math.radians(angle) if 0 <= angle <= 360 else None
    except (ValueError, TypeError, OverflowError):
        facing = None
    scored = []
    for row in addresses:
        if not isinstance(row, dict) or not row.get('complete') or not _clean(row.get('address')):
            continue
        try:
            point = _point(row.get('lat'), row.get('lng'))
        except ValueError:
            continue
        east, north = _offset(view, point)
        distance = math.hypot(east, north)
        # A soft penalty permits side views and noisy headings. No inferred field of view.
        penalty = 0
        if facing is not None and distance > 1:
            penalty = 30 * (1 - math.cos(math.atan2(east, north) - facing))
        scored.append((distance + penalty, _address_key(str(row['address'])), point, row))
    choices, other_numbers, seen, labels = [], [], set(), set()
    for _, label, point, row in sorted(scored, key=lambda entry: entry[:2]):
        if label in labels:
            continue
        labels.add(label)
        key = tuple(round(value, 6) for value in point)
        (other_numbers if key in seen else choices).append(row)
        seen.add(key)
    return (choices + other_numbers)[:10]
