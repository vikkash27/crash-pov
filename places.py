"""Read fresh business candidates for one case. No remote calls on import."""
import http.client
import json
import os
from pathlib import Path


def _api_key():
    key = os.environ.get('GOOGLE_PLACES_API_KEY')
    if key:
        return key
    for line in Path(__file__).with_name('.env.local').read_text().splitlines():
        name, _, value = line.partition('=')
        if name == 'GOOGLE_PLACES_API_KEY' and value.strip():
            return value.strip()
    raise RuntimeError("Missing server credential")


def nearby(lat, lng, categories=()):
    """Return one page of Places results, including non-businesses for filtering."""
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise ValueError("Bad coordinates")
    body = dict(maxResultCount=20, rankPreference='DISTANCE',
                locationRestriction={'circle': {'center': {'latitude': lat,
                    'longitude': lng}, 'radius': 100.0}})
    if categories:
        body['includedTypes'] = list(categories)
    fields = ('id', 'displayName', 'formattedAddress', 'addressComponents',
              'businessStatus', 'types', 'nationalPhoneNumber', 'websiteUri',
              'googleMapsUri', 'attributions')
    conn = http.client.HTTPSConnection('places.googleapis.com', timeout=9)
    try:
        conn.request('POST', '/v1/places:searchNearby', json.dumps(body), {
            'Content-Type': 'application/json',
            'X-Goog-Api-Key': _api_key(),
            'X-Goog-FieldMask': ','.join('places.' + name for name in fields),
        })
        resp = conn.getresponse()
        data = json.loads(resp.read())
        if resp.status != 200:
            raise RuntimeError('Places HTTP ' + str(resp.status) + ' ' +
                               str(data.get('error', {}).get('status', 'unknown')))
        return data.get('places', [])
    finally:
        conn.close()


def address_fields(place):
    return {kind: entry.get('shortText') or entry.get('longText')
            for entry in place.get('addressComponents', [])
            for kind in entry.get('types', [])}


def has_postal_fields(place):
    a = address_fields(place)
    return all(a.get(name) for name in ('street_number', 'route',
               'administrative_area_level_1', 'postal_code')) and bool(
               a.get('locality') or a.get('postal_town') or a.get('sublocality_level_1'))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Check a single Google Places request. Prints totals only.')
    parser.add_argument('latitude', type=float)
    parser.add_argument('longitude', type=float)
    args = parser.parse_args()
    rows = nearby(args.latitude, args.longitude)
    print(json.dumps({
        'http': 200,
        'places': len(rows),
        'unique_ids': len({p['id'] for p in rows}),
        'operational': sum(p.get('businessStatus') == 'OPERATIONAL' for p in rows),
        'with_phone': sum(bool(p.get('nationalPhoneNumber')) for p in rows),
        'with_website': sum(bool(p.get('websiteUri')) for p in rows),
        'with_postal_fields': sum(has_postal_fields(p) for p in rows),
        'operational_with_all_fields': sum(bool(p.get('businessStatus') == 'OPERATIONAL'
            and p.get('displayName', {}).get('text') and p.get('nationalPhoneNumber')
            and p.get('websiteUri') and has_postal_fields(p)) for p in rows),
    }))
