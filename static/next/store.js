// Data layer for the "next" shell. Read-mostly wrapper over the existing local API.
// Views import { store } and never call fetch themselves.
const listeners = new Set();

export async function api(route, body) {
  const response = await fetch('/api/' + route, body === undefined ? { cache: 'no-store' } : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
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
  set(snapshot) { if (snapshot && Array.isArray(snapshot.frames)) { this.state = snapshot; this.emit('state'); } return this.state; },
  async refresh() { return this.set(await api('state')); },
  async run(lat, lng) { this.set(await api('run', { lat, lng })); this.poll(); },
  async sample() { this.set(await api('sample', {})); this.poll(); },
  poll() {
    clearTimeout(this._timer);
    const tick = async () => {
      try { await this.refresh(); } catch (e) { console.warn(e); }
      if (this.state && this.state.running) this._timer = setTimeout(tick, 1000);
    };
    this._timer = setTimeout(tick, 700);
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
