# Sightline · Three build tracks

**Swans Client Challenge · [Live board](https://github.com/vikkash27/crash-pov/issues/1) · [Run locally](README.md)**

Paste one unfamiliar US accident coordinate. Show nearby business contacts and a separate list of premises with visible camera evidence. The hard test is whether a judge can identify the camera and see why the address is correct.

## 1 · UI and evidence review — UI teammate

[Claim issue #9](https://github.com/vikkash27/crash-pov/issues/9). Work in `static/` on branch `ui/review`. The vanilla browser app is ready to edit. Run locally with the included sample images. No API key is needed for sample mode.

- Prioritise the original, crop, source date and visual link to the building. Keep the address suggestions keyboard accessible. Never auto-confirm a detection.
- Exercise zoom, manual boxing, reject, reopen and new-case reset. Verify both empty and partial data states on laptop and mobile. Include original resolution, attribution and licence in every evidence view.
- Agree any shared change in #2. The browser reads `/api/state`, `/api/addresses?frame_id=…` and `/api/report?run_id=…`. It posts JSON to `/api/run`, `/api/sample`, `/api/review`, `/api/mark` and `/api/upload`. Boxes are native pixel corners. No UI build step.

## 2 · Data and enrichment — data teammate

[Imagery #5](https://github.com/vikkash27/crash-pov/issues/5) · [Commons #6](https://github.com/vikkash27/crash-pov/issues/6) · [Addresses #7](https://github.com/vikkash27/crash-pov/issues/7) · [Contacts #8](https://github.com/vikkash27/crash-pov/issues/8). Own `imagery.py`, `commons_views.py`, `addresses.py`, `businesses.py`, `places.py` and provider tests on `data/coverage`.

- Test both residential and commercial imagery. Prioritise sharper, recent and distinct façades. Track capture dates and preserve licences. Use credited [KartaView](https://kartaview.org/terms) and Wikimedia photos. Keep [Google Places](https://developers.google.com/maps/documentation/places/web-service/nearby-search) in its live attributed panel.
- Start with [US DOT addresses](https://www.transportation.gov/gis/national-address-database), DataSF and LA County. Check visible numbers and business names. A nearest address is only a suggestion.
- Test [West Kite](https://westkite.com/docs/api) for property matches where public records are thin. Confirm which returned fields meet the challenge’s public-data rule. Keep owner and personal contact lookups out. Try [Parallel](https://docs.parallel.ai/) on ambiguous branch websites using independently public source pages. Only accept exact address matches, with a source. These are optional experiments, not active integrations.

## 3 · Infrastructure, inference and evaluation — integration owner

[Integration #2](https://github.com/vikkash27/crash-pov/issues/2) · [OWLv2 #3](https://github.com/vikkash27/crash-pov/issues/3) · [YOLOE #4](https://github.com/vikkash27/crash-pov/issues/4) · [Independent tests #10](https://github.com/vikkash27/crash-pov/issues/10) · [Swans examples #11](https://github.com/vikkash27/crash-pov/issues/11). Own `app.py`, `engine.py`, `report.py`, detector files, install, performance and release on `infra/evaluation`.

- Run the CPU detector without any sample labels. Keep the independent images separate from calibration and avoid tuning on the unseen case.
- Keep providers independent and give the reviewer usable photos even if Places fails. A stale run ID must never modify the next case. A report must contain confirmed evidence only.
- Log first result, elapsed time, verified proposals / all proposals, missed cameras, manual additions and complete business rows. Accept changes from the two other branches after testing.

## Practice results and demo

Three local runs produced 30 views and 12 model proposals. None of these counts is a claim about footage. Contact completeness below means all requested fields were present.

| Practice case | Views | Model proposals | Address candidates | Complete contacts | Elapsed |
|---|---:|---:|---:|---:|---:|
| Times Square | 13 | 6 | 19 | 20/35 | 20.47 s |
| Painted Ladies | 12 | 3 | 46 | Disabled | 20.89 s |
| Los Angeles | 5 | 3 | 28 | 14/17 | 7.19 s |

One LA view overlaps the sample photos. These runs used 8–10 KartaView views plus Commons. Coverage varies. On the five calibration pictures OWLv2 matched four labelled cameras out of four. The separate four-image test was harder.

Ask Martin for the five example coordinates, allowed review time and whether human confirmation is permitted. Freeze features by 11:05 GMT and aim to submit by 11:20. Demo a fresh search, one confirmed premises and one rejection. State the age and limits of the evidence. Public inputs only. Never contact businesses or residents.


## How well do the models work?

The labels cover visible housings in public photos, independent of whether recordings exist. Score one prediction per labelled housing at intersection-over-union of at least 0.50. We set the default OWLv2 threshold on the five practice photos. A separate reviewer picked the four independent photos before the detector ran. No Swans coordinate contributed to either set.

| Model / image set | Matches / labelled cameras | Extra proposals | Missed | Time on this Mac |
|---|---:|---:|---:|---:|
| OWLv2 / practice | 4/4 | 0 | 0 | 6.20 s |
| OWLv2 / independent | 2/5 | 0 | 3 | 6.05 s |
| YOLOE / independent | 3/5 | 6 | 2 | 4.04 s |

These denominators are too small for a general accuracy claim. Extra proposals count unmatched boxes, including poorly localised detections. The test is deliberately hard and lacks representative residential coverage. Default to OWLv2. Let reviewers mark small misses. Inspectors should reject unclear objects and street lamps. The next phase will test whether local detail passes improve recall on fresh scenes.

Run `python evaluate.py --set holdout` after initial model setup. Use `--model yolo` after installing the optional alternative. The script checks image hashes, runs inference on pixels and opens the label manifest only for scoring.

## Partner APIs and evidence checks

- **West Kite is connected in the backend.** The [free property search](https://westkite.com/docs/api/search) returned an exact street match for the provider's San Francisco example. For the historical Los Angeles hotel it proposed other street numbers. Sightline correctly withheld those as inexact. All verification requests reported zero charge. A reviewer should rely on the original public address record when results disagree.
- **Tavily is the first enrichment experiment.** Use [Search](https://docs.tavily.com/documentation/api-reference/endpoint/search) and [Extract](https://docs.tavily.com/documentation/api-reference/endpoint/extract) on an independently identified public storefront. Verify the branch number on its official page before presenting contact data. [Linkup](https://docs.linkup.so/pages/documentation/endpoints/search/reference) or [Parallel](https://docs.parallel.ai/search/search-quickstart) can check ambiguous cases. Compare them on the same missing-contact examples. Never submit private notes, home addresses or Google results.
- **Daytona is optional.** Its [isolated sandboxes](https://www.daytona.io/docs/en/sandboxes/) can reproduce a clean evaluation without exposing the local environment. Keep the live demo local. Reserve external test runs for public fixtures.
- **Traffic agencies publish different things.** [NYC DOT](https://www.nyc.gov/html/dot/html/motorist/atis.shtml) publishes refreshed stills and [Caltrans](https://cwwp2.dot.ca.gov/documentation/cctv/cctv.htm) links live cameras. Neither archives recordings. [Iowa DOT](https://iowadot.gov/travel-tools/iowa-511/traffic-camera-video-requests) generally retains supported recordings for seven days. Open the public directory separately. A public feed does not prove a particular crash was captured.

## Build update · 10:24 GMT

The browser rehearsal went from the Los Angeles practice search to one reviewer-confirmed historical example. The crop, full frame, matching public address record, date and licence appeared together. The [city hotel list](https://cityclerk.lacity.org/onlinedocs/2011/11-0378_rpt_clk_02-24-11.pdf#page=51) supports the sign-to-address match. The image dates from 2013 and overlaps calibration. The other two proposals remained pending. An initial preview could appear before the property check finished. The updated backend publishes the full decision in one step.

All four detectors then ran on a separate [six-photo daylight set](challenge/README.md). Six visible camera housings were 13–28 pixels wide. Each row uses the same images and one-to-one IoU ≥ 0.50. Three images come from one series. No manual additions or failed photos.

| Mode | Matched / labelled | Unmatched proposals | Negative images triggering / 2 | Elapsed |
|---|---:|---:|---:|---:|
| Default OWLv2 | 4/6 | 3 | 1/2 | 5.86 s |
| Detail pass | 4/6 | 6 | 2/2 | 17.90 s |
| OWLv2 + YOLOE cross-check | 4/6 | 2 | 1/2 | 6.46 s |
| YOLOE | 4/6 | 5 | 1/2 | 4.33 s |

Keep the single-download OWLv2 default. The optional cross-check withheld one additional false proposal on this second test and needs both model downloads. On the first four-photo set the detail pass raised matches from 2/5 to 3/5 with one extra box. The cross-check tied the default at 2/5 with no extra boxes. Neither test measures the availability of street photos for an arbitrary address.

**Next steps** — UI can add a link to `/public-sources` without changing the report. Data can compare [Tavily and Linkup](WEB_SOURCES.md) on incomplete business records sourced independently of Google. Infra can reproduce the comparison with `python evaluate.py --set challenge --model crosscheck` after both installations. [Daytona](DAYTONA.md) and the website tools were tested with mocks and dry runs only.
