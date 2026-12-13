"""Official traffic service directory. No external requests or case evidence."""
from collections import Counter
from html import escape
import re

# Each agency's retention statement applies only to its own traffic service.
# Caltrans publishes its retention notice at the top of the camera list.
_CALTRANS = "https://cwwp2.dot.ca.gov/vm/streamlist.htm"
_SOURCES = {
    "NY": dict(
        agency="NYC DOT", region="New York City",
        url="https://webcams.nyctmc.org/map",
        access="The map shows frequently updated traffic images across the five boroughs.",
        retention="NYC DOT does not record its traffic feeds. Other operators may have different policies.",
        policy_url="https://www.nyc.gov/html/dot/html/motorist/atis.shtml",
    ),
    "CA": dict(
        agency="Caltrans", region="California",
        url=_CALTRANS,
        access="The state highway list links to live video by route and county.",
        retention="Caltrans does not retain or archive traffic video or still images.",
        policy_url=_CALTRANS,
    ),
    "IA": dict(
        agency="Iowa DOT", region="Iowa",
        url="https://511ia.org/",
        access="Iowa 511 shows current images and video on interstates, US routes and state highways.",
        retention="Iowa DOT keeps video for 7 days where recording is supported. Older clips may exist if someone previously requested them.",
        policy_url="https://iowadot.gov/travel-tools/iowa-511/traffic-camera-video-requests",
    ),
}
_POSTAL = re.compile(r"\b([A-Z]{2})\s+\d{5}(?:-\d{4})?(?:,?\s+USA?)?\s*$", re.I)


def _states(state):
    # Use postal suffixes only. A state match says nothing about local coverage.
    counts = Counter()
    for item in state.get("addresses") or ():
        address = item.get("address") if isinstance(item, dict) else None
        if isinstance(address, str) and (match := _POSTAL.search(address)):
            counts[match[1].upper()] += 1
    return counts


def directory(state: dict) -> list[dict]:
    """Rank general links by candidate address state, retaining other options."""
    counts = _states(state)
    return [_SOURCES[code].copy() for code in sorted(_SOURCES, key=lambda key: -counts[key])]


_STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#eeeee8;color:#191b19;font:15px/1.45 "Helvetica Neue",Arial,sans-serif}
main{max-width:900px;background:white;margin:24px auto;padding:36px;box-shadow:0 2px 16px #17191812}
header,nav{display:flex;justify-content:space-between;align-items:center;gap:12px}
header{background:#191b19;color:white;padding:13px 18px}
header strong{font-size:23px;letter-spacing:-.055em;border-left:4px solid #ff692f;padding-left:10px}
header span,small,dt{font:600 11px/1.4 Menlo,Consolas,monospace;letter-spacing:.06em;text-transform:uppercase}
header span{text-align:right;color:#e5e4dc}
h1,h2,p,dl,dd{margin:0}
h1{font-size:30px;line-height:1.13;letter-spacing:-.04em;margin:24px 0 9px}
h2{font-size:21px;letter-spacing:-.025em}
p{color:#50534e;max-width:75ch;margin-bottom:18px}
section{border-top:1px solid #cccfc7;padding:21px 0;display:grid;grid-template-columns:1fr 2.7fr;gap:16px;break-inside:avoid}
small{color:#8e330e}
dl{display:grid;grid-template-columns:1fr 1.2fr;gap:22px}
dt{color:#50534e;margin-bottom:5px}
nav{margin-top:12px;justify-content:flex-start;flex-wrap:wrap;gap:10px 22px}
a{color:#79300f;text-underline-offset:3px;font-weight:600;font-size:14px}
a:focus-visible{outline:3px solid #ff692f;outline-offset:4px}
footer{border-top:1px solid #cccfc7;padding-top:15px;font-size:13px;color:#50534e}
@media(max-width:680px){main{margin:0;padding:16px}section,dl{grid-template-columns:1fr;gap:12px}h1{font-size:26px}}
@media print{body,main{background:white;margin:0;padding:0;box-shadow:none}header,header span{color:#191b19}}
"""


def _section(source):
    agency, region = escape(source["agency"]), escape(source["region"])
    def link(url, label):
        return (f'<a target="_blank" rel="noopener noreferrer" href="{escape(url)}" '
                f'aria-label="{agency} · {label}">{label} ↗</a>')
    same_page = source["url"] == source["policy_url"]
    links = link(source["url"], "Camera list and policy" if same_page else "Traffic map")
    if not same_page:
        links += link(source["policy_url"], "Recording policy")
    return f"""<section>
    <div><small>{region}</small><h2>{agency}</h2></div>
    <div><dl>
      <div><dt>Current views</dt><dd>{escape(source["access"])}</dd></div>
      <div><dt>Past footage</dt><dd>{escape(source["retention"])}</dd></div>
    </dl><nav aria-label="{agency} resources">{links}</nav></div>
    </section>"""


def render(state: dict) -> str:
    """Render links only. Case addresses and coordinates stay out of the HTML."""
    matched = _states(state).keys() & _SOURCES.keys()
    intro = ("Agencies in states found in the address suggestions appear first."
             if matched else "This general directory lists selected US agencies.")
    sections = "".join(_section(source) for source in directory(state))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Sightline · Public traffic sources</title><style>{_STYLE}</style></head>
<body><main><header><strong>Sightline</strong><span>Swans / Reference</span></header>
<h1>Public traffic sources</h1>
<p>{intro} A listing does not establish coverage of the crash site or confirm that a recording exists.</p>
{sections}
<footer>Official links open in a new tab. Sightline does not collect footage or include these links in the evidence report.</footer>
</main></body></html>"""
