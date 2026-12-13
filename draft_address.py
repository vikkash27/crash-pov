"""Read-only address drafts from cached local frontage hints. No lookups or decisions."""

import re
from urllib.parse import urlsplit

import frontage
from engine import box_pixels, postal, text


_HOSTS = {
    "US DOT National Address Database": "services.arcgis.com",
    "LA County CAMS": "services.arcgis.com",
    "DataSF Enterprise Addressing System": "data.sfgov.org",
    "© OpenStreetMap contributors via Photon": "www.openstreetmap.org",
}


def _blocked(reason):
    return dict(address="", reason=reason, source_url="", box=[])


def for_frame(case, fid):
    """Suggest one address for review. The box marks digits, never the fixture."""
    with case.lock:
        frame = case.frames.get(fid) if isinstance(fid, str) else None
        if case.mode != "live" or case.cancel.is_set() or not frame:
            return _blocked("Choose a photo from the current live search.")
        if frame.get("source") not in ("KartaView", "Wikimedia Commons"):
            return _blocked("This photo is outside the public frontage check.")
        records = case.addr
        if not records:
            return _blocked("No public address records are available for comparison.")
        if getattr(records, "partial", False):
            return _blocked("Address coverage is partial. Another property may share the number.")

        # A second scan may see the same pixels. Never choose between conflicting
        # scans, several buildings in one photo or repeated sightings of a number.
        hint = None
        for cache in ("_second_look_hints", "_grounding_hints"):
            rows = getattr(case, cache, {}).get(fid, [])
            if not rows:
                continue
            if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
                return _blocked("The photo lacks a single unambiguous building number.")
            if hint is not None and hint != rows[0]:
                return _blocked("The photo checks disagree on the building number or its location.")
            hint = rows[0]
        if hint is None:
            return _blocked("No readable building number matched a public address. Check the frontage manually.")

        number = hint.get("matched_number")
        if not isinstance(number, str) or not re.fullmatch(r"[1-9][0-9]{1,4}", number):
            return _blocked("The building number could not be verified.")
        # Count even incomplete rows and numbered suffixes before trusting the
        # cached label. Distance, heading and business listings never break ties.
        prefix = re.compile(r"^" + number + r"(?![0-9])")
        matches = [row for row in records if isinstance(row, dict)
                   and prefix.match(text(row.get("address")))]
        if len(matches) > 1:
            return _blocked("Multiple public records share this building number. Check the street and unit.")
        if not matches or matches[0]["address"] != hint.get("address"):
            return _blocked("The number and address do not match a current public record.")
        row = matches[0]
        if "distance" in row and (type(row["distance"]) not in (int, float)
                                  or not 0 <= row["distance"] <= 100):
            return _blocked("The public record is outside the 100 m search or has an invalid distance.")
        address = row["address"]
        if (row.get("complete") is not True or address != text(address, 220)
                or not postal(address) or any(c in address for c in "<>;@")):
            return _blocked("The public record lacks a complete usable postal address.")
        source = row.get("source")
        if not isinstance(source, str) or source not in _HOSTS:
            return _blocked("The address source is outside the trusted public records.")
        if number not in frontage._candidates(matches):
            return _blocked("This number does not qualify for a frontage match.")
        if 1900 <= int(number) <= 2099:
            street = address.partition(",")[0].partition(" ")[2]
            if hint.get("matched_street") != street:
                return _blocked("A possible year needs the full matching street on the same line.")
        url = row.get("source_url") or ""
        if url:
            try:
                parsed = urlsplit(url)
                if (parsed.scheme != "https" or parsed.netloc != _HOSTS[source]
                        or text(url, 2048) != url):
                    raise ValueError
            except (ValueError, TypeError, AttributeError):
                return _blocked("The source link does not match the public address provider.")
        try:
            box = hint["box"]
            if not isinstance(box, (list, tuple)) or any(type(v) is not int for v in box):
                raise ValueError
            box = box_pixels(box, frame["width"], frame["height"])
        except (KeyError, ValueError):
            return _blocked("The building number could not be located inside this photo.")
        return dict(address=address, source_url=url, box=box,
                    reason=f"Building number {number} in the photo matches one {source} record. "
                           "Check that the number and fixture belong to the same premises.")
