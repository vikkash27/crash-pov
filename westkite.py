"""Conservative free property cross-check for independently sourced US addresses.

Only the server calls /v1/search. No person, ownership, parcel-record or paid
contact endpoints. A street match supports a review. It never verifies a ZIP,
a camera, the right unit, or the existence or retention of incident footage.
"""
import argparse
import os
from pathlib import Path
import re

import requests

_ENDPOINT = 'https://api.westkite.com/v1/search'
_SHORT = {
    'street':'st', 'avenue':'ave', 'boulevard':'blvd', 'road':'rd', 'drive':'dr',
    'court':'ct', 'lane':'ln', 'place':'pl', 'highway':'hwy', 'parkway':'pkwy',
    'south':'s', 'north':'n', 'east':'e', 'west':'w',
}


def _secret():
    key = os.getenv('WESTKITE_API_KEY')
    if key is not None:
        return key.strip()
    try:
        with Path(__file__).with_name('.env.local').open() as fh:
            for line in fh:
                if line.startswith('WESTKITE_API_KEY='):
                    return line.partition('=')[2].strip().strip('"').strip("'")
    except OSError:
        pass
    return ''


def _normal(s):
    tokens = re.findall(r'[a-z0-9/-]+', str(s).casefold())
    return ' '.join(_SHORT.get(t, t) for t in tokens)


def _match(address, records):
    parts = [p.strip() for p in address.split(',')]
    if len(parts) != 3:
        return None
    street, city, statezip = parts
    state = statezip[:2].upper()
    exact = set()
    for row in records:
        if not isinstance(row,dict):
            continue
        if (row.get('match') != 'address' or row.get('exact') is not True
                or row.get('nearest') or row.get('reason') != 'exact'):
            continue
        title = str(row.get('title') or '').split('·')[0].strip()
        if (_normal(title) != _normal(street) or _normal(row.get('city')) != _normal(city)
                or str(row.get('state')).upper() != state):
            continue
        url = str(row.get('url') or '')
        if not re.fullmatch(r'https://app\.westkite\.com/properties/[a-zA-Z0-9_-]+/?',url):
            continue
        exact.add(url)
    return next(iter(exact)) if len(exact)==1 else None


def check(address):
    """Allowlist the few fields the app needs. Never return arbitrary API data."""
    key = _secret()
    if not key:
        return {'status':'disabled'}
    if (not isinstance(address,str) or not re.fullmatch(
            r"[0-9][\w .#'/-]{2,100},\s*[\w .'-]{2,60},\s*[A-Za-z]{2} \d{5}(?:-\d{4})?",address)):
        return {'status':'invalid'}
    try:
        response = requests.get(_ENDPOINT, params={'q':address,'limit':5,'max_cost_usd':0},
                                headers={'Authorization':'Bearer '+key,'Accept':'application/json'},
                                allow_redirects=False,timeout=(2,3))
        if response.status_code != 200:
            return {'status':'unavailable'}
        doc = response.json()
        if float(doc['billing']['charged_usd']) != 0:
            return {'status':'unavailable'}
        rows = doc['data']['results']
        if not isinstance(rows,list):
            return {'status':'unavailable'}
        url = _match(address, rows)
    except (requests.RequestException, ValueError, TypeError, KeyError, AttributeError):
        return {'status':'unavailable'}
    if not url:
        return {'status':'no_exact_match','charged_usd':0}
    return {'status':'street_match','source_url':url,'charged_usd':0}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Check a public property address with free West Kite search.')
    parser.add_argument('address',help='Number Street, City, ST ZIP')
    result = check(parser.parse_args().address)
    print(result['status'])
    if result.get('source_url'):
        print(result['source_url'])
