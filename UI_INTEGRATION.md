# Connect a replacement review UI

## Serve it from Sightline

Install the [Python dependencies](README.md#run-locally). Start the server from the repository root and run the second command in another terminal.

```sh
python app.py --model manual --no-places
curl -s http://127.0.0.1:8765/api/summary
```

Open [Review](http://127.0.0.1:8765/). The starter sample needs no account, API key or detector. Use the default model after [detector setup](DETECTOR.md) to test automatic scans.

1. Serve the replacement entry document as `static/index.html` with local assets under `/static/`. To test alongside the original first, put a build under `static/preview/` and visit `/static/preview/index.html`. Return links still open the original at `/`.
2. Use relative requests on the same origin. The server checks Host and Origin, has no general login and holds one in-memory case shared by all tabs. Keep it on loopback. Use external local scripts because the main page blocks inline scripts and remote assets.
3. Only `/` injects `review-tools.js`, `checks.js` and `refine.js`. They depend on the old DOM and globals in `static/app.js`. With a new component tree, implement the controls below and avoid reusing the old hook selectors or globals. Keep companion routes as normal page links outside client-side routing.

## Wire the case

Use this in an external JS module. Pass a JSON object for POST.

```js
async function api(path, body) {
  const options = body === undefined ? {} : {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  }
  const response = await fetch('/api/' + path, { ...options, cache: 'no-store' })
  const data = await response.json()
  if (!response.ok) throw new Error(data.error || 'Request failed')
  return data
}

const initial = await api('state')
const reportUrl = id => '/api/report?' + new URLSearchParams({ run_id: id })
const viewpointsUrl = (id, frame) => '/views?' + new URLSearchParams({ run: id, frame })
```

- Ask before replacing a case. Start with `await api('run', {lat, lng})` in decimal degrees or reset with `await api('sample', {})`. Both invalidate earlier image and report URLs.
- Fetch `state` after writes for the enriched snapshot. Poll serially while `running` or `auto_review.state` is `waiting` or `running`. Ignore superseded requests. On a changed `id`, clear selections, drafts and open checks. Show `messages`, `stages`, `addresses_partial` and `businesses_partial` even for empty lists.
- Render `frames[].url`, `thumbnail`, source link, credit, licence, date and modifications. Use `width` and `height` to convert display coordinates to original pixels. Compare each crop with the original. Show business contacts separately with provider attribution.

Routes below are relative to `/api/`. Every POST needs `run_id: state.id`. Capture the ID when the user starts the action.

| Control | JSON route and additional fields |
|---|---|
| Local detail scan | POST `auto-review` once per live case with `detector.ready`. POST `second-look` with `frame_id` for a selected analysed KartaView or Commons photo. |
| Checks | GET `state` in live mode. Show pending proposals, `checks.business`, `numbers` and `opinions`. Match eligible detection IDs against `checks.eligible`. |
| Optional paid opinion | Only when `checks.available` and `remaining` permit. Preview each public fixture crop, exclude people, plates and private details, disclose OpenAI processing and cost, then POST `visual-check` with `frame_id`, `detection_id`, `consent: true` after explicit selection and consent. |
| Mark or refine | POST `mark` with `frame_id` and `box: [left, top, right, bottom]`, at least 3 pixels per side. Refinement adds a pending manual mark. Preserve the original decision. |
| Address suggestions | GET `addresses?run_id=…&frame_id=…` returns `addresses`. Verify the building independently. Photo coordinates locate the photographer. |
| Extend address search | In live mode, POST `outer-addresses` with only `run_id` on request. Check the returned `id` and flag partial coverage when `partial` is true, even if `rows` is empty. Keep these addresses (`100 < distance ≤ 150` metres from the case point) separate from the main list. |
| Incident sources | GET `incident-sources?state=XX` with a two-letter code. Omit `state` for an approximate offline hint. Offer a manual override from `states`, show the returned `state` and list each entry in `sources` with `agency`, `kind`, `url` and `limit`. Verify jurisdiction independently. |
| Decide | POST `review` with `frame_id`, `detection_id` and `status` of `pending`, `rejected` or `confirmed`. Confirmation requires live mode, human verification of the visible fixture, complete US postal `address` and specific matching `proof` (5–500 characters). |
| Add licensed photo | POST `upload` with `image` as JPEG/PNG data URL, `source_url`, `credit`, `license` and optional ISO `date`. Maximum 10 MiB decoded file and 25 megapixels. |
| Private photo references | On explicit download in live mode, POST `manifest` with only `run_id`. Save the JSON locally. Eligible KartaView and Commons `photos` include attribution, review dispositions and pixel boxes. Source links can reveal the site. Keep the export private. |

In the manifest, `served_jpeg_sha256` identifies only the served JPEG bytes. It cannot establish source authenticity. Capture dates describe the photos and may differ from the incident date.

## Keep the companion pages

- **Viewpoints** `/views?run=…&frame=…` and **Photo tour** `/tour?run=…&frame=…` return to `/?run=…&frame=…`. Select the frame only if both IDs match the current state. The tour orders inspection stops by compass.
- **Coverage** `/zones`, **Leads** `/leads`, **Public sources** `/public-sources`, **Briefing** `/recap?run=…` and **Replay** `/replay` use existing standalone pages. Keep illustrative replay separate from evidence.
- **Street & 3D** `/immersive?run=…` opens as a full page with its own security policy. Leave provider loading and fallback links there. The single-image option uses the terminal pairing code. Interactive Google views require a separate restricted browser key visible by design. Never bundle server keys, persist the code or copy Google imagery into analysis, uploads, reports or video. Viewpoints and live maps can send the location to external providers. Preserve the [privacy notice](VIEWER.md) and [key restrictions](README.md#street-views-3d-and-photo-routes).
- **Report** opens the live HTML link from `reportUrl(state.id)`. Use `reportable_premises` from GET `summary?run_id=…` for its count of distinct eligible addresses. This can be lower than `premises_confirmed` when photos or marks fail evidence checks. Neither a visible fixture nor an AI opinion proves recording. Save before replacing the case.

Smoke-test at desktop and 390 px widths. Mark a sample, reopen it, check that confirmation stays unavailable, then verify that replacing the case invalidates old links. Use a public substitute for live checks and leave optional paid actions untouched.
