# Independent public business candidates

Call `open_business.lookup(lat, lng)` once per user-initiated search. It needs only the existing `requests` dependency. No credentials, cache, outreach or app state. It returns a list of dictionaries ordered by distance in metres.

## Data and attribution

Both Esri-hosted North American point layers are replicas of OpenStreetMap. See the [Shops item](https://www.arcgis.com/home/item.html?id=2191257ce798459e9f649dba3c3f86ea) and [Amenities item](https://www.arcgis.com/home/item.html?id=d3e9c2f8cdcd41f38e64b54c3a9a1c74). Both item notices specify the Open Database License and credit OpenStreetMap contributors.

Display [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) next to these results. Keep the link to each public node. Preserve the attribution and [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) notices when distributing data, including any applicable share-alike obligations. The module exposes `ATTRIBUTION`, `ATTRIBUTION_URL` and `LICENSE_URL`. Keep this dataset separate from the Places panel.

## Coverage and safe use

- The first query selects named shops within a 100 m circle. A second query for selected commercial amenities runs only if the first fails or yields no usable businesses. Each is capped at 80 point features with a 2.5-second connect timeout and 4-second read timeout. There are no retries. The public layers have no guaranteed uptime.
- The module recalculates distances, excludes points beyond 100 m and deduplicates by node ID. Individual branches can share a name or street. Two nodes for the same outlet can still appear. Businesses mapped only as building outlines, untagged stores and stale records are sources of error.
- A row contains `name`, `address`, `phone`, `website`, `email`, `source`, `source_url`, `distance` and `complete`. The address uses only that node's fields and retains the unit when present. The phone and website retain source formatting after basic syntax checks. Email is blank because these views do not supply it. Completeness requires the postal fields, phone and website. It says nothing about whether the business is still there.
- Open the node to verify the business and the address before enrichment. Only use a clearly public commercial listing. Check the address on the official branch page independently. A partial address, nearby point, shared building or matching brand alone is insufficient. Never forward proprietary listing data, case notes or private details. The ArcGIS query receives the search coordinates. Use practice or authorised public locations.
- An empty list means neither layer supplied eligible rows. A provider failure without usable rows raises `RuntimeError`. Never interpret empty coverage as evidence that the area has no shops.

## Checks

Run `python3 -B -m unittest -v test_open_business` offline. Test data are synthetic.

In a manual practice check on 13 December 2026 the lookup returned 18 Times Square candidates with 6 sites, 4 phones and 3 complete rows in 0.61 s. LA Koreatown returned 5 candidates with 1 site, no phones and no complete rows in 1.11 s. A residential San Francisco search returned no eligible points in 1.05 s. These are field counts from single runs. No contact or branch was independently confirmed.
