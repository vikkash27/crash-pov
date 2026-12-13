// The only entry into the tile provider is the explicit Mapped 3D action.
import { coords } from './store.js';
import { el } from './ui.js';

function pointOf(record) {
  const p = coords(record);
  return p && Math.abs(p.lat) <= 85.0511 && Math.abs(p.lng) <= 180 ? p : null;
}

function renderPhotos(session, frames) {
  const { panel, city, lib, id } = session;
  const rows = panel.querySelector('.ma-photos');
  if (session.sampleId != null) frames = frames.filter(frame => frame.id === session.sampleId);
  const photos = frames.map(frame => ({
    id: frame.id, point: pointOf(frame), source: frame.source, date: frame.date,
  })).filter(f => f.point && f.id != null);
  const signature = JSON.stringify(photos);
  if (session.signature === signature) return;
  session.signature = signature;
  session.markers.forEach(marker => marker.remove());
  session.markers = [];
  rows.replaceChildren();

  // Co-located photos share one pin. Each source frame keeps its own link.
  const places = new Map();
  for (const photo of photos) {
    const { lng, lat } = photo.point;
    const key = [lng, lat].join(',');
    if (!places.has(key)) places.set(key, { position: [lng, lat], photos: [] });
    places.get(key).photos.push(photo);
  }
  panel.querySelector('.ma-count').textContent = session.sampleId != null ? 'Photo location' : photos.length
    ? photos.length + (photos.length === 1 ? ' photo' : ' photos') + ' · ' +
      places.size + (places.size === 1 ? ' position' : ' positions')
    : 'No photos with GPS';
  let number = 0, index = 0;
  for (const { position, photos } of places.values()) {
    number++;
    const group = el('<div class="ma-place"></div>');
    const pin = el('<button type="button" class="ma-pin"></button>');
    pin.textContent = String(number);
    pin.setAttribute('aria-label', 'Show photos at position ' + number);
    pin.onclick = () => {
      group.querySelector('button').focus({preventScroll:true});
      group.scrollIntoView({block:'nearest'});
    };
    session.markers.push(new lib.Marker({ element:pin, anchor:'center' }).setLngLat(position).addTo(city.map));
    for (const photo of photos) {
      const row = el(`<div class="ma-row">
        <button type="button"><b></b><span><strong></strong><small></small></span></button>
        <a target="_blank" rel="noopener noreferrer">View ↗</a>
      </div>`);
      const locate = row.querySelector('button');
      locate.querySelector('b').textContent = String(number);
      locate.querySelector('strong').textContent = photo.source || 'Street photo';
      locate.querySelector('small').textContent = photo.date || 'Undated';
      locate.title = 'Centre on photo position ' + number;
      locate.onclick = () => {
        city.map.jumpTo({center:position});
        pin.focus({preventScroll:true});
      };
      const link = row.querySelector('a');
      link.href = '/views?' + new URLSearchParams({run:id,frame:photo.id});
      link.setAttribute('aria-label', 'View photo ' + (++index) + ' in Viewpoints');
      group.append(row);
    }
    rows.append(group);
  }
}

export function installMap(store) {
  const view = document.getElementById('view');
  if (!view) return;
  const launch = el(`<span class="ma-launch">
    <span id="ma-notice">Loading shares the map area with OpenFreeMap.</span>
    <button class="btn accent" id="ma-open" type="button" aria-describedby="ma-notice">Mapped 3D</button>
  </span>`);
  const button = launch.querySelector('button');
  let session = null;

  function close(restore = false) {
    if (!session) return;
    const old = session;
    session = null;
    if (!old.city) old.root.replaceChildren(); // A pending city load checks for its pane.
    old.markers.forEach(marker => marker.remove());
    old.city?.remove();
    old.panel.remove();
    old.atlas.classList.remove('ma-replaced');
    if (restore && button.isConnected) button.focus({preventScroll:true});
  }

  function current() {
    const state = store.state;
    const atlas = view.querySelector('.atlas[data-state="street"]');
    if (!state?.id || !atlas || !['live','sample'].includes(state.mode)) return null;
    const sample = state.mode === 'sample';
    const frame = sample && (state.frames.find(f => f.id === store.selected.frame && pointOf(f)) ||
      state.frames.find(f => f.id != null && pointOf(f)));
    const point = pointOf(sample ? frame : state);
    return point ? { atlas, point, id:state.id, sampleId:frame?.id } : null;
  }

  function sync() {
    const next = current();
    if (session && (!next || session.atlas !== next.atlas || session.id !== next.id ||
        session.sampleId !== next.sampleId || session.point.lat !== next.point.lat || session.point.lng !== next.point.lng)) close();
    const host = next?.atlas.querySelector('.a-tools');
    if (!host) { launch.remove(); return; }
    if (launch.parentElement !== host) host.prepend(launch);
    if (session?.city) renderPhotos(session,store.frames());
  }

  async function open() {
    const next = current();
    if (!next || session) return;
    const panel = el(`<section class="ma-panel" aria-label="Mapped 3D">
      <div class="ma-toolbar">
        <h2>Mapped 3D</h2>
        <button type="button" class="btn ma-reset" disabled>Recenter</button>
        <button type="button" class="btn ma-close">Close map</button>
      </div>
      <div class="ma-root"></div>
      <section class="ma-side" aria-label="Photo locations">
        <div class="ma-intro">
          <p class="eyebrow ma-count">Photo positions</p>
          <p><span class="ma-diamond">◆</span> Search point. Numbers mark photographer positions. Camera locations and building heights are unverified.</p>
          <p class="ma-status" role="status">Loading streets and buildings…</p>
        </div>
        <div class="ma-photos"></div>
      </section>
    </section>`);
    const root = panel.querySelector('.ma-root');
    if (next.sampleId != null) {
      panel.classList.add('ma-sample');
      panel.querySelector('.ma-count').textContent = 'Photo location';
      panel.querySelector('.ma-intro p:nth-child(2)').textContent =
        'This point marks the sample photographer’s position. Camera locations and building heights are unverified.';
    }
    const status = panel.querySelector('.ma-status');
    const reset = panel.querySelector('.ma-reset');
    const dismiss = panel.querySelector('.ma-close');
    const active = session = { ...next, panel, root, markers:[] };
    next.atlas.classList.add('ma-replaced');
    view.append(panel);
    dismiss.onclick = () => close(true);
    dismiss.focus({preventScroll:true});
    try {
      active.lib = await window.loadMapLibre();
      if (session !== active) return;
      const city = await window.createReplayCity(root,next.point);
      if (session !== active) { city.remove(); return; }
      active.city = city;
      const { map } = city;
      const home = {center:next.point,zoom:map.getZoom(),pitch:map.getPitch(),bearing:map.getBearing()};
      reset.onclick = () => map.jumpTo(home);
      reset.disabled = false;
      status.textContent = 'Drag to pan. Right-drag or use two fingers to rotate.';
      if (!city.features?.length) status.textContent = 'Street coverage may be incomplete here.';
      map.on('error', event => {
        if (event.sourceId === 'city' || event.tile) status.textContent = 'Some map data could not load.';
      });
      renderPhotos(active,store.frames());
    } catch {
      if (session !== active) return;
      const error = el('<div class="ma-error" role="alert">Map unavailable. Check WebGL and your connection, then reopen the map.</div>');
      root.replaceChildren(error);
      status.textContent = 'Close the map to return to the illustration.';
    }
  }

  function escape(event) { if (event.key === 'Escape' && session) close(true); }
  button.onclick = open;
  const off = store.on(sync);
  // Atlas is mounted asynchronously and replaces its children on New search.
  const observer = new MutationObserver(records => {
    if (records.some(r => r.target === view || r.target === document.body || r.target.classList?.contains('atlas'))) sync();
  });
  observer.observe(view,{childList:true,subtree:true});
  observer.observe(document.body,{attributes:true,attributeFilter:['data-mode','data-view']});
  document.addEventListener('keydown',escape);
  sync();
  return () => {
    off();
    observer.disconnect();
    document.removeEventListener('keydown',escape);
    close();
    launch.remove();
  };
}
