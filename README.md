# Sightline · Find the footage

A local accident-evidence review tool for the Swans Client Challenge. Search around a US coordinate, inspect street photos at full detail and prepare an evidence report for a human reviewer. No outreach.

**[Three-track team brief](TEAM_BRIEF.md) · [Live issue board](https://github.com/vikkash27/crash-pov/issues/1) · [Agent handoff rules](AGENTS.md)**

## Demo

Open the [nine-slide Swans presentation](http://127.0.0.1:8765/static/pitch/index.html#1) with the local app running. Use the arrow keys to advance, **F** for fullscreen, **N** for speaker notes or **P** to run the silent 90-second presentation. The animations are condensed recordings. Slide 6 uses a separate training case. Slides 7–9 cover the two-hour build, planned integrations, an interactive fictional case timeline and Q&A.

Open [Atlas](http://127.0.0.1:8765/static/next/index.html) after starting the app. Choose **Use sample images**, then **Evidence**, to inspect the source and proposed camera crop. **Classic review** opens the same case with tools for marking a missed fixture and preparing the handoff. Live searches support **Mapped 3D** with real vector tiles. The opening globe and fly-in are illustrations.

To compare hypothetical views, open [the San Francisco example](http://127.0.0.1:8765/replay?example=mission) or choose Replay from your case. Select **Google 3D · Camera preview** and **Place camera**. Pick up to three spots and compare the estimated views with nearby outdoor panoramas. See [viewer setup and limitations](VIEWER.md#compare-possible-camera-angles). These views stay outside the evidence report.

For the offline Manhattan replay, run `python prepare_map.py` once while online. Open [3D replay](http://127.0.0.1:8765/replay) in sample mode and choose **Load offline demo**. The road layout comes from map data. Vehicles and speeds illustrate assumptions. Neither establishes what happened.

## Run locally

Use Python 3.11–3.14 on Mac or Linux. From a clone of this repository run the following commands.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python owl_detector.py --download
python app.py
```

Open [localhost:8765](http://127.0.0.1:8765). The five [practice photographs](samples/README.md) are included and run through the model locally. No Google credentials are needed for them. The OWLv2 installer checks the pinned 163 MB model against a SHA-256 digest. For UI work without the model, skip the download and use `python app.py --model manual --no-places`. For the alternative detector see [DETECTOR.md](DETECTOR.md).

For business contacts only, copy `.env.example` to `.env.local` if absent and set `GOOGLE_PLACES_API_KEY` to your own server-side key with Places API (New) enabled. Never commit it or put it in the frontend. A live search can use up to three billable Nearby Search requests with phone and website fields. Pass `--no-places` to disable them. Street imagery and public address lookups still need internet access.

## Review a case

1. Paste a coordinate into the search bar or choose a practice location. One local session holds one case. Starting another search clears the current results for everyone using that instance.
2. Check [photo source and capture date](IMAGERY.md). Inspect both the original and model crop. Scores prioritise review and cannot establish visibility or recording. Mark a missed object manually if needed.
3. Verify the premises separately against [address candidates](ADDRESSES.md). A photo's location is the photographer's position. Record the identifying detail before confirming. In live mode the printable report groups confirmed rows by address. Save it locally before switching cases.
4. Check the separate business list against its sources. Contact completeness measures field presence only. Cases, credentials and contact results stay out of Git. Use only public, permitted photos. This is a local prototype, not a public hosting configuration.

Run `python -m unittest discover -v` for offline tests. The UI uses plain JS, CSS and HTML in `static/` with no Node build step. Keep changes on your own branch and post your handoff to the linked issue.

### Property and public traffic sources

For optional [West Kite property matching](https://westkite.com/docs/api/search), set `WESTKITE_API_KEY` in the server environment or in your local `.env.local`. On confirmation of a selected public address, Sightline sends that address alone to the free search endpoint with a $0 cost cap. The printable report notes only unambiguous exact street, city and state matches or a failed cross-check. West Kite cannot establish the ZIP, unit, camera ownership or recording status. No free-form notes, owner searches or Google results are sent. If the key is missing, review continues without this feature. To test the provider in isolation, run `python westkite.py "500 Howard St, San Francisco, CA 94105"`.

Open the [local public traffic directory](http://127.0.0.1:8765/public-sources) for official New York City, California and Iowa viewers and retention policies. These links are separate from the case report. The app does not log into, capture or archive traffic or private feeds.

For UI integration, `GET /api/public-sources?run_id=…` returns a `sources` array, and `POST /api/verify-property` accepts `run_id` and a matching `address` from this case's public address suggestions. Repeated successful lookups are reused in memory for this case only. The service listens only on loopback.

For a run log, `GET /api/summary?run_id=…` returns aggregate counts and timings only: views, model proposals confirmed, rejected and pending, manual additions, distinct confirmed premises, address candidates, businesses with all contact fields, and seconds to the first image and first proposal. It carries no coordinates, addresses, names or reviewer notes, so its numbers can be quoted in a handoff. `curl -s http://127.0.0.1:8765/api/summary` prints the current case.

Run `python evaluate.py --set holdout` to reproduce the independent detector measurements in [the brief](TEAM_BRIEF.md).

### Optional sponsor tools

Coverage → Independent shops offers optional per-branch checks using Linkup, Parallel and Tavily. The CLI previews work without keys. See [the team checklist](TEAM_BRIEF.md) for live trials and limitations.

**Checks** reviews business formats and possible duplicates and shows pending camera crops. The browser automatically runs a local second look on up to three distinct public views. Set the process environment variable `SIGHTLINE_AUTO_REVIEW=0` to disable it. For an optional visual opinion, set `OPENAI_API_KEY` in the private server environment. Selecting and sending up to three eligible public fixture crops incurs API charges. The app sends only a new metadata-free PNG of each marked area to GPT-6.3 Astra with response storage disabled. Inspect for private information first. No approval, report entry or address is generated by that opinion.

**Viewpoints** compares source photos. **Coverage** shows directional data gaps, operator references and user-opened links to public witness searches. **Briefing** plays a silent credited summary and offers video export in supported browsers. **Replay** illustrates assumptions and stays out of evidence. See the [field guide](FIELD_GUIDE.md).

- Use [Tavily or Linkup](WEB_SOURCES.md) to look for public branch contact evidence from an independently sourced business name and address. Provide the chosen API key only on your machine.
- Use `python branch_check.py --help` for the alternative Parallel verification path. It expects a public business record URL, a name, a street and a city. An explicit live request uses the server environment variable `PARALLEL_API_KEY` and checks the record first. Both website tools require human verification.
- Use [Daytona](DAYTONA.md) to rehearse an isolated public-fixture evaluation. The default command `python daytona_check.py` previews the pinned files and limits. It cannot run the private demo case.

No credentials, raw case data or Google Places responses belong in the issue tracker or sponsor tools.

### Detector variants and independent evaluation

Use `python app.py --model detail` for an optional higher-resolution pass with the same OWLv2 weights. It can add false proposals. Use `--model crosscheck` after installing both OWLv2 and [YOLOE](DETECTOR.md) to screen proposals for competing fixtures, or `--model yolo` for YOLOE alone. Those two optional modes require separate weights and carry YOLOE's AGPL-3.0 considerations. Keep the default when setting up the demo quickly.

Compare modes locally with `python evaluate.py --set challenge --model owl`, changing the last argument to `detail`, `yolo` or `crosscheck`. The [daylight photos](challenge/README.md) are separate from the [first independent set](holdout/README.md). Always separate automatic proposals, accepted boxes and manual additions in your results.

### Street views, 3D and photo routes

Open **Street & 3D** after a live search. The [viewer terms and privacy notice](VIEWER.md) cover the separate Google orientation viewer.

* **Single image** uses the private server key `GOOGLE_STREETVIEW_API_KEY` with Street View Static API enabled. Run `python app.py` in an interactive terminal. Enter the temporary viewer code printed there in the single-image section. One click requests a complete attributed image. Up to eight requests per case, including failed calls. No automatic retrieval.
* **Interactive panorama and 3D orbit** use a separate `GOOGLE_MAPS_BROWSER_KEY` in the private local environment file. Enable Maps JavaScript API and billing, restrict this key to that API and to the websites `http://127.0.0.1:8765/*` and `http://localhost:8765/*`. This key is visible to visitors by design. Never reuse a server credential. Refresh the viewer. Google coverage and WebGL support vary. Use the Google Maps link if unavailable. A flyover is a reference view, never a measured trajectory or a video export.
* Open **Viewpoints → Photo tour** to walk through credited photos. The order follows the compass. It does not reconstruct the driver's route. [Synthetic GeoJSON example](samples/inspection-example.geojson). Keep downloaded real GeoJSON private.
* **Refine crop** creates an independent pending manual mark. Reject the old mark separately if it was wrong. No camera or site is automatically accepted.
