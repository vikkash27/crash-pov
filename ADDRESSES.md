# Postal address review

`addresses.lookup(lat, lng)` returns complete address candidates within 100 metres of the crash, nearest first. The coordinates identify public address points. The distance is measured from the crash site in metres.

`addresses.lookup_extended(lat, lng)` is a separate US DOT NAD search for **address hints only**. Use it when an identifiable building in the photo may have an address point just outside the usual circle. It returns only points more than 100 m and at most 150 m away, using the unrounded distance from the input coordinate. It has the same list and `.partial` contract, with no fallback providers. Keep these hints separate from 100 m counts. The photo and business searches retain their original radius. Confirm the building and postal city independently before using an extended hint.

**Check `rows.partial` even when the list is empty.** The result is a list subclass. The flag stays true if a source fails, even when a fallback returns rows. It also flags a known ArcGIS truncation or a possible cutoff at DataSF’s 1,000-row or Photon’s 50-row limit, before filtering and deduplication. A successful DataSF retry recovers the same search area. A normal empty response alone leaves the flag false. Neither state guarantees exhaustive coverage. The engine exposes the flag separately as `addresses_partial` because the JSON array contains only address records.

**A reviewer must identify the building.** Compare a readable door number or branch-specific storefront against the linked source and the wider photo. Check the postal city, ZIP and any required unit independently. Keep ambiguous premises in review. A record marked `complete` contains number, street, city, state and a formatted ZIP. Deliverability and camera ownership remain unverified.

`addresses.rank(rows, view_lat, view_lng, heading=None)` returns up to ten choices. With no heading it prioritises distance to the photographer. For a known viewing direction in degrees clockwise from north, it adds up to 60 metres of ranking penalty for points behind the view. A panorama's travel heading may differ from the direction of the crop. Pass the crop direction when available, otherwise omit heading. Ranking leaves each row's crash distance intact. The full list remains available for manual selection.

## Sources and limitations

**Check the postal city before mailing.** For a three-letter uppercase NAD postal city, a longer single-word incorporated municipality on that same feature can supply the suggested spelling. It must begin with those exact letters and agree with the census place if present. Such rows retain `postal_city_original` and `city_source` alongside the record link. The municipality and postal city can differ, even with a shared prefix. Check [USPS ZIP Code Lookup](https://tools.usps.com/zip-code-lookup.htm?byaddress=) manually if uncertain. Missing or conflicting evidence leaves the original city in place. This rule makes no external ZIP query and does not change the 100 m radius.

1. The [US DOT National Address Database](https://www.transportation.gov/gis/national-address-database) is queried through its [ArcGIS address layer](https://services.arcgis.com/xOi1kZaI0eWDREZv/arcgis/rest/services/Address_Points_from_National_Address_Database_view/FeatureServer/0). The query requests postal fields, geometry, record ID and lifecycle. It skips proposed, potential and retired addresses and reads up to three pages of 1,000 records each. A later page failure preserves earlier results.
2. If there are no usable national results, the [San Francisco Enterprise Addressing System](https://data.sfgov.org/d/3mea-di5p) or [Los Angeles County CAMS](https://cams-lacounty.hub.arcgis.com/) is tried in its local region. DataSF gets a single shorter box query after a timeout. The local distance check applies to every response.
3. If government sources yield no usable rows, [Photon](https://github.com/komoot/photon/blob/master/docs/api-v1.md) requests up to 50 nearby house records. Display [© OpenStreetMap contributors, ODbL](https://www.openstreetmap.org/copyright) with those results. The [public demo](https://github.com/komoot/photon#demo-server) is for occasional searches. Use a dedicated service before scaling.

The lookup omits apartment numbers and consolidates repeated building addresses. Different house numbers that share a point remain separate choices. The shortlist gives priority to distinct points, rounded to six decimal places. An empty result means that no usable address was returned. A provider may be offline or lack local coverage. Coordinates are sent to the applicable public services. The module does not store results or request contacts, names of residents or owners.

## Rehearsal on 13 December 2026

One complete live run of the lookup, with one coordinate submitted at a time. These are public test locations, separate from the partner's evaluation.

| Test location | Latitude, longitude | Source | Candidates | Distinct points | Elapsed |
| --- | --- | --- | ---: | ---: | ---: |
| Times Square | 40.7580, -73.9855 | US DOT | 19 | 19 | 0.64 s |
| Painted Ladies | 37.7763, -122.4327 | DataSF | 64 | 47 | 2.21 s |
| Chicago | 41.8924, -87.6244 | US DOT | 17 | 17 | 0.49 s |
| Hollywood | 34.1016, -118.3387 | LA County | 50 | 50 | 1.35 s |
| Oakland | 37.8044, -122.2712 | Photon | 22 | 20 | 0.81 s |

All five locations supplied ten ranked choices. These counts measure field presence and point diversity. No ground truth was supplied for coverage or correctness. In a separate run a DataSF timeout led to 46 Photon candidates at 28 points. At least one Photon ZIP conflicted with DataSF for the same street number. This prompted the bounded city retry, which returned the same 64 in-radius candidates when the box query was tested separately.

Run the offline checks from this folder with `python3 -m unittest -v test_addresses`. They use synthetic records and make no network calls.
