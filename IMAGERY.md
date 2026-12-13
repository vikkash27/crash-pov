# Reviewing KartaView street photos

`imagery.iter_views(lat, lng, limit=12)` yields up to 24 views. Each contains an RGB Pillow image, a stable view ID, a link to the source photograph, attribution, date, licence and a description of any processing. The GPS coordinates locate the photographer. Verify the building and its address separately before relying on a view.

## How the search works

The [KartaView photo API](https://kartaview.org/doc/photos) often returns only one nearby photo per sequence on a radial search. Sightline starts with a bounding box so it can sample individual viewpoints. If the box reaches its 150-record cap or yields no eligible photos, a 100 m radius query checks up to 30 additional records. Up to two sparsely represented sequences receive one adjacent metadata query each. Only public, active photographs whose recorded positions are within 100 m can be downloaded. This excludes the corners of the box. The module calculates the distance from latitude and longitude because the provider's distance field can be zero for multiple locations. It fetches the provider's processed images from its HTTPS CDN. No account or key is required.

The ranking favours recent images, nearby positions, panoramic coverage, resolution and varied routes. It estimates daylight from the capture clock and longitude. A misconfigured camera clock can affect ordering. It skips positions less than 9 m apart on the same route. If several image files fail, it favours drives with successful downloads. It attempts up to ten extra images to replace failed downloads. It rejects blank frames, small images and unsupported projections. An empty result can reflect sparse coverage, unavailable images or a network error. It gives no information about the presence of cameras.

For a 360° panorama, the module projects two 80° views from opposite sides, pitched 6° up to include façades above parked cars. Left and right refer to the source image. The compass heading is omitted for projections because the panorama's alignment is uncertain. Check any automatically rotated dashcam image against its source. Review at full resolution. Do not infer that an object visible in an old photograph still exists or was operating on the incident date.

## Attribution and sharing

[KartaView's terms, section 4](https://kartaview.org/terms) require **© Grab and KartaView Contributors**. Keep this credit, the contributor name if available, the source link, capture date and [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) with each view. Show the recorded modifications and identify any further crops or annotations. Share adapted images under the same licence.

Example for a cropped right-hand view from Times Square

> [KartaView photograph](https://kartaview.org/details/10078809/316/track-info) · 10 October 2024 · © Grab and KartaView Contributors · OpenStreetView · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) · Projected from panorama, right side, cropped.

## Checks on 13 December 2026

These public practice runs used the original radial search before the bounding-box change. Timings cover KartaView only, including a local thumbnail preview. Each row represents one live run. Network conditions and available photographs vary. Counts indicate returned views. No detector or address matching ran in this check.

| Practice location | Latitude, longitude | First view | Total | Views / requested | Visual review |
|---|---|---:|---:|---:|---|
| Times Square, NYC | 40.758, -73.9855 | 6.4 s | 13.3 s | 12 / 12 | Six October 2024 panoramas. Both sides of the street showed storefronts at 2888 × 1733 pixels per view. |
| Brooklyn, NYC | 40.67692, -73.97833 | 4.1 s | 12.9 s | 8 / 8 | Seven views showed residential façades at an angle. Newest photo from 2018. |
| Alamo Square, San Francisco | 37.77625, -122.4328 | 2.7 s | 10.5 s | 8 / 8 | Several 2021 views faced pavement or the park. Older 2016 views showed more of the buildings. |
| Chicago | 41.918818, -87.651843 | — | 1.1 s | 0 / 8 | No eligible KartaView views returned. |

Run the offline tests in the app directory with `python3 -m unittest -v test_imagery`. The following optional check requests public photos from KartaView and prints the metadata without writing images to disk.

```sh
python3 - <<'PY'
from time import monotonic
from imagery import iter_views

started = monotonic()
count = 0
for view in iter_views(40.758, -73.9855, limit=12):
    count += 1
    print(round(monotonic() - started, 2), view["id"], view["date"],
          view["image"].size, view["source_url"], view["credit"],
          view["license_url"], view["modification"])
print(count, "views in", round(monotonic() - started, 2), "seconds")
PY
```
