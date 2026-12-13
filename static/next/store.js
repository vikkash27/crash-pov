// Data layer for the "next" shell. Read-mostly wrapper over the existing local API.
// Views import { store } and never call fetch themselves.
const listeners = new Set();
let version = 0, switching = 0, failures = 0;
const requested = new Set();
const active = s => s?.running || ['waiting', 'running'].includes(s?.auto_review?.state);

export async function api(route, body) {
  const options = body === undefined ? { cache: 'no-store' } : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  };
  if (route === 'state' || route === 'auto-review') options.signal = AbortSignal.timeout?.(15000);
  const response = await fetch('/api/' + route, options);
  const data = await response.json();
  if (!response.ok || data.error) throw new Error(data.error || response.statusText);
  return data;
}

const rad = d => d * Math.PI / 180;
export function distance(a, b) { // metres
  const R = 6371000, dLat = rad(b.lat - a.lat), dLng = rad(b.lng - a.lng);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}
export function bearing(a, b) { // degrees clockwise from north
  const y = Math.sin(rad(b.lng - a.lng)) * Math.cos(rad(b.lat));
  const x = Math.cos(rad(a.lat)) * Math.sin(rad(b.lat)) - Math.sin(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.cos(rad(b.lng - a.lng));
  return (Math.atan2(y, x) * 180 / Math.PI + 360) % 360;
}
const num = v => (typeof v === 'number' && isFinite(v) ? v : null);
export function coords(o) { // tolerant of field naming; null when a record has no position
  if (!o) return null;
  const lat = num(o.lat ?? o.latitude), lng = num(o.lng ?? o.lon ?? o.longitude);
  return lat === null || lng === null ? null : { lat, lng };
}

export const store = {
  state: null,
  selected: { business: null, frame: null, detection: null },
  api,
  on(fn) { listeners.add(fn); return () => listeners.delete(fn); },
  emit(what = 'state') { for (const fn of [...listeners]) { try { fn(what, this); } catch (e) { console.error(e); } } },
  set(snapshot) {
    if (!snapshot || !Array.isArray(snapshot.frames)) return this.state;
    ++version;
    switching = failures = 0;
    clearTimeout(this._timer);
    if (this.state?.id !== snapshot.id) this.selected = { business: null, frame: null, detection: null };
    this.state = snapshot;
    this.emit('state');
    const { id, mode, auto_review } = snapshot;
    if (mode === 'live' && id && auto_review?.state === 'idle' && !requested.has(id)) {
      requested.add(id);
      // Only a GET is retried. A lost POST reply may still have started the worker.
      this.api('auto-review', { run_id: id }).catch(() => {}).finally(() => {
        if (!switching && this.state?.id === id) this.poll(150);
      });
    }
    if (active(snapshot)) this.poll(900);
    return this.state;
  },
  async refresh() {
    if (switching) return this.state;
    clearTimeout(this._timer);
    const ticket = ++version;
    try {
      const snapshot = await this.api('state');
      return ticket === version ? this.set(snapshot) : this.state;
    } catch (e) {
      if (ticket !== version) return this.state;
      if (this.state && ++failures <= 3) this.poll(1000 * failures);
      throw e;
    }
  },
  async start(route, body) {
    const ticket = switching = ++version;
    clearTimeout(this._timer);
    try {
      const snapshot = await this.api(route, body);
      if (ticket !== version) return;
      this.set(snapshot);
      // Initial POST responses can omit the auto-review field.
      this.poll(250);
    } finally {
      if (switching === ticket) {
        switching = 0;
        this.poll();
      }
    }
  },
  run(lat, lng) { return this.start('run', { lat, lng }); },
  sample() { return this.start('sample', {}); },
  poll(delay = 700) {
    clearTimeout(this._timer);
    this._timer = setTimeout(() => this.refresh().catch(() => {}), delay);
  },
  select(patch) { Object.assign(this.selected, patch); this.emit('select'); },
  // Crash point: the searched coordinate in live mode; in sample mode the first photo that has a position.
  point() {
    const s = this.state; if (!s) return null;
    return coords(s) || s.frames.map(coords).find(Boolean) || null;
  },
  frames() { return this.state ? this.state.frames : []; },
  // Flat list of camera proposals, highest score first. Each item keeps a reference to its frame.
  proposals() {
    return this.frames().flatMap(frame => frame.detections.map(d => ({ ...d, frame })))
      .sort((a, b) => (b.score || 0) - (a.score || 0));
  },
  businesses() { return this.state ? this.state.businesses || [] : []; },
  // Position of any record relative to the crash point, or null when the record has no coordinates.
  relative(record) {
    const p = this.point(), c = coords(record);
    return p && c ? { distance: distance(p, c), bearing: bearing(p, c) } : null;
  },
};
