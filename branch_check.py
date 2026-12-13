"""Optional, server-side Parallel branch check for independently public US businesses.

    python3 branch_check.py --name "Demo Cafe" --street "14 Example St" \
        --city "Exampleton" --source-url https://records.example.org/demo --dry-run

Dry run is the default. For a paid check set PARALLEL_API_KEY in the server
environment, replace the example with a public business record, and explicitly
choose --live --independent. Never use Places data, private records, residential
contacts, case information, or signed URLs. No app state or key files are read.

Only the independent source URL is sent first. A local name + address match on
that source gates one Search and a second Extract of up to three brand pages.
Budget for up to three requests and four extracted pages. Provider access and
billing apply. No retries, persistence, business outreach or contact lookups.

A candidate is for manual review. Open both URLs, compare the quoted name and
address, verify ownership and check the branch is current before accepting.
Matching a domain to a brand cannot establish ownership. Extracted excerpts
can be incomplete or stale. The strict adjacent name/address and hostname
rules deliberately miss aliases, franchises, redirects and unusual formats.
The operator remains responsible for checking the origin of the source URL.

https://docs.parallel.ai/search/search-quickstart
https://docs.parallel.ai/extract/extract-quickstart
https://docs.parallel.ai/resources/source-policy
https://docs.parallel.ai/getting-started/pricing
"""
import argparse
from http.client import HTTPSConnection, HTTPException
import json
import os
import re
from urllib.parse import unquote, urlsplit


_BLOCKED = ("google.com", "googlemaps.com", "googleapis.com", "googleusercontent.com", "goo.gl", "g.co",
            "g.page", "gstatic.com", "yelp.com", "facebook.com", "instagram.com",
            "tripadvisor.com", "mapquest.com", "yellowpages.com", "linkedin.com",
            "doordash.com", "grubhub.com", "ubereats.com", "foursquare.com")
_STATES = set(("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA "
               "MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX "
               "UT VT VA WA WV WI WY AS GU MP PR VI").split())
_SUFFIXES = {"st": "street", "rd": "road", "ave": "avenue", "blvd": "boulevard",
             "ln": "lane", "dr": "drive", "hwy": "highway", "ct": "court",
             "pl": "place", "pkwy": "parkway", "ste": "suite"}
_POSTAL = r"(?P<state>[A-Z]{2})[ ,\t]+(?P<zip>(?!00000)[0-9]{5}(?:-[0-9]{4})?)(?![\w-])"
_CONTACT = re.compile(r"@|(?:\d[(). +\-]*){10}|https?:|www\.|\bgoogle\b|goo\.gl", re.I)
_LIMIT = 3


def _host(url):
    """Accept simple public HTTPS pages only, never signed links or nested URLs."""
    if not isinstance(url, str) or len(url) > 500 or re.search(r'[\s\\<>@"?#\x00-\x1f]', url):
        return ""
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
    except ValueError:
        return ""
    if (parsed.scheme != "https" or host != parsed.netloc.lower()
            or not re.fullmatch(r"(?:[a-z0-9][a-z0-9-]*\.)+[a-z]{2,24}", host)
            or host.endswith((".localhost", ".local", ".internal", ".invalid", ".onion"))
            or any(host == v or host.endswith("." + v) for v in _BLOCKED)
            or _CONTACT.search(unquote(host + parsed.path))):
        return ""
    return host


def _brand(url, name):
    # Exact brand apex only. A matching string somewhere in the URL is insufficient.
    host = _host(url)
    key = re.sub("[^a-z0-9]", "", name.lower().replace("&", "and"))
    if len(key) < 3:
        return False
    return bool(re.fullmatch(r"(?:(?:www|locations?|stores?|restaurants?|branches)\.)?"
                             + key + r"\.[a-z]{2,24}", host))


def _pattern(name, street, city):
    """Require one adjacent, verbatim name/address block, including suite if supplied."""
    units = street.split()
    for i, token in enumerate(units):
        word = token.lower().rstrip(".")
        if i == len(units) - 1 or word in ("ste", "suite"):
            for short, long in _SUFFIXES.items():
                if word in (short, long):
                    units[i] = f"(?:{short}\\.?|{long})"
                    break
            else:
                units[i] = re.escape(token)
        else:
            units[i] = re.escape(token)
    line = r"\s+".join(units)
    return re.compile(
        r"^[ \t#>*|\[.-]*" + re.escape(name) +
        r"[\s*\]|,:·–—-]{1,24}(?:Address[\s*:]{1,6})?" +
        line + r"[, \t\n]+" + re.escape(city) + r"[, \t\n]+" + _POSTAL,
        re.I | re.M)


def _quotes(page, pattern):
    results = {}
    for excerpt in page.get("excerpts") or []:
        if isinstance(excerpt, str):
            for match in pattern.finditer(excerpt):
                state = match["state"].upper()
                if state in _STATES:
                    results[state, match["zip"]] = match.group().strip()
    return results


def _post(endpoint, body):
    """Fixed host and bounded response. No redirected credentials or raw error text."""
    key = os.environ.get("PARALLEL_API_KEY", "").strip()
    if not key:
        raise RuntimeError("Set PARALLEL_API_KEY in the server environment for live checks.")
    conn = HTTPSConnection("api.parallel.ai", timeout=15)
    try:
        conn.request("POST", "/v1/" + endpoint, json.dumps(body),
                     {"Content-Type": "application/json", "x-api-key": key})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Parallel {endpoint} returned HTTP {response.status}.")
        data = json.loads(response.read(2_000_000))
    except (OSError, ValueError, HTTPException):
        raise RuntimeError(f"Parallel {endpoint} unavailable or unreadable.") from None
    finally:
        conn.close()
    if (not isinstance(data, dict) or data.get("errors") or data.get("warnings")
            or not isinstance(data.get("results"), list)
            or not all(isinstance(p, dict) and isinstance(p.get("url"), str)
                       for p in data["results"])):
        raise RuntimeError(f"Parallel {endpoint} returned partial or unexpected results.")
    return data["results"]


def _extract(urls):
    pages = _post("extract", {
        "urls": urls,
        "objective": "Find verbatim public business name and street address blocks, including city, state and ZIP.",
    })
    if len(pages) != len(urls) or {p.get("url") for p in pages} != set(urls):
        raise RuntimeError("Could not match each extracted page to the requested URL.")
    for page in pages:
        excerpts = page.get("excerpts")
        if not isinstance(excerpts, list) or not all(isinstance(s, str) for s in excerpts):
            raise RuntimeError("Parallel returned malformed evidence.")
    return pages


def _abstain(reason):
    return {"status": "abstain", "reason": reason}


def check(name, street, city, source_url, *, live=False, independent=False):
    """No network or credential access unless both live and independent are True."""
    for field in (name, street, city):
        if (not isinstance(field, str) or not 1 <= len(field.strip()) <= 100
                or not re.fullmatch(r"[\w .,'’#&/-]+", field) or _CONTACT.search(field)):
            raise ValueError("Use only a public business name, numbered street and city.")
    name, street, city = (" ".join(v.split()) for v in (name, street, city))
    if (not re.match(r"^[0-9][\w/-]*\s+\S", street) or not any(c.isalpha() for c in street)
            or not any(c.isalpha() for c in city)
            or not _host(source_url)):
        raise ValueError("Provide a numbered street, city and independent public HTTPS source without query parameters.")
    if not live:
        return {"status": "dry_run", "requests": 0, "max_live_requests": 3,
                "max_live_pages_extracted": 1 + _LIMIT}
    if independent is not True or live is not True:
        raise ValueError("Confirm independent, public, non-Google inputs with --independent.")

    pattern = _pattern(name, street, city)
    record, = _extract([source_url])
    matches = _quotes(record, pattern)
    if len(matches) != 1:
        return _abstain("Independent source lacks an unambiguous name and complete branch address.")
    state, zipcode = next(iter(matches))
    pages = _post("search", {
        "objective": "Find the company's own location page for this exact US branch. Exclude directories and social media.",
        "search_queries": [f'"{name}" "{street}" {city} {state} {zipcode}'],
        "advanced_settings": {"max_results": 8, "source_policy": {"exclude_domains": list(_BLOCKED)}},
    })
    urls = list(dict.fromkeys(p["url"] for p in pages if _brand(p["url"], name)))
    if not urls:
        return _abstain("No eligible brand-domain page.")
    if len(urls) > _LIMIT:
        return _abstain("Too many possible branch pages for a bounded check.")

    candidates = []
    for page in _extract(urls):
        evidence = _quotes(page, pattern)
        if len(evidence) > 1:
            return _abstain("Multiple possible branch addresses on a brand page.")
        if (state, zipcode) in evidence:
            candidates.append((page["url"], evidence[state, zipcode]))
    if len(candidates) != 1:
        return _abstain("Expected one exact branch page with matching state and ZIP.")
    url, quote = candidates[0]
    return {"status": "candidate", "review_required": True, "candidate_url": url,
            "candidate_quote": quote, "source_url": source_url, "source_quote": matches[state, zipcode]}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check one independent public US business record. No Places inputs.")
    for flag in ("name", "street", "city", "source-url"):
        parser.add_argument("--" + flag, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Validate locally without API access (default).")
    mode.add_argument("--live", action="store_true", help="Allow potentially billable Parallel requests.")
    parser.add_argument("--independent", action="store_true",
                        help="I checked all inputs come from an independent public business record, separate from Google.")
    args = parser.parse_args(argv)
    try:
        outcome = check(args.name, args.street, args.city, args.source_url,
                        live=args.live, independent=args.independent)
    except (ValueError, RuntimeError) as exc:
        outcome = {"status": "error", "reason": str(exc)}
    print(json.dumps(outcome, ensure_ascii=False))
    return {"candidate": 0, "dry_run": 0, "abstain": 1, "error": 2}[outcome["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
