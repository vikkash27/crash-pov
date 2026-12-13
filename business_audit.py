"""Read-only contact checks. The result contains counts and original row indices only."""
from collections import defaultdict
import re
from unicodedata import normalize
from urllib.parse import urlsplit


_STATES = set("""
    AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN
    MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA
    WV WI WY AS GU MP PR VI
""".split())
_STREET = re.compile(r"[0-9]+(?:-[0-9]+)?[a-z]? +(?=.*[a-z])[^,<>@]+", re.I)
_SUFFIXES = {"street": "st", "avenue": "ave", "road": "rd", "drive": "dr",
             "boulevard": "blvd", "lane": "ln", "court": "ct", "place": "pl",
             "parkway": "pkwy", "highway": "hwy", "suite": "ste"}


def _clean(value):
    if not isinstance(value, str):
        return ""
    clean = " ".join(normalize("NFKC", value).split())
    return "" if clean.casefold() in {"unknown", "missing", "n/a", "none"} else clean


def _words(text):
    return re.findall(r"\w+", text.casefold().replace("’", "").replace("'", "").replace("&", " and "))


def _phone(raw):
    match = re.fullmatch(
        r"(?:\+?1[. -]?)?(\([2-9][0-9]{2}\)|[2-9][0-9]{2})[. -]?([2-9][0-9]{2})"
        r"[. -]?([0-9]{4})(?: *(?:ext\.?|x) *([0-9]+))?", raw, re.I)
    if match:
        return match[1].strip("()") + match[2] + match[3], match[4]
    return None


def _address(raw):
    """Require numbered street, city, state and ZIP. Retain every unit token in the key."""
    parts = [p.strip() for p in raw.split(",")]
    if parts[-1].upper() in {"US", "USA", "UNITED STATES"}:
        parts.pop()
    if len(parts) < 3 or not all(parts):
        return None
    city, postal = parts[-2:]
    match = re.fullmatch(r"([A-Z]{2}) (?!00000)[0-9]{5}(?:-[0-9]{4})?", postal.upper())
    if not match or match[1] not in _STATES or not any(c.isalpha() for c in city):
        return None
    if re.match(r"(?:suite|ste|unit|apt|floor)\b|#", city, re.I):
        return None
    if not any(_STREET.fullmatch(line) for line in parts[:-2]):
        return None
    tokens = _words(" ".join(parts[:-2]).replace("#", " unit "))
    return tuple(_SUFFIXES.get(t, t) for t in tokens), tuple(_words(city)), postal.upper()


def _safe_url(value):
    if not isinstance(value, str) or re.search(r"[\s\\<>\x00-\x1f\x7f]|%(?:0[ad]|00)", value, re.I):
        return False
    try:
        parsed = urlsplit(value)
        host = (parsed.hostname or "").encode("idna").decode("ascii")
        return (parsed.scheme in {"http", "https"} and parsed.username is None
                and parsed.password is None and not parsed.netloc.endswith(":")
                and parsed.port != 0 and not host.endswith((".local", ".internal", ".localhost"))
                and bool(re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host)))
    except ValueError:
        return False


def summary(rows):
    """Count complete rows and flag any incomplete or potential duplicate for review.

    Groups are exact shared keys, not transitive clusters. A row may appear in
    two groups. A duplicate flag never changes completeness or removes a row.
    """
    matches = defaultdict(list)
    review = set()
    total = complete = 0
    for i, row in enumerate(rows):
        total += 1
        if not isinstance(row, dict):
            review.add(i)
            continue
        name = tuple(_words(_clean(row.get("name"))))
        phone = _phone(_clean(row.get("phone")))
        address = _address(_clean(row.get("address")))
        for kind, key in (("phone", phone), ("address", address)):
            if name and key:
                matches[name, kind, key].append(i)
        website = row.get("website")
        email = _clean(row.get("email"))
        valid_email = re.fullmatch(r"[^@\s<>]+@[^@\s<>.]+(?:\.[^@\s<>.]+)+", email)
        safe = all(not row.get(k) or _safe_url(row[k]) for k in ("website", "source_url"))
        if (row.get("complete") is True and name and phone and address
                and safe and (website or valid_email)):
            complete += 1
        else:
            review.add(i)
    groups = sorted({tuple(group) for group in matches.values() if len(group) > 1})
    for group in groups:
        review.update(group)
    return dict(complete=complete, total=total, duplicate_groups=[list(g) for g in groups],
                needs_review=sorted(review))
