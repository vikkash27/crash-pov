# Mapillary links for manual review

Use this optional tool when other street imagery is sparse. A reviewer opens the original photographs on Mapillary. A link alone does not establish a camera, an address or the existence of footage. It does not enter the evidence report.

## Try the viewer link without an API account

From the app directory run the following command and enter a public practice point when prompted.

```sh
MAPILLARY_REVIEW=0 python3 mapillary_views.py
```

The tool builds a map URL locally. Following it sends the location to Mapillary, which may require sign-in. Treat the URL as location data. Avoid publishing it with a case identifier.

## Optional API lookup

1. Follow [Mapillary’s setup guide](https://mapillary.github.io/mapillary-js/docs/intro/try/). [Sign in or create an account](https://www.mapillary.com/app/?login=true), then register an application in the [developer dashboard](https://www.mapillary.com/dashboard/developers).
2. Review the [current terms](https://www.mapillary.com/terms) and [API documentation](https://www.mapillary.com/developer/api-documentation/) for permission to query metadata for this purpose. Enable the lookup only if the use is permitted.
3. Copy the application's **Client Access Token** to the server environment as `MAPILLARY_TOKEN` or add a single `MAPILLARY_TOKEN=` line with its value in the private `.env.local` beside the module. Keep it out of chat, logs, screenshots, Git and the browser. The tool requires no client secret or user access token.
4. Enable the lookup for one invocation with the following command. Set `MAPILLARY_REVIEW=1` in the process environment only. A token on its own leaves the lookup disabled.

```sh
MAPILLARY_REVIEW=1 python3 mapillary_views.py
```

The lookup sends one geographic bounding box to the [Mapillary Graph API](https://help.mapillary.com/hc/en-us/articles/360010234680-Accessing-imagery-and-data-through-the-Mapillary-API). It uses the [documented OAuth header](https://mapillary.github.io/mapillary-python-sdk/docs/mapillary.models/mapillary.models.client/) and [image metadata](https://mapillary.github.io/mapillary-python-sdk/docs/mapillary.config.api/mapillary.config.api.entities/). It requests up to 100 metadata records and keeps reported photographer positions within 100 m. It prefers panoramas and recent captures in each distance band, and separates selected positions by at least 10 m. This is a sample. The photographer may be far from the building. A blank result can mean missing coverage, invalid access, rate limits or network failure.

## Integration and permissions

- `map_url(lat, lng)` builds an external viewer link locally.
- `review_enabled()` checks local configuration. It does not validate access with Mapillary.
- `review_links(lat, lng, limit=4)` returns up to eight link records. Display these separately from evidence. Each includes a source URL, contributor when available, the image licence and `inference_allowed=False`. It never requests pixels or provider detections.
- `iter_views(lat, lng, limit=4)` always returns an empty iterator, including when API review is enabled. Sightline normally queues supplied image pixels for model analysis, so the separation is deliberate.

[Mapillary’s image licensing guidance](https://help.mapillary.com/hc/en-us/articles/115001770409-CC-BY-SA-license-for-open-data) links to [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) and recommends linking to the original image and contributor profile. This describes the imagery. [Mapillary’s data guidance](https://help.mapillary.com/hc/en-us/articles/4407521157138-Downloading-map-data-via-the-Mapillary-web-app) separately points to its terms, including commercial terms in section 12. The full terms and interactive API reference required login during this check. Permission for automated camera detection, extracted data or downstream commercial reuse could not be verified. This module therefore provides operator links only. It has no switch for inference, extraction, caching or export of photos.

## Verification

Run `python3 -m unittest -v test_mapillary_views`. The tests use synthetic metadata and mocked requests. They cover both configuration gates, URL and header handling, date and attribution, radius checks, duplicate positions, missing data, API errors and the empty detector interface. No live credential or authenticated API call was used. No claim about coverage or image availability follows from these tests.
