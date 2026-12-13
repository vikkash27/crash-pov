"""Printable, self-contained photographic evidence. No I/O except in-memory JPEG reads."""
from base64 import b64encode
from html import escape
from io import BytesIO
from math import ceil, floor
import re
from urllib.parse import unquote, urlsplit

from PIL import Image


def canonical(address: str) -> str:
    """Normalize case and spacing while preserving unit, street and ZIP distinctions."""
    return re.sub(r"\s*,\s*", ", ", " ".join((address or "").split())).casefold()


_CONTACT = re.compile(r"[^\s<>@]+@[^\s<>@]+|(?<!\d)(?:\+?1[ .-]?)?\(?[2-9]\d\d\)?[ .-]?\d{3}[ .-]?\d{4}(?!\d)")
_EMAIL = re.compile(r"[^\s<>@/?#&=]+@[^\s<>@/?#&=]+\.[A-Za-z]{2,}")
_RESTRICTED = re.compile(r"google(?:maps|usercontent|apis)?\b|goo\.gl\b|gstatic\.com", re.I)


def _text(value):
    return escape(_CONTACT.sub("[contact omitted]", str(value or "")))


def _safe_url(url):
    url = (url or "").strip()
    try:
        parts = urlsplit(url)
        if (parts.scheme in ("http", "https") and parts.hostname and parts.username is None
                and parts.password is None
                and not re.search(r'[\s\x00-\x1f"<>\\]', url)
                and not _EMAIL.search(unquote(url)) and not _RESTRICTED.search(unquote(url))
                # Photo IDs in a path look like phone numbers. Screen only the query and fragment for those.
                and not _CONTACT.search(unquote(parts.query + " " + parts.fragment))):
            return url
    except ValueError:
        pass
    return ""


def _link(url, label=None):
    url = _safe_url(url)
    if not url:
        return _text(label)
    return f'<a href="{escape(url)}" rel="noreferrer">{escape(url) if label is None else _text(label)}</a>'


_STYLE = """
@page{margin:12mm}
*{box-sizing:border-box}
body{margin:0;background:#eeeee8;color:#191b19;font:15px/1.4 "Helvetica Neue",Arial,sans-serif;overflow-wrap:anywhere}
main{max-width:900px;margin:auto}
article{padding:36px;background:white;margin:24px auto;box-shadow:0 2px 16px #17191812}
header,footer,.head,.by{display:flex;align-items:center;justify-content:space-between;gap:12px}
header{background:#191b19;color:white;padding:13px 18px}
header strong{display:flex;align-items:center;gap:9px;font-size:23px;letter-spacing:-.055em}
header span{color:#e5e4dc}
.head{color:#8e330e;margin:22px 0 7px}
small,.head,header span,figcaption{font:600 11px/1.3 Menlo,Consolas,monospace;letter-spacing:.06em;text-transform:uppercase}
h1,p,figure,blockquote{margin:0}
h1{font-size:30px;line-height:1.13;letter-spacing:-.04em}
.trail{border-left:3px solid #ff692f;background:#f7f6f1;padding:9px 13px;margin-top:14px;
  break-inside:avoid;break-after:avoid;font-size:13px;color:#50534e}
.trail small{color:#8e330e}.trail p{margin-top:4px}
.trail a{font-weight:550}.trail b{color:#191b19}
figure:target{outline:2px solid #ff692f;outline-offset:3px}
section{padding:18px 0;border-top:1px solid #cccfc7;break-inside:avoid}
section:first-of-type{margin-top:17px}
.pair{display:grid;grid-template-columns:1.7fr 1fr;gap:12px}
figure{min-width:0}
figure svg{width:100%;height:280px;display:block;background:#f4f3ed}
figcaption{margin-bottom:6px;color:#5e605a;font-weight:500}
.by{margin:13px 0 8px;font-size:13px}
.by b{color:#8e330e}.by span{white-space:nowrap}
blockquote{border-left:3px solid #ff692f;padding:10px 14px;background:#f7f6f1;white-space:pre-line}
aside{color:#50534e;font-size:13px;margin-top:11px}
aside b{color:#191b19}
a{color:#79300f;text-underline-offset:2px}
footer{border-top:1px solid #cccfc7;padding-top:14px;color:#51544e;font-size:13px}
.zero{margin:15px 0 40px;max-width:65ch}
@media screen and (max-width:650px){
article{padding:15px;margin:0 0 16px}h1{font-size:24px}
header span{text-align:right}.head,.by{flex-wrap:wrap;gap:5px}
.pair{grid-template-columns:1fr}figure svg{height:auto;max-height:60vh}
}
@media print{
*{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body,main,article{margin:0;padding:0;max-width:none;background:white;box-shadow:none}
article+article{break-before:page}
header{padding:2mm 4mm}header strong{font-size:15pt}
.head{margin:4mm 0 1.5mm}h1{font-size:18pt}
.trail{font-size:8.5pt;padding:1.5mm 3mm;margin-top:2.5mm;line-height:1.25}
.trail small{font-size:8pt}.trail p{margin-top:.6mm}figure:target{outline:none}
section,section:first-of-type{margin:0;padding:3.5mm 0}
section:first-of-type{margin-top:3mm}
figure svg{height:83mm}
.by,aside,footer{font-size:9pt}footer{padding-top:2.5mm}
blockquote{font-size:11pt;padding:2mm 3mm}
.single section{display:grid;grid-template-columns:58mm minmax(0,1fr);gap:5mm}
.single .pair{display:contents}
.single figure:first-child{grid-column:1/-1}
.single figure:first-child svg{height:102mm}
.single figure:last-child svg{height:57mm}
.single .by{margin-top:0}
.multi figure svg{height:42mm}
.multi .by,.multi aside{margin:1.6mm 0}
.multi blockquote{font-size:9pt;padding:1mm 2mm}
.dense section{display:grid;grid-template-columns:1.05fr 1fr;gap:3mm;padding:2.5mm 0}
.dense .pair{gap:1mm;grid-template-columns:1.4fr 1fr}
.dense figure svg{height:37mm}
.dense .by,.dense aside,.dense blockquote{font-size:8pt;line-height:1.25}
.dense .by{margin-top:0}.dense figcaption{font-size:7pt}
}
"""

# A repeated blade motif matches the application's aperture mark.
_MARK = ('<svg width="28" height="28" viewBox="0 0 36 36" aria-hidden="true" fill="#ff692f">' +
         ''.join(f'<path transform="rotate({a} 18 18)" d="M1 16.5A17 17 0 0 1 9 3.6l7.5 12.9Z"/>'
                 for a in range(0, 360, 60)) +
         '<circle cx="18" cy="18" r="6.6" fill="#191b19"/><circle cx="18" cy="18" r="3.2"/></svg>')


def _box(coords, width, height):
    try:
        x, y, right, bottom = map(float, coords)
        if 0 <= x < right <= width and 0 <= y < bottom <= height:
            return floor(x), floor(y), ceil(right), ceil(bottom)
    except (TypeError, ValueError, OverflowError):
        pass
    return None


def _views(frame_id, size, box, index):
    """Use the same JPEG twice. A clip path limits the detail to the crop even when letterboxed."""
    width, height = size
    x, y, right, bottom = box
    w, h = right - x, bottom - y
    side = max(w, h) * 2
    left = max(0, min(width - side, (x + right - side) // 2))
    top = max(0, min(height - side, (y + bottom - side) // 2))
    cw, ch = min(width, side), min(height, side)
    outline = ''.join(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="none" '
                      f'stroke="{color}" stroke-width="{sw}" vector-effect="non-scaling-stroke"/>'
                      for color, sw in (("#151515", 4), ("#ff692f", 2)))
    return f"""
    <div class="pair">
      <figure id="figure-{index:02}"><figcaption>{index:02} / Full frame · {width} × {height} px</figcaption>
        <svg role="img" aria-label="Full frame with the camera outlined" viewBox="0 0 {width} {height}">
          <use href="#{frame_id}"/>{outline}</svg></figure>
      <figure><figcaption>Camera crop · {cw} × {ch} px</figcaption>
        <svg role="img" aria-label="Unmarked close-up of the camera" viewBox="{left} {top} {cw} {ch}">
          <clipPath id="clip{index}"><rect x="{left}" y="{top}" width="{cw}" height="{ch}"/></clipPath>
          <use href="#{frame_id}" clip-path="url(#clip{index})"/></svg></figure>
    </div>"""


def _trail(hits, start):
    """Index only this premises' printable figures. A source URL is not a camera ID."""
    sources = {}
    for index, (ref, _, _, frame, _) in enumerate(hits, start):
        url = _safe_url(frame.get("source_url"))
        # Keep query identifiers (e.g. Commons curid), ignore page fragments.
        # Missing links can only be grouped within the same displayed frame.
        key = url.partition("#")[0] if url else ref
        sources.setdefault(key, []).append((index, ref, frame, url))

    rows = []
    for entries in sources.values():
        _, _, first, url = entries[0]
        figures = ", ".join(f'<a href="#figure-{i:02}">Fig. {i:02}</a>' for i, *_ in entries)
        dates = dict.fromkeys(_text(frame.get("date")) or "Date unknown" for _, _, frame, _ in entries)
        source = _link(url, first.get("source") or "Photo source") if url else "Source link unavailable"
        repeat = ""
        if len(entries) > 1:
            same_frame = len({ref for _, ref, _, _ in entries}) == 1
            repeat = " · Crops from one frame" if same_frame else " · Shared source link"
        rows.append(f'<p>{figures} · {", ".join(dates)} · {source}{repeat}</p>')

    total = len(hits)
    links = sum(bool(entries[0][3]) for entries in sources.values())
    return (f'<div class="trail"><small>Evidence trail</small> · <b>{total} '
            f'{"figure" if total == 1 else "figures"} · {links} '
            f'{"source link" if links == 1 else "source links"}</b>{"".join(rows)}'
            '<p>Grouped by address only. Camera identity, ownership and field of view remain unverified.</p></div>')


def _finding(index, ref, size, box, frame, item):
    model = item.get("model")
    if model == "Manual" and item.get("refined_from") and item.get("proposed_by"):
        origin = f"Model suggestion · {_text(item['proposed_by'])} · Reviewer refined and confirmed"
    elif model == "Manual":
        origin = "Reviewer marked and confirmed"
    elif model:
        origin = f"Model suggestion · {_text(model)} · Reviewer confirmed"
    else:
        origin = "Reviewer confirmed"
    license_link = _link(frame.get("license_url"), frame.get("license") or "License unavailable")
    source = _link(frame.get("source_url")) or "Source URL unavailable"
    modified = _text(frame.get("modification"))
    changes = (modified + " · " if modified else "") + "Outline and crop added"
    date = _text(frame.get("date")) or "Capture date unknown"
    address_source = item.get("address_source")
    address_link = (_link(item.get("address_url"), address_source) if address_source else "Reviewer")
    if "OpenStreetMap" in (address_source or ""):
        address_link += ' · ' + _link('https://www.openstreetmap.org/copyright', 'ODbL')
    check = item.get("property_check") or {}
    if check.get("status") == "street_match":
        address_link += ' · ' + _link(check.get("source_url"), "West Kite street match (ZIP and unit unchecked)")
    elif check.get("status") == "no_exact_match":
        address_link += " · No exact West Kite match. Check the original public record."
    elif check.get("status") == "unavailable":
        address_link += " · West Kite unavailable"
    return f"""
    <section>{_views(ref, size, box, index)}
      <div>
        <div class="by"><b>{origin}</b><span>{date}</span></div>
        <blockquote>“{_text(item['proof'])}”</blockquote>
        <aside><p>Address source · {address_link}</p>
        <b>{_text(frame.get('source')) or 'Public image'}</b> · {_text(frame.get('credit')) or 'Credit unavailable'} · {license_link}
        <p>{source}</p><p>{changes}</p></aside>
      </div>
    </section>"""


def superseded() -> str:
    """Shown when a report tab outlives its case. It holds no case data."""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sightline · Report closed</title><style>{_STYLE}</style></head>
<body><main><article><header><strong>{_MARK}Sightline</strong><span>Swans / Camera evidence</span></header>
<h1 style="margin-top:22px">This report is no longer available</h1>
<p class="zero">A new search replaced the case this report belonged to. Reports are not stored.
Save or print a report before starting another search.</p>
<p class="zero"><a href="/">Return to the current search</a></p></article></main></body></html>"""


def _select(state, images):
    """The one filter for what prints: (frame, detection, size, box) in print order, and the omitted count."""
    frames = (state.get("frames") or []) if state.get("mode") == "live" else []
    hits, skipped = [], 0
    for frame in frames:
        items = [d for d in frame.get("detections", []) if d.get("status") == "confirmed"]
        if not items:
            continue
        raw = images.get(frame.get("id"))
        attribution = " ".join(str(frame.get(k, "")) for k in ("source", "source_url", "credit", "license"))
        if (not raw or _RESTRICTED.search(unquote(attribution))
                or re.fullmatch(r"street\s*view", frame.get("source") or "", re.I)):
            skipped += len(items)
            continue
        try:
            with Image.open(BytesIO(raw), formats=("JPEG",)) as image:
                size = image.size
                if size != (frame.get("width"), frame.get("height")):
                    raise ValueError("Frame dimensions changed")
                image.verify()
        except (OSError, TypeError, ValueError, Image.DecompressionBombError):
            skipped += len(items)
            continue
        kept = []
        for item in items:
            box = _box(item.get("box"), *size)
            address = " ".join((item.get("address") or "").split())
            proof = (item.get("proof") or "").strip()
            info = f"{address} {proof} {item.get('address_source', '')} {item.get('address_url', '')}"
            if not (box and address and proof) or _RESTRICTED.search(info):
                skipped += 1
                continue
            kept.append((frame, item, size, box))
        # A confirmed refinement replaces the confirmed proposal it was drawn from. One camera prints once.
        refined = {item.get("refined_from") for _, item, _, _ in kept} - {None, ""}
        hits += [hit for hit in kept if hit[1].get("id") not in refined]
    order = {}
    for _, item, _, _ in hits:
        order.setdefault(canonical(item["address"]), len(order))
    hits.sort(key=lambda hit: order[canonical(hit[1]["address"])])
    return hits, skipped


def reportable(state: dict, images: dict[str, bytes]) -> list[tuple[dict, dict]]:
    """(frame, detection) pairs exactly as render() prints them, premises by premises."""
    return [(frame, item) for frame, item, _, _ in _select(state, images)[0]]


def render(state: dict, images: dict[str, bytes]) -> str:
    """Render only confirmed live findings that can be tied to an embedded frame."""
    live = state.get("mode") == "live"
    frames = (state.get("frames") or []) if live else []
    hits, skipped = _select(state, images)
    groups, refs, definitions = {}, {}, []
    for frame, item, size, box in hits:
        ref = refs.get(frame.get("id"))
        if not ref:
            ref = refs[frame.get("id")] = f"photo{len(refs)}"
            data = b64encode(images[frame.get("id")]).decode("ascii")
            definitions.append(f'<image id="{ref}" width="{size[0]}" height="{size[1]}" href="data:image/jpeg;base64,{data}"/>')
        groups.setdefault(canonical(item["address"]), []).append((ref, size, box, frame, item))

    progress = "Search in progress · " if live and state.get("running") else ""
    lat, lng = state.get("lat"), state.get("lng")
    location = f"Crash site · {lat:.6f}, {lng:.6f}" if live and None not in (lat, lng) else ""
    header = f'<header><strong>{_MARK}Sightline</strong><span>Swans / Camera evidence</span></header>'
    footer = "<footer>A visible camera does not establish that it was operating, captured the incident or retained footage.</footer>"
    if skipped:
        noun = "finding" if skipped == 1 else "findings"
        footer += f'<small>{skipped} incomplete or ineligible {noun} omitted</small>'
    pages = []
    index = 0
    for number, hits in enumerate(groups.values(), 1):
        address = _text(" ".join(hits[0][-1]["address"].split()))
        layout = "multi dense" if len(hits) > 2 else "multi" if len(hits) == 2 else "single"
        trail = _trail(hits, index + 1)
        sections = []
        for hit in hits:
            index += 1
            sections.append(_finding(index, *hit))
        pages.append(f'<article class="{layout}">{header}<div class="head"><span>{progress}{location}</span>'
                     f'<span>Premises {number:02} / {len(groups):02}</span></div>'
                     f'<h1>{address}</h1>{trail}{"".join(sections)}{footer}</article>')
    if not pages:
        if state.get("mode") == "sample":
            message = "Sample images are for practice. Run a live search to produce an evidence report."
        elif not live:
            message = "Start a live search and review the street images."
        else:
            noun = "frame" if len(frames) == 1 else "frames"
            message = f"{len(frames)} {noun} available. No confirmed premises with eligible image evidence to show."
        pages.append(f'<article>{header}<div class="head">{progress}{location}</div>'
                     f'<h1>No reportable premises</h1><p class="zero">{message}</p>{footer}</article>')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'">
<title>Sightline · Camera evidence</title><style>{_STYLE}</style></head>
<body><svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>{''.join(definitions)}</defs></svg>
<main>{''.join(pages)}</main></body></html>"""
