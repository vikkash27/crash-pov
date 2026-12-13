# Approximate state suggestion

**Source and display credit** — U.S. Census Bureau, [2025 Cartographic Boundary Files](https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.2025.html), States, 1:500,000. The [national KML archive](https://www2.census.gov/geo/tiger/GENZ2025/kml/cb_2025_us_state_500k.zip) was downloaded on 13 December 2026. The archive's ISO metadata permits free product and publication use with acknowledgement of the U.S. Census Bureau. Keep that credit alongside the suggestion.

Use this only as a visible, editable map hint. The Census Bureau describes these boundaries as generalised for small-scale display and cautions against using them for geocoding, precise spatial relationships or geographic analysis. Verify addresses and jurisdiction independently. Never pick a mailing recipient or rule out a neighbouring jurisdiction from this hint.

## Interface

```python
from state_hint import suggest

suggest(30.27, -97.74)  # "TX"
suggest(36.99591, -105.5)  # "" near the mapped Colorado–New Mexico line
```

The module runs offline using the Python standard library. It accepts decimal latitude then longitude and returns a two-letter abbreviation for one of the 50 states or DC. Invalid coordinates, a missing or damaged asset, no unique match or a location within roughly one kilometre of a mapped edge all return an empty string. This includes shorelines and some islands. The empty result means the user should supply or confirm the state.

The lookup first checks ring bounding boxes. A horizontal ray tests containment. Nearby segments are checked in a local plane using latitude-adjusted longitude distances, with a 1,050 m buffer. This margin is conservative and cannot guarantee accuracy against real boundaries. Positive longitudes in the western Aleutians are supported. The source has no retained rings spanning the antimeridian.

## Data and verification

| Asset | SHA-256 |
|---|---|
| Downloaded ZIP, 2,525,312 bytes | `4295a503ff47e6787adfb520ad6706557e41c2ce57ced5a134087f8e35143a02` |
| `cb_2025_us_state_500k.kml` | `96f63d84610522f2cdd558763b6a4edab3a9b5855de5161d5e178023137f6cec` |
| Derived `state_boundaries.json.gz`, 958,102 bytes | `5ebcab25d8b30138647989503ade157cc514654981fb8dc60cadd9ec05abf283` |

The local conversion extracted each placemark's `STUSPS` value and polygon exteriors, excluding AS, GU, MP, PR and VI. There were no interior rings in this release. The file retains 1,407 rings and 276,630 vertices. Coordinates are longitude followed by latitude, rounded to integers in units of 0.00001 degree. Consecutive duplicate vertices and the repeated closing vertex are omitted. Each ring is stored as `[west, south, east, north, deltas]`. The flat delta array starts with the absolute first point and alternates longitude and latitude increments. The three JSON keys are `source`, `scale` and `states`. The file uses sorted keys, compact separators and gzip level 9 with a zero timestamp.

Run `python3 -B -m unittest -v test_state_hint` from this folder to verify interior points in all 51 areas, rural locations, both sides of a border, ocean and out-of-scope points, invalid inputs and file failure behaviour. After any data refresh, recheck ring closure, holes, antimeridian crossings, byte count and digest before updating the pinned asset.
