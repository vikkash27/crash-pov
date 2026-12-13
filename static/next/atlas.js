// #atlas: search form over the Earth, then nearby lists, pin labels and a premise card over the street scene.
// All data goes through ctx.store. Every data string is escaped with esc() before it reaches innerHTML.
import { esc, el, metres, score, crop, statusPill } from './ui.js';

const EXAMPLES = [
  [40.74847, -73.98455, 'Manhattan NY'],
  [34.062064, -118.304189, 'Los Angeles CA'],
  [40.758, -73.9855, 'Times Square NY'],
  [40.67692, -73.97833, 'Brooklyn NY'],
  [37.77625, -122.4328, 'San Francisco CA'],
];
const STAGES = [['imagery', 'Street imagery'], ['detection', 'Camera detection'], ['addresses', 'Addresses'], ['businesses', 'Businesses']];
const CAM = '<svg class="a-ico" viewBox="0 0 16 16" aria-hidden="true"><rect x="1.5" y="4.5" width="9" height="7" rx="1.5"/><path d="M10.5 7.2l4-2v5.6l-4-2"/></svg>';
const NUMBER = /^[+-]?(?:\d+\.?\d*|\.\d+)$/;
const ROWS = 6;
// Keep the landing choice for this document only. Returning from Evidence
// should show the sample results without forcing another search.
let firstAtlas = true;

export function parseCoordinate(text) {
  const parts = String(text || '').trim().split(/\s*,\s*|\s+/).filter(Boolean);
  if (parts.length !== 2 || !parts.every(p => NUMBER.test(p))) return { error: 'Enter latitude and longitude as two numbers, for example 34.062064, -118.304189.' };
  const [lat, lng] = parts.map(Number);
  if (Math.abs(lat) > 90) return { error: 'Latitude must be between -90 and 90.' };
  if (Math.abs(lng) > 180) return { error: 'Longitude must be between -180 and 180.' };
  return { lat, lng };
}

const short = (text, n = 56) => {
  const t = String(text || '').trim();
  const first = (t.match(/^(.*?)(?:\.\s|\.$|$)/) || [0, t])[1] || t;
  return first.length > n ? first.slice(0, n - 1).trimEnd() + '…' : first;
};
const plural = (n, one, many) => n + ' ' + (n === 1 ? one : many);
const norm = a => String(a || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
const isLink = u => /^https?:\/\//i.test(String(u || ''));

export function mount(root, ctx) {
  const store = ctx.store, scene = ctx.scene || {};
  const wrap = document.createElement('div');
  wrap.className = 'atlas';
  root.append(wrap);

  let landing = firstAtlas && store.state?.mode === 'sample';
  firstAtlas = false;
  let view = null, forced = false, busy = false, tab = null, mounted = true;
  const open = { biz: false, cam: false };
  let last = {}, parts = null;
  let dets = new Map();
  const pins = new Map();
  let pinSig = '', origin = { x: 0, y: 0 };

  // ---------- state 1: search form ----------
  function buildForm() {
    const s = store.state, hasResults = !landing && !!store.point();
    const value = s && s.mode === 'live' && isFinite(s.lat) && isFinite(s.lng) ? `${s.lat}, ${s.lng}` : '';
    wrap.dataset.state = 'form';
    wrap.innerHTML = `
      <form class="a-search" novalidate>
        <div class="eyebrow">Swans <span class="a-sep">/</span> Search area</div>
        <h1 class="a-hero">Find the footage</h1>
        <p class="a-lede">Businesses and visible security cameras within 100 m of a US crash coordinate. A person confirms every camera.</p>
        <label class="a-field" for="atlasCoord"><span class="eyebrow">Crash coordinate</span></label>
        <input class="a-input" id="atlasCoord" name="coord" type="text" autocomplete="off" spellcheck="false"
          placeholder="Latitude, longitude" aria-describedby="atlasErr" value="${esc(value)}">
        <p class="a-error" id="atlasErr" role="alert"></p>
        <div class="a-chips" role="group" aria-label="Example coordinates">
          ${EXAMPLES.map(([lat, lng, name]) => `<button type="button" class="a-chip" data-act="chip" data-v="${esc(lat + ', ' + lng)}" title="${esc(lat + ', ' + lng)}">${esc(name)}</button>`).join('')}
        </div>
        <div class="a-actions">
          <button class="btn primary" type="submit" data-busy>Fly to location</button>
          <button class="btn ghost" type="button" data-act="sample" data-busy>Use sample images</button>
          ${hasResults ? '<button class="btn ghost" type="button" data-act="back">Back to results</button>' : ''}
        </div>
      </form>`;
  }
  const setError = text => { const n = wrap.querySelector('#atlasErr'); if (n) n.textContent = text || ''; const i = wrap.querySelector('#atlasCoord'); if (i) i.setAttribute('aria-invalid', text ? 'true' : 'false'); };
  const setBusy = on => { busy = on; for (const b of wrap.querySelectorAll('[data-busy]')) b.disabled = on; };

  async function begin(action) {
    if (busy) return;
    setError(''); setBusy(true);
    try {
      // All tabs share one case. Recheck before either replacement action.
      const previous = store.state?.id;
      await store.refresh();
      if (!mounted) return;
      if (!store.state || store.state.id !== previous) {
        throw new Error('The active case changed. Check the current results before starting another search.');
      }
      if (store.state.mode === 'live' && !window.confirm(
        'Replace the current live case in all tabs? This clears its review decisions and invalidates its report. Cancel to save the report first.'
      )) {
        setBusy(false);
        return;
      }
      await action();
      if (!mounted) return;
      landing = false; forced = false; busy = false;
      render();
      try { Promise.resolve(ctx.flyIn()).catch(e => console.warn(e)); } catch (e) { console.warn(e); }
    } catch (e) {
      busy = false;
      if (view === 'form') { setBusy(false); setError((e && e.message) || 'The search could not start.'); }
    }
  }
  function onSubmit(e) {
    if (!e.target.closest || !e.target.closest('.a-search')) return;
    e.preventDefault();
    const input = wrap.querySelector('#atlasCoord'), c = parseCoordinate(input.value);
    if (c.error) { setError(c.error); input.focus(); return; }
    begin(() => store.run(c.lat, c.lng));
  }

  // ---------- state 2 and 3: street ----------
  function buildStreet() {
    wrap.dataset.state = 'street';
    wrap.innerHTML = `
      <div class="a-pins" aria-hidden="true"></div>
      <header class="a-head"></header>
      <div class="a-tools">
        <button class="btn a-new" type="button" data-act="new">New search</button>
        <div class="a-stages-slot"></div>
        <div class="a-notice-slot"></div>
      </div>
      <div class="a-slot"><section class="a-nearby panel" aria-label="Nearby"></section></div>
      <p class="a-note">Illustrative blocks, not building footprints.</p>
      <section class="a-card panel" aria-label="Selected"></section>`;
    parts = {
      pins: wrap.querySelector('.a-pins'), head: wrap.querySelector('.a-head'), stages: wrap.querySelector('.a-stages-slot'),
      notice: wrap.querySelector('.a-notice-slot'), nearby: wrap.querySelector('.a-nearby'), card: wrap.querySelector('.a-card'),
    };
    last = {}; pinSig = ''; pins.clear();
    measure();
  }

  function put(node, key, html) {
    if (last[key] === html) return;
    last[key] = html;
    const active = document.activeElement, k = active && node.contains(active) ? active.getAttribute('data-k') : null;
    const list = node.querySelector('.a-list'), top = list ? list.scrollTop : 0;
    node.innerHTML = html;
    for (const slot of node.querySelectorAll('[data-crop]')) {
      const hit = dets.get(slot.dataset.crop);
      if (hit && Array.isArray(hit.box) && hit.box.length === 4 && hit.frame && hit.frame.url) slot.append(crop(hit.frame, hit.box));
    }
    const list2 = node.querySelector('.a-list');
    if (list2 && top) list2.scrollTop = top;
    if (k) { const again = [...node.querySelectorAll('[data-k]')].find(n => n.getAttribute('data-k') === k); if (again) again.focus({ preventScroll: true }); }
  }

  // A business is marked as having a proposal only when a reviewer-entered detection address equals its address.
  function linked(business, proposals) {
    const a = norm(business.address);
    return a ? proposals.filter(d => d.status !== 'rejected' && norm(d.address) === a) : [];
  }

  function current(businesses, frames, proposals) {
    const sel = store.selected;
    if (sel.business != null && businesses[sel.business]) return { kind: 'biz', i: sel.business, b: businesses[sel.business] };
    let frame = sel.frame != null ? frames.find(f => f.id === sel.frame) : null, auto = false;
    if (!frame) { frame = proposals.length ? proposals[0].frame : frames[0]; auto = true; }
    if (!frame) return null;
    const list = [...(frame.detections || [])].sort((a, b) => (b.score || 0) - (a.score || 0));
    const det = (!auto && list.find(d => d.id === sel.detection)) || list[0] || null;
    return { kind: 'frame', frame, list, det };
  }

  function update() {
    const s = store.state; if (!s || !parts) return;
    const live = s.mode === 'live', running = !!s.running, stages = s.stages || {};
    const businesses = store.businesses(), frames = store.frames(), proposals = store.proposals();
    dets = new Map(proposals.map(d => [String(d.id), d]));
    const cur = current(businesses, frames, proposals);
    const imageryDone = !running || stages.imagery === 'done';
    const noPhotos = !frames.length && imageryDone;

    // heading
    const eyebrow = live ? `${s.lat}, ${s.lng}` : s.mode === 'sample' ? 'Sample images' : String(s.mode || '');
    const title = live ? '100 m around the crash point' : (frames[0] && short(frames[0].description, 44)) || 'Sample images';
    const line = [live ? '100 m radius' : 'Sample set', plural(businesses.length, 'business', 'businesses'), plural(frames.length, 'photo', 'photos'), plural(proposals.length, 'proposal', 'proposals')];
    put(parts.head, 'head', `
      <div class="eyebrow">${esc(eyebrow)}</div>
      <h1 class="a-title">${esc(title)}</h1>
      <p class="a-line">${line.map(esc).join(' <span class="a-dot">·</span> ')}</p>
      ${noPhotos ? '<p class="a-quiet">No public street photos within 100 m. No cameras are claimed here.</p>' : ''}`);

    // progress strip
    const failed = STAGES.some(([k]) => stages[k] === 'failed');
    put(parts.stages, 'stages', running || failed ? `
      <ol class="a-stages panel" aria-label="Search progress">
        ${STAGES.map(([k, label]) => `<li data-s="${esc(stages[k] || 'pending')}"><i aria-hidden="true"></i>${esc(label)}<span class="a-sr"> ${esc(stages[k] || 'pending')}</span></li>`).join('')}
      </ol>` : '');

    // notices
    const notes = [...(Array.isArray(s.messages) ? s.messages : [])];
    if (s.businesses_partial) notes.unshift('Business coverage is partial. A supplementary request failed.');
    if (s.addresses_partial) notes.push('Address coverage is partial.');
    put(parts.notice, 'notice', notes.length ? `<div class="a-notice panel" role="status">${notes.map(m => `<p>${esc(m)}</p>`).join('')}</div>` : '');

    // nearby panel
    const which = tab || (businesses.length ? 'biz' : 'cam');
    let rows = '', total = 0;
    if (which === 'biz') {
      total = businesses.length;
      const shown = open.biz ? businesses : businesses.slice(0, ROWS);
      rows = shown.map((b, i) => {
        const rel = store.relative(b), cams = linked(b, proposals);
        const missing = [!b.phone && 'No phone', !b.website && 'No website'].filter(Boolean).join(' · ');
        const on = !!(cur && cur.kind === 'biz' && cur.i === i);
        return `<button type="button" class="a-row" data-act="biz" data-i="${i}" data-k="b${i}" aria-current="${on}">
          <span class="a-badge">${i + 1}</span>
          <span class="a-main"><span class="a-name">${esc(b.name)}${cams.length ? `<span class="a-cam" title="Has a camera proposal">${CAM}<span class="a-sr">Has a camera proposal</span></span>` : ''}</span>
            <span class="a-sub">${esc(b.address) || 'Address unavailable'}</span>
            ${missing || b.status === 'CLOSED_TEMPORARILY' ? `<span class="a-miss">${esc([b.status === 'CLOSED_TEMPORARILY' && 'Temporarily closed', missing].filter(Boolean).join(' · '))}</span>` : ''}</span>
          <span class="a-end mono">${esc(rel ? metres(rel.distance) : '')}</span>
        </button>`;
      }).join('');
      if (!total) {
        const st = stages.businesses;
        rows = `<p class="a-empty">${!live ? 'Business contacts load with a location search.' : running && (st === 'pending' || st === 'running') ? 'Searching nearby businesses…' : st === 'failed' ? 'Business search unavailable.' : 'No businesses returned within 100 m.'}</p>`;
      }
    } else {
      total = proposals.length;
      const shown = open.cam ? proposals : proposals.slice(0, ROWS);
      rows = shown.map(d => {
        const on = !!(cur && cur.kind === 'frame' && cur.det && cur.det.id === d.id);
        return `<button type="button" class="a-row" data-act="det" data-f="${esc(d.frame.id)}" data-d="${esc(d.id)}" data-k="d${esc(d.id)}" aria-current="${on}">
          <span class="a-thumb" data-crop="${esc(d.id)}"></span>
          <span class="a-main"><span class="a-name">${esc(d.label || 'Camera proposal')}</span>
            <span class="a-sub">${esc(d.address || short(d.frame.description, 40) || 'Street photo')}</span></span>
          <span class="a-end"><span class="mono">${esc(score(d.score))}</span>${statusPill(d.status)}</span>
        </button>`;
      }).join('');
      if (!total) rows = `<p class="a-empty">${noPhotos ? 'No public street photos within 100 m. No cameras are claimed here.' : running ? 'Checking photos…' : `No camera proposals in ${plural(frames.length, 'photo', 'photos')}. This does not rule out cameras.`}</p>`;
    }
    const isOpen = which === 'biz' ? open.biz : open.cam;
    const more = total > ROWS ? `<button type="button" class="a-more" data-act="more" data-k="more" aria-expanded="${isOpen}">${isOpen ? 'Show fewer' : 'Show ' + (total - ROWS) + ' more'}</button>` : '';
    put(parts.nearby, 'nearby', `
      <div class="a-tabs" role="group" aria-label="Nearby lists">
        <button type="button" data-act="tab" data-tab="biz" data-k="t-biz" aria-pressed="${which === 'biz'}">Businesses <b>${businesses.length}</b></button>
        <button type="button" data-act="tab" data-tab="cam" data-k="t-cam" aria-pressed="${which === 'cam'}">Camera proposals <b>${proposals.length}</b></button>
      </div>
      <div class="a-list">${rows}${more}</div>`);

    // premise card
    put(parts.card, 'card', cardHtml(cur, { live, running, proposals }));
    syncPins({ live, businesses, frames });
  }

  function cropsHtml(list) {
    return list.slice(0, 3).map(d => `<button type="button" class="a-crop" data-act="review" data-d="${esc(d.id)}" data-k="c${esc(d.id)}" aria-label="Review ${esc(d.label || 'proposal')} ${esc(score(d.score))}"><span data-crop="${esc(d.id)}"></span></button>`).join('');
  }
  function cardHtml(cur, { live, running, proposals }) {
    const all = `<button type="button" class="btn" data-act="all" data-k="all">All proposals</button>`;
    if (!cur) return `<div class="a-figure" aria-hidden="true"></div><div class="a-info"><div class="eyebrow">Selected premise</div><h2 class="a-ctitle">${running ? 'Results arrive here as they load' : 'Nothing to select yet'}</h2></div><span></span><div class="a-btns">${all}</div>`;
    if (cur.kind === 'biz') {
      const b = cur.b, rel = store.relative(b), cams = linked(b, proposals);
      const contact = [
        b.phone ? esc(b.phone) : '<span class="a-bad">No phone</span>',
        b.website && isLink(b.website) ? `<a href="${esc(b.website)}" target="_blank" rel="noopener noreferrer">Website</a>` : '<span class="a-bad">No website</span>',
      ].join(' <span class="a-dot">·</span> ');
      return `<div class="a-figure a-figure-n" aria-hidden="true">${cur.i + 1}</div>
        <div class="a-info"><div class="eyebrow a-amber">Selected premise${rel ? ` <span class="a-sep">/</span> ${esc(metres(rel.distance))}` : ''}</div>
          <h2 class="a-ctitle">${esc(b.name)}</h2>
          <p class="a-csub">${esc(b.address) || 'Address unavailable'}</p>
          <p class="a-csub">${contact}</p></div>
        <div class="a-props">${cams.length ? `<div class="eyebrow">${esc(plural(cams.length, 'camera proposal', 'camera proposals'))}</div><div class="a-crops">${cropsHtml(cams)}</div>` : '<p class="a-quiet">No camera proposal is linked to this business.</p>'}</div>
        <div class="a-btns">${cams.length ? `<button type="button" class="btn primary" data-act="review" data-d="${esc(cams[0].id)}" data-k="review">Review evidence</button>` : ''}${all}</div>`;
    }
    const f = cur.frame, rel = live ? store.relative(f) : null;
    const credit = [f.credit, f.source, f.license, f.date].filter(Boolean).map(esc).join(' <span class="a-dot">·</span> ');
    return `${f.thumbnail ? `<img class="a-figure" src="${esc(f.thumbnail)}" alt="">` : '<div class="a-figure" aria-hidden="true"></div>'}
      <div class="a-info"><div class="eyebrow a-amber">Selected photo${rel ? ` <span class="a-sep">/</span> ${esc(metres(rel.distance))}` : ''}</div>
        <h2 class="a-ctitle">${esc(short(f.description, 60) || 'Street photo')}</h2>
        <p class="a-csub">${credit || 'Credit unavailable'}</p></div>
      <div class="a-props">${cur.list.length ? `<div class="eyebrow">${esc(plural(cur.list.length, 'camera proposal', 'camera proposals'))}</div><div class="a-crops">${cropsHtml(cur.list)}</div>` : '<p class="a-quiet">No camera proposals in this photo.</p>'}</div>
      <div class="a-btns">${cur.det ? `<button type="button" class="btn primary" data-act="review" data-d="${esc(cur.det.id)}" data-k="review">Review evidence</button>` : ''}${all}</div>`;
  }

  // ---------- pin labels over the scene ----------
  function syncPins({ live, businesses, frames }) {
    const sel = store.selected, items = [];
    if (store.point()) items.push({ id: 'crash', kind: 'crash', text: live ? 'Crash point' : 'Sample location' });
    businesses.forEach((b, i) => { if (store.relative(b)) items.push({ id: 'b' + i, kind: 'biz', n: i + 1, i, on: sel.business === i, text: b.name }); });
    for (const f of frames) if (store.relative(f)) items.push({ id: 'f' + f.id, kind: (f.detections || []).length ? 'cam' : 'photo', f: f.id, on: sel.business == null && sel.frame === f.id });
    const sig = JSON.stringify(items);
    if (sig === pinSig) return;
    pinSig = sig; pins.clear(); parts.pins.textContent = '';
    for (const it of items) {
      const inner = it.kind === 'crash' ? `<span class="a-crashdot"></span><span class="a-tag">${esc(it.text)}</span>`
        : it.kind === 'biz' ? `<span class="a-pbadge">${it.n}</span>${it.on ? `<span class="a-tag">${esc(short(it.text, 28))}</span>` : ''}`
        : `<span class="a-pbadge">${CAM}</span>`;
      const act = it.kind === 'biz' ? ` data-act="biz" data-i="${it.i}"` : it.kind === 'crash' ? '' : ` data-act="frame" data-f="${esc(it.f)}"`;
      const node = el(`<div class="a-pin a-pin-${it.kind}${it.on ? ' is-on' : ''}"${act} hidden><div class="a-pin-in">${inner}</div></div>`);
      parts.pins.append(node);
      pins.set(it.id, { node, x: null, y: null, shown: false });
    }
  }
  function measure() {
    if (!parts) return;
    const r = parts.pins.getBoundingClientRect();
    origin = { x: r.left, y: r.top };
    for (const p of pins.values()) p.x = p.y = null;
  }
  function tick() {
    if (view !== 'street' || !pins.size) return;
    for (const [id, p] of pins) {
      let q = null;
      try { q = scene.project(id); } catch (e) { q = null; }
      if (!q || q.visible === false || !isFinite(q.x) || !isFinite(q.y)) {
        if (p.shown) { p.node.hidden = true; p.shown = false; }
        continue;
      }
      const x = Math.round(q.x - origin.x), y = Math.round(q.y - origin.y);
      if (x !== p.x || y !== p.y) { p.node.style.transform = `translate(${x}px,${y}px)`; p.x = x; p.y = y; }
      if (!p.shown) { p.node.hidden = false; p.shown = true; }
    }
  }

  // ---------- render and events ----------
  function render() {
    if (store.state?.mode === 'live') landing = false;
    const form = landing || forced || !store.point();
    if (form) {
      if (view !== 'form') {
        view = 'form'; parts = null; pins.clear(); pinSig = '';
        buildForm();
        try { ctx.setMode('earth'); } catch (e) { console.warn(e); }
      }
      return;
    }
    if (view !== 'street') { view = 'street'; buildStreet(); }
    update();
  }

  function onClick(e) {
    const t = e.target.closest ? e.target.closest('[data-act]') : null;
    if (!t || !wrap.contains(t)) return;
    const d = t.dataset;
    switch (d.act) {
      case 'chip': { const i = wrap.querySelector('#atlasCoord'); if (i) { i.value = d.v; setError(''); i.focus(); } break; }
      case 'sample': begin(() => store.sample()); break;
      case 'back': forced = false; render(); try { ctx.setMode('street'); } catch (err) { console.warn(err); } break;
      case 'new': forced = true; render(); { const i = wrap.querySelector('#atlasCoord'); if (i) i.focus(); } break;
      case 'tab': tab = d.tab === 'cam' ? 'cam' : 'biz'; update(); break;
      case 'more': { const which = tab || (store.businesses().length ? 'biz' : 'cam'); open[which] = !open[which]; update(); break; }
      case 'biz': store.select({ business: Number(d.i), frame: null, detection: null }); break;
      case 'frame': store.select({ business: null, frame: d.f, detection: null }); break;
      case 'det': store.select({ business: null, frame: d.f, detection: d.d }); break;
      case 'review': ctx.go('evidence/' + encodeURIComponent(d.d)); break;
      case 'all': ctx.go('evidence'); break;
    }
  }

  wrap.addEventListener('click', onClick);
  wrap.addEventListener('submit', onSubmit);
  addEventListener('resize', measure);
  const offStore = store.on(() => render());
  let offFrame = null;
  try { offFrame = typeof scene.onFrame === 'function' ? scene.onFrame(tick) : null; } catch (e) { console.warn(e); }
  render();

  return () => {
    mounted = false;
    try { offStore(); } catch (e) {}
    try { if (typeof offFrame === 'function') offFrame(); } catch (e) {}
    removeEventListener('resize', measure);
    wrap.removeEventListener('click', onClick);
    wrap.removeEventListener('submit', onSubmit);
    pins.clear(); parts = null;
    wrap.remove();
  };
}
