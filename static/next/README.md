# Sightline "next" shell

Work in progress on the UI track. Open `http://localhost:8765/static/next/index.html`.
It is additive: the classic review at `/` and everything in `companion/` are untouched.

Design references are in `refs/` (Orbit, Fly-in, Street level, Viewfinder, Atlas, Contact sheet).
Direction: those layouts combined, on a black ground with one amber signal colour.

## Files and owners

| File | What |
|---|---|
| `index.html`, `tokens.css`, `main.js`, `store.js` | Shell, shared tokens, routing, data layer |
| `scene.js` | WebGL background: Earth, fly-in, 3D street blocks |
| `atlas.js`, `atlas.css` | `#atlas`: search, nearby list, premise card over the scene |
| `evidence.js`, `sheet.css`, `viewfinder.css` | `#evidence`: contact sheet of proposals; `#evidence/<detection id>`: viewfinder review |
| `businesses.js` | `#businesses`: List 1 table |

## Contracts

View module: `export function mount(root, ctx, args)`; may return `unmount()`.
`ctx = { store, scene, mode, setMode(mode), go(hash), flyIn() }`.

`store` (see `store.js`): `state` (raw `/api/state`), `on(fn)`, `refresh()`, `run(lat,lng)`,
`sample()`, `select({business,frame,detection})`, `selected`, `point()`, `frames()`,
`proposals()`, `businesses()`, `relative(record)`, `api(route, body)`.

Scene: `createScene(canvas, {reducedMotion})` returns
`{ setMode('earth'|'flight'|'street', {animate}), setTarget({lat,lng}), setMarkers([{id,kind,distance,bearing,selected}]), project(id) -> {x,y,visible}|null, onFrame(fn) -> off, flyIn() -> Promise, resize(), destroy() }`.
`kind` is `crash`, `business`, `camera` or `photo`; `distance` in metres, `bearing` in degrees clockwise from north.

No external requests: the page CSP is `default-src 'self'`. No CDN scripts, fonts or map tiles.
