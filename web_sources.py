"""Opt-in, review-only search for an independently sourced public US storefront."""
import argparse
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

import requests


_PROVIDERS = {'tavily': 'TAVILY_API_KEY', 'linkup': 'LINKUP_API_KEY', 'parallel': 'PARALLEL_API_KEY'}
_PARALLEL = 'https://api.parallel.ai/v1/search'
_STATES = frozenset(('AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD '
                     'MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD '
                     'TN TX UT VT VA WA WV WI WY AS GU MP PR VI').split())
_STREET_TYPES = {'street': 'st', 'avenue': 'ave', 'road': 'rd', 'boulevard': 'blvd',
                 'drive': 'dr', 'highway': 'hwy', 'lane': 'ln', 'place': 'pl',
                 'court': 'ct', 'parkway': 'pkwy'}
_BLOCKED = re.compile(r'\b(?:google|yelp|instagram|facebook|linkedin|yellowpages|'
                      r'tripadvisor|mapquest|homeowner|residential|residence|tenant|'
                      r'private|person|apt|apartment|condo|resident|landlord|'
                      r'occupant|owner|doctor|mr|mrs|miss)\b', re.I)
_ADDRESS = re.compile(
    r"(?P<road>[0-9]+(?:-[0-9]+)?[a-z]? [a-z0-9 .’'&-]+?)"
    r"(?:,? (?:suite|ste\.?) (?P<suite>[a-z0-9-]+))?, "
    r"(?P<city>[a-z .’'-]+), (?P<state>[a-z]{2}) "
    r"(?P<zip>(?!00000)[0-9]{5}(?:-[0-9]{4})?)", re.I)
_PHONE = re.compile(r'(?:\+?1[. -]?)?(?:\([2-9][0-9]{2}\)|[2-9][0-9]{2})'
                    r'[. -]?[2-9][0-9]{2}[. -]?[0-9]{4}(?![0-9])')
_CONTACT = re.compile(r'^[\s|·,:–—-]{1,16}(?:(?:call|phone|tel(?:ephone)?)'
                      r'[. :]{1,8})?(' + _PHONE.pattern + r')', re.I)
_PHONE_LINK = re.compile(r'\[(' + _PHONE.pattern + r')\]\(tel:(' + _PHONE.pattern + r')\)', re.I)
_UNSAFE = re.compile(r'\b(?:login|sign[ -]?in|account|admin|profiles?|members?|'
                     r'patients?|staff|people|private|checkout|auth|redirect|oauth)\b', re.I)
_LIMIT = 3


def _credential(provider):
    name = _PROVIDERS[provider]
    value = os.environ.get(name, '').strip()
    if not value:
        try:
            with Path(__file__).with_name('.env.local').open(encoding='utf-8') as stream:
                for line in stream:
                    field, _, raw = line.partition('=')
                    if field.strip() == name:
                        value = raw.strip().strip('"\'')
                        break
        except (OSError, UnicodeError):
            pass
    if not value or not re.fullmatch(r'[!-~]+', value):
        raise RuntimeError(f'Set {name} on the server for live use.')
    return value


def _post(endpoint, payload, key):
    # API endpoints are constants. Never follow a redirect with credentials.
    headers = {'x-api-key': key} if endpoint == _PARALLEL else {'Authorization': 'Bearer ' + key}
    try:
        response = requests.post(endpoint, json=payload, timeout=(3, 12),
                                 headers=headers,
                                 allow_redirects=False)
        if response.status_code != 200:
            raise RuntimeError(f'Provider returned HTTP {response.status_code}.')
        data = response.json()
    except (requests.RequestException, ValueError):
        raise RuntimeError('Provider unavailable or response unreadable.') from None
    if not isinstance(data, dict) or not isinstance(data.get('results'), list):
        raise RuntimeError('Unexpected provider response.')
    return [row for row in data['results'] if isinstance(row, dict)]


def _inputs(name, address):
    if (not isinstance(name, str) or not isinstance(address, str)
            or not re.fullmatch(r"[a-zA-Z0-9 &'’.-]{3,85}", name)
            or len(address) > 150 or _BLOCKED.search(name) or _BLOCKED.search(address)
            or _PHONE.search(name) or _PHONE.search(address)
            or re.search(r'\b(?:ms|dr)\.? +', name, re.I)
            or re.search(r'\bwww\.|\.(?:com|net|org|us|co|biz)\b', name, re.I)):
        raise ValueError('Use an independent public storefront name and business address only.')
    name = ' '.join(name.split())
    address = ' '.join(address.split())
    parts = _ADDRESS.fullmatch(address)
    slug = re.sub('[^a-z0-9]', '', name.lower().replace('&', 'and'))
    if (not parts or parts['state'].upper() not in _STATES
            or len(slug) < 3 or len(slug) > 63 or not re.search('[a-z]', slug)
            or not re.search('[A-Za-z]', parts['road'])):
        raise ValueError('Expected a store name and numbered street, city, state and ZIP.')
    # Restrict searches to plausible brand domains. Never turn these hints into results.
    domains = [slug + suffix for suffix in ('.com', '.org', '.net', '.us', '.co', '.biz')]
    return name, address, parts, domains


def _branch_pattern(parts):
    street = parts['road'].split()
    last = street[-1].lower().rstrip('.')
    street = [re.escape(token) for token in street]
    for long, short in _STREET_TYPES.items():
        if last in (short, long):
            street[-1] = rf'(?:{short}\.?|{long})'
            break
    unit = r'[, ]+(?:suite|ste\.?) +' + re.escape(parts['suite']) if parts['suite'] else ''
    return re.compile(r'(?<![\w/-])' + ' +'.join(street) + unit + r'[, ]+'
                      + re.escape(parts['city']) + r'[, ]+' + parts['state']
                      + r'[, ]+' + re.escape(parts['zip']) + r'(?![\w-])', re.I)


def _pages(results, name, domains, content_field='content'):
    brand = re.compile(r'(?<!\w)' + re.escape(name) + r'(?!\w)', re.I)
    allowed = {prefix + root for root in domains
               for prefix in ('', 'www.', 'locations.', 'stores.', 'branches.')}
    selected = {}
    for row in results[:5]:
        url, title = row.get('url'), row.get('title') or row.get('name')
        if isinstance(url, str):
            # Strip a single plain referral marker only. Never decode or follow its value.
            base, _, query = url.partition('?')
            if (re.fullmatch(r'ct-referrer=[a-zA-Z][a-zA-Z0-9_-]{0,31}', query)
                    and not _UNSAFE.search(query) and not _PHONE.search(query)):
                url = base
        if (not isinstance(url, str) or not isinstance(title, str) or len(title) > 180
                or not brand.search(title) or _UNSAFE.search(title)
                or re.search(r'[<>@\x00-\x1f]|permanently closed', title, re.I)
                or _PHONE.search(title)
                or not re.fullmatch(r'https://[a-zA-Z0-9.-]{4,100}(?:/[a-zA-Z0-9_./-]{0,280})?', url)
                or urlsplit(url).netloc.lower() not in allowed or _UNSAFE.search(url)
                or '..' in url or _PHONE.search(url)):
            continue
        selected.setdefault(url, (' '.join(title.split()), row.get(content_field)))
        if len(selected) == _LIMIT:
            break
    return selected


def _visible_phone(link):
    # Both strings must independently be full NANP numbers. Ignore only country code 1.
    if re.sub(r'\D', '', link[1])[-10:] == re.sub(r'\D', '', link[2])[-10:]:
        return link[1]
    return link[0]


def _evidence(url, title, text, pattern):
    if not isinstance(text, str):
        return
    text = ' '.join(text[:100000].split())
    text = re.sub(r', *([A-Z]{2})(?=[0-9]{5}(?:-[0-9]{4})?(?![\w-]))', r', \1 ', text)
    text = _PHONE_LINK.sub(_visible_phone, text)
    hit = pattern.search(text)
    if not hit or re.search(r'\b(?:permanently closed|moved|former location|'
                            r'closed permanently)\b', text[max(0, hit.start()-90):hit.end()+90], re.I):
        return
    # Only an adjacent business phone can be associated. Omit ambiguous numbers.
    after = text[hit.end():hit.end()+100]
    phone = _CONTACT.match(after)
    if phone and (len(_PHONE.findall(after)) != 1 or re.search(
            r'\b(?:mobile|cell|direct|manager|owner|fax|ext|personal)\b', after, re.I)):
        phone = None
    excerpt = text[hit.start():hit.end() + (phone.end() if phone else 0)]
    return dict(url=url, title=title, excerpt=excerpt, phone=phone[1] if phone else '',
                address_match=True, review_required=True)


def search(name, address, provider='tavily', *, independent=False, official_domain=None):
    """Return review candidates. Only pass independent=True for a public storefront.

    No case data, Google-sourced fields, residential details or private contacts.
    A live call can incur provider charges. No automatic failover or persistence.
    """
    if provider not in _PROVIDERS:
        raise ValueError('Choose tavily, linkup or parallel.')
    name, address, parts, domains = _inputs(name, address)
    if independent is not True:
        raise ValueError('Confirm independently sourced public storefront data first.')
    if official_domain is not None:
        if official_domain not in domains:
            raise ValueError('Expected an approved brand domain.')
        domains = [official_domain]
    key = _credential(provider)
    query = f'"{name}" "{address}" official store location phone'
    if provider == 'tavily':
        results = _post('https://api.tavily.com/search', dict(
            query=query, search_depth='basic', max_results=5, include_answer=False,
            include_domains=domains, include_raw_content=False), key)
        pages = _pages(results, name, domains)
        if not pages:
            return []
        extracts = _post('https://api.tavily.com/extract', dict(
            urls=list(pages), extract_depth='basic', format='text'), key)
        texts = {item['url']: item.get('raw_content') for item in extracts
                 if isinstance(item.get('url'), str) and item['url'] in pages}
    elif provider == 'parallel':
        # https://docs.parallel.ai/search/search-quickstart
        # Indexed excerpts only. Never fetch, extract or retry a second page.
        results = _post(_PARALLEL, dict(
            objective='Find the official store page showing this exact US branch address and business phone.',
            search_queries=[query], max_chars_total=10000,
            advanced_settings=dict(max_results=5, source_policy=dict(include_domains=domains))), key)
        pages = _pages(results, name, domains, 'excerpts')
        texts = {url: pair[1] for url, pair in pages.items() if isinstance(pair[1], list)}
    else:
        results = _post('https://api.linkup.so/v1/search', dict(
            q=query, depth='standard', outputType='searchResults', maxResults=5,
            includeDomains=domains), key)
        pages = _pages(results, name, domains)
        texts = {url: pair[1] for url, pair in pages.items()}
    pattern = _branch_pattern(parts)
    rows = []
    for url, (title, _) in pages.items():
        # Never join disjoint excerpts into a synthetic branch/phone match.
        chunks = texts.get(url, []) if provider == 'parallel' else [texts.get(url)]
        for chunk in chunks[:20]:
            row = _evidence(url, title, chunk, pattern)
            if row:
                rows.append(row)
    numbers = {re.sub(r'\D', '', r['phone'])[-10:] for r in rows if r['phone']}
    if len(numbers) > 1:
        for row in rows:
            row['phone'] = ''
            row['excerpt'] = pattern.search(row['excerpt'])[0]
    unique = {}
    for row in rows:
        if row['url'] not in unique or not unique[row['url']]['phone']:
            unique[row['url']] = row
    return list(unique.values())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', required=True)
    parser.add_argument('--address', required=True)
    parser.add_argument('--provider', choices=tuple(_PROVIDERS), default='tavily')
    parser.add_argument('--live', action='store_true', help='Permit billable provider requests')
    parser.add_argument('--independent', action='store_true',
                        help='Confirm independent, public, non-Google business inputs')
    args = parser.parse_args(argv)
    try:
        if not args.live:
            _inputs(args.name, args.address)
            print(json.dumps(dict(status='dry_run', provider=args.provider, requests=0,
                                  max_live_requests=2 if args.provider == 'tavily' else 1)))
            return
        rows = search(args.name, args.address, args.provider, independent=args.independent)
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(dict(status='needs_review' if rows else 'abstain', results=rows), indent=2))


if __name__ == '__main__':
    main()
