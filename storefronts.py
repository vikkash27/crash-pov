"""Interactive review of independently public storefronts within 100 m.

Run `python3 -B storefronts.py` for a public lookup, or add --provider with
linkup, parallel or tavily to offer one optional paid check. Enter coordinates at
the prompt. Use only authorised public locations. No case files or exports.
"""
import argparse
import math
import re
import unicodedata
from urllib.parse import urlsplit

if __package__:
    from . import open_business, web_sources
else:
    import open_business
    import web_sources


_MAX_STORES = 80
_MAX_SOURCES = 3


def _plain(value):
    """Avoid terminal control sequences in provider-supplied text."""
    if not isinstance(value, str) or any(unicodedata.category(c).startswith("C") for c in value):
        return ""
    return value.strip()


def _eligible(row):
    if not isinstance(row, dict) or row.get("source") != open_business.ATTRIBUTION:
        return False
    distance = row.get("distance")
    return bool(_plain(row.get("name")) and type(distance) in (float, int)
                and 0 <= distance <= 100 and re.fullmatch(
                    r"https://www\.openstreetmap\.org/node/[1-9][0-9]{0,18}",
                    _plain(row.get("source_url"))))


def _public_site(value):
    try:
        url = urlsplit(value)
        if (url.scheme in {"http", "https"} and url.hostname and "@" not in url.netloc
                and not re.search(r"[\s\\]", value)):
            # Avoid exposing session identifiers or access tokens in query strings.
            return url._replace(query="", fragment="").geturl()
    except ValueError:
        pass
    return ""


def _show(number, row):
    print(f"\n{number:2}. {_plain(row['name'])}  ·  {row['distance']:.1f} m")
    for field in ("address", "phone", "email", "website"):
        value = _plain(row.get(field))
        if field == "website":
            value = _public_site(value)
        if field == "address" and value:
            try:
                web_sources._inputs(row["name"], value)
            except ValueError:
                value += "  [check name or postal fields before enrichment]"
        print(f"    {field.capitalize():8} {value or 'Missing'}")
    print("    Source  ", _plain(row["source_url"]))


def _enrich(row, provider):
    name, address = _plain(row["name"]), _plain(row.get("address"))
    try:
        # Use the provider's own offline preflight. Do not infer or rewrite units.
        web_sources._inputs(name, address)
    except ValueError:
        print("The store name or full postal address is missing or unsupported. No search sent.")
        return 1
    limit = 2 if provider == "tavily" else 1
    print(f"\nOnly the displayed business name and address will go to {provider}.")
    noun = "request" if limit == 1 else "requests"
    print(f"One check can use up to {limit} billable {noun} and show up to {_MAX_SOURCES} sources.")
    answer = input("After checking the linked source, type INDEPENDENT to confirm a public "
                   "business, no Google or personal data, and approve this paid check. Enter to skip > ")
    if answer.strip() != "INDEPENDENT":
        print("Skipped. No paid search sent.")
        return 0
    try:
        results = web_sources.search(name, address, provider=provider, independent=True)
    except (RuntimeError, ValueError, OSError):
        print("Provider check failed. Check server configuration or provider availability.")
        return 2
    seen = set()
    for item in results[:_MAX_SOURCES]:
        if not isinstance(item, dict) or item.get("address_match") is not True:
            continue
        url, excerpt = _plain(item.get("url")), _plain(item.get("excerpt"))
        if not excerpt or not re.fullmatch(r"https://[a-zA-Z0-9.-]+(?:/[a-zA-Z0-9_./-]*)?", url) or url in seen:
            continue
        seen.add(url)
        print(f"\nReview candidate {len(seen)}  ·  {url}")
        print(f"    Evidence  “{excerpt}”")
        print("    Phone    ", _plain(item.get("phone")) or "Missing")
    if not seen:
        print("No matching branch evidence returned. The original listing is unchanged.")
        return 1
    print("\nOpen each source and verify the exact branch and current phone. No listing was changed.")
    return 0


def _review(provider):
    raw = input("Public search location · latitude, longitude (Enter to cancel) > ").strip()
    if not raw:
        return 0
    try:
        lat, lng = map(float, raw.split(","))
        if not (math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
            raise ValueError
    except ValueError:
        print("Enter two decimal coordinates in latitude, longitude order.")
        return 2
    try:
        records = open_business.lookup(lat, lng)
    except (RuntimeError, ValueError, OSError):
        print("Public listings are unavailable. Coverage is unknown.")
        return 2
    print(f"\n{open_business.ATTRIBUTION}  ·  {open_business.ATTRIBUTION_URL}")
    print(f"ODbL 1.0  ·  {open_business.LICENSE_URL}")
    rows = [row for row in records[:_MAX_STORES] if _eligible(row)]
    if not rows:
        print("No eligible public storefront listings returned within 100 m.")
        return 1
    print(f"\nPublic storefronts within 100 m  ·  {len(rows)} to review")
    for i, row in enumerate(rows, 1):
        _show(i, row)
    choice = input("\nChoose a store number to review, or press Enter to finish > ").strip()
    if not choice:
        return 0
    if not re.fullmatch("[1-9][0-9]?", choice) or int(choice) > len(rows):
        print("Select a displayed store number. No paid search sent.")
        return 2
    selected = rows[int(choice) - 1]
    print("\nSelected public record · Check the source before using these details.")
    _show(int(choice), selected)
    if not provider:
        print("\nReview only. No paid provider enabled.")
        return 0
    return _enrich(selected, provider)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("linkup", "tavily", "parallel"),
                        help="Offer one optional paid check after independent review.")
    args = parser.parse_args(argv)
    try:
        return _review(args.provider)
    except (EOFError, KeyboardInterrupt):
        print("\nReview ended.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
