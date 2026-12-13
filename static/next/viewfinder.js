// Viewfinder: review one camera proposal. Photo with boxes on the left, review rail on the right.
// The decision request mirrors the classic app (static/app.js decide()):
//   POST /api/review {run_id, frame_id, detection_id, status, address, proof}
// A reviewed photo-number match can be approved directly. Manual entries
// still require an explicit match note and the reviewer's checkbox.
import { addressMatch } from './address-match.js';
import { draftsFor } from './address-drafts.js';
import { esc, score, day, crop, statusPill } from './ui.js';

const safeUrl = u => (/^https?:\/\//i.test(String(u || '')) ? String(u) : '');
const link = (url, text) => (safeUrl(url)
  ? `<a href="${esc(safeUrl(url))}" target="_blank" rel="noopener noreferrer">${esc(text)}</a>` : esc(text));
const pad2 = n => String(n).padStart(2, '0');
const brief = s => String(s || 'Public record').replace('US DOT National Address Database', 'US DOT NAD');
const route = id => 'evidence/' + encodeURIComponent(id);

const SKELETON = `
  <section class="vf-stage" aria-label="Photo">
    <header class="vf-bar">
      <a class="vf-back" href="#evidence" data-go="evidence">← Proposals</a>
      <span class="mono vf-count"></span>
      <span class="grow"></span>
      <div class="vf-zoom" role="group" aria-label="Zoom">
        <button type="button" data-z="out" aria-label="Zoom out">−</button>
        <span class="mono vf-pct" aria-hidden="true">1.0×</span>
        <button type="button" data-z="in" aria-label="Zoom in">+</button>
        <button type="button" data-z="fit" title="Fit (F)">Fit</button>
        <button type="button" data-z="box" title="Zoom to box (Z)">Zoom to box</button>
      </div>
    </header>
    <div class="vf-port">
      <div class="vf-canvas"><img alt="" draggable="false"><div class="vf-boxes"></div></div>
      <p class="vf-note"></p>
    </div>
    <p class="vf-attr mono"></p>
    <div class="vf-low">
      <div class="vf-strip" role="group" aria-label="Photos"></div>
      <p class="vf-keys mono">N next · P previous · A address · R reject<br>F fit · Z zoom to box · Esc proposals</p>
    </div>
  </section>
  <aside class="vf-rail" aria-label="Review">
    <div class="vf-rail-body"></div>
    <div class="vf-dock"></div>
    <footer class="vf-foot">
      <p>Only confirmed cameras go in the report.</p>
      <p>Public data only. Never contact a business or resident.</p>
    </footer>
  </aside>`;

export function mount(root, ctx, args) {
  const store = ctx.store;
  const drafts = draftsFor(store);
  function draftOf(id) {
    if (!drafts.has(id)) drafts.set(id, { address: '', proof: '' });
    return drafts.get(id);
  }
  // A checkbox belongs to this review visit, never to a saved draft.
  let seen = false;
  let run = store.state?.id;
  let id = (args && args[0]) || '';
  try { id = decodeURIComponent(id); } catch (e) { /* keep raw */ }

  const host = document.createElement('div');
  host.className = 'vf';
  root.appendChild(host);

  let alive = true, built = false, busy = false, error = '', loaded = false, failed = false;
  let match = null;
  let emptyFrame = null, stageFrame = null, stageKey = null, railKey = null;
  let cropNode = null, cropFor = null, addrKey = null, addr = { status: 'idle', rows: [] }, top = [];
  let cur = { list: [], idx: -1, det: null, frame: null, frames: [] };
  let $ = {}, ro = null, drag = null, moved = false;
  const view = { s: 1, tx: 0, ty: 0, fit: true, w: 0, h: 0, pw: 0, ph: 0 };
  const q = sel => host.querySelector(sel);

  // ---------- data ----------
  function resolve() {
    const list = store.proposals(), frames = store.frames();
    const idx = list.findIndex(p => p.id === id);
    let det = idx >= 0 ? list[idx] : null, frame = det ? det.frame : null;
    if (emptyFrame) {
      const f = frames.find(x => x.id === emptyFrame);
      if (f) {
        frame = f; det = null;
        const first = f.detections.find(d => d.status === 'pending') || f.detections[0];
        if (first) { emptyFrame = null; ctx.go(route(first.id)); }
      } else emptyFrame = null;
    }
    cur = { list, idx: det ? idx : -1, det, frame, frames };
  }

  function message(title, text) {
    if (ro) { ro.disconnect(); ro = null; }
    built = false; stageFrame = stageKey = railKey = null; $ = {};
    host.innerHTML = `<div class="vf-none"><div><div class="eyebrow">${esc(title)}</div><p>${esc(text)}</p>` +
      '<a class="btn" href="#evidence" data-go="evidence">← Proposals</a></div></div>';
  }

  function render() {
    if (!alive) return;
    if (!store.state) return message('Loading', 'Loading proposals…');
    run ??= store.state.id;
    if (store.state.id !== run) return message('Search changed', 'Open a proposal from the current search.');
    resolve();
    if (!cur.frame) return message('Proposal not found', 'This proposal is not in the current search.');
    if (!built) build();
    renderStage();
    renderRail();
    const detection = cur.det?.id ?? null;
    if (store.selected.frame !== cur.frame.id || store.selected.detection !== detection) {
      store.select({frame: cur.frame.id, detection, business: null});
      syncDock();
    }
  }

  // ---------- stage ----------
  function build() {
    host.innerHTML = SKELETON;
    $ = { count: q('.vf-count'), pct: q('.vf-pct'), port: q('.vf-port'), canvas: q('.vf-canvas'), img: q('.vf-canvas img'),
      boxes: q('.vf-boxes'), note: q('.vf-note'), attr: q('.vf-attr'), strip: q('.vf-strip'), body: q('.vf-rail-body'), dock: q('.vf-dock') };
    built = true; stageFrame = stageKey = railKey = null;
    const img = $.img;
    const current = () => alive && built && img === $.img && store.state?.id === run &&
      img.getAttribute('src') === cur.frame?.url;
    function unavailable() {
      if (!current()) return;
      loaded = false; failed = true; $.port.classList.remove('ready');
      $.note.textContent = 'This photo could not be loaded.'; syncDock();
    }
    img.addEventListener('load', () => {
      if (!current()) return;
      if (img.naturalWidth !== cur.frame.width || img.naturalHeight !== cur.frame.height) return unavailable();
      loaded = true; failed = false; $.port.classList.add('ready'); $.note.textContent = ''; layout(); syncDock();
    });
    img.addEventListener('error', unavailable);
    $.port.addEventListener('wheel', onWheel, { passive: false });
    $.port.addEventListener('pointerdown', onDown);
    $.port.addEventListener('pointermove', onMove);
    $.port.addEventListener('pointerup', onUp);
    $.port.addEventListener('pointercancel', onUp);
    $.port.addEventListener('dblclick', onDbl);
    $.port.addEventListener('click', e => { if (moved) { moved = false; e.preventDefault(); e.stopPropagation(); } }, true);
    if ('ResizeObserver' in window) { ro = new ResizeObserver(() => layout()); ro.observe($.port); }
  }

  const maxScale = () => Math.max(4, cur.frame && view.w ? (cur.frame.width / view.w) * 2 : 4);

  function layout() {
    const f = cur.frame;
    if (!built || !f) return;
    const pw = $.port.clientWidth, ph = $.port.clientHeight;
    if (!pw || !ph || !(f.width > 0) || !(f.height > 0)) return;
    const k = Math.min(pw / f.width, ph / f.height), w = f.width * k, h = f.height * k;
    if (!view.fit && view.w) { // keep the same image point in the centre
      const cx = (view.pw / 2 - view.tx) / (view.w * view.s), cy = (view.ph / 2 - view.ty) / (view.h * view.s);
      view.tx = pw / 2 - cx * w * view.s; view.ty = ph / 2 - cy * h * view.s;
    }
    Object.assign(view, { w, h, pw, ph });
    $.canvas.style.width = w + 'px';
    $.canvas.style.height = h + 'px';
    apply(false);
  }

  function apply(smooth) {
    if (!built || !view.w) return;
    view.s = Math.min(maxScale(), Math.max(1, view.s));
    const sw = view.w * view.s, sh = view.h * view.s;
    view.tx = sw <= view.pw ? (view.pw - sw) / 2 : Math.min(0, Math.max(view.pw - sw, view.tx));
    view.ty = sh <= view.ph ? (view.ph - sh) / 2 : Math.min(0, Math.max(view.ph - sh, view.ty));
    view.fit = view.s <= 1.0001;
    $.canvas.classList.toggle('smooth', !!smooth);
    $.canvas.style.transform = `translate(${view.tx.toFixed(2)}px,${view.ty.toFixed(2)}px) scale(${view.s.toFixed(4)})`;
    $.canvas.style.setProperty('--k', String(1 / view.s));
    $.pct.textContent = view.s.toFixed(1) + '×';
    $.port.classList.toggle('can-pan', !view.fit);
  }

  function zoomAt(next, cx, cy, smooth) {
    if (!view.w) return;
    const s0 = view.s, s1 = Math.min(maxScale(), Math.max(1, next));
    view.tx = cx - (cx - view.tx) * (s1 / s0);
    view.ty = cy - (cy - view.ty) * (s1 / s0);
    view.s = s1;
    apply(smooth);
  }
  const zoomStep = factor => zoomAt(view.s * factor, view.pw / 2, view.ph / 2, true);
  function fit() { view.s = 1; view.fit = true; apply(true); }
  function zoomBox() {
    const d = cur.det, f = cur.frame;
    if (!d || !view.w || !Array.isArray(d.box)) return;
    const k = view.w / f.width, [x0, y0, x1, y1] = d.box;
    const bw = Math.max(1, x1 - x0) * k, bh = Math.max(1, y1 - y0) * k;
    view.s = Math.min(maxScale(), Math.max(1, Math.min(view.pw / (bw * 2.5), view.ph / (bh * 2.5))));
    view.tx = view.pw / 2 - ((x0 + x1) / 2) * k * view.s;
    view.ty = view.ph / 2 - ((y0 + y1) / 2) * k * view.s;
    apply(true);
  }

  function onWheel(e) {
    if (!loaded) return;
    const dy = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
    if (view.fit && dy > 0) return; // nothing to zoom out of: let the page scroll
    e.preventDefault();
    const r = $.port.getBoundingClientRect();
    zoomAt(view.s * Math.exp(-dy * 0.002), e.clientX - r.left, e.clientY - r.top, false);
  }
  function onDown(e) {
    moved = false;
    if (e.button !== 0 || !loaded) return;
    drag = { id: e.pointerId, x: e.clientX, y: e.clientY, tx: view.tx, ty: view.ty, on: false };
  }
  function onMove(e) {
    if (!drag || e.pointerId !== drag.id) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!drag.on) {
      if (view.fit || Math.hypot(dx, dy) < 4) return;
      drag.on = true; moved = true;
      try { $.port.setPointerCapture(e.pointerId); } catch (_) { /* ignore */ }
      $.port.classList.add('dragging');
    }
    view.tx = drag.tx + dx; view.ty = drag.ty + dy;
    apply(false);
  }
  function onUp(e) {
    if (!drag || e.pointerId !== drag.id) return;
    if (drag.on) { try { $.port.releasePointerCapture(e.pointerId); } catch (_) { /* ignore */ } }
    if ($.port) $.port.classList.remove('dragging');
    drag = null;
  }
  function onDbl(e) {
    if (!loaded || e.target.closest('button')) return;
    if (!view.fit) return fit();
    if (cur.det) zoomBox();
    if (view.fit) { const r = $.port.getBoundingClientRect(); zoomAt(2.5, e.clientX - r.left, e.clientY - r.top, true); }
  }

  function renderStage() {
    const f = cur.frame, frames = cur.frames, fi = frames.indexOf(f);
    $.count.textContent = `PHOTO ${fi + 1} / ${frames.length}`;
    if (stageFrame !== f.id) {
      stageFrame = f.id; loaded = false; failed = false;
      view.s = 1; view.fit = true; view.w = 0;
      $.port.classList.remove('ready');
      $.note.textContent = 'Loading photo…';
      $.img.alt = f.description || 'Street photo';
      $.img.src = f.url;
      layout();
    }
    const key = JSON.stringify([f.id, cur.det && cur.det.id, frames.map(x => [x.id, x.thumbnail, x.detections.map(d => [d.id, d.status, d.box, d.score])])]);
    if (key === stageKey) return;
    stageKey = key;

    const frag = document.createDocumentFragment();
    for (const d of f.detections) {
      if (!Array.isArray(d.box) || d.box.length < 4) continue;
      const active = !!cur.det && d.id === cur.det.id, [x0, y0, x1, y1] = d.box;
      const b = document.createElement(active ? 'div' : 'button');
      b.className = 'vf-box' + (active ? ' is-current' : '') + (d.status === 'rejected' ? ' is-rejected' : '');
      b.style.left = (x0 / f.width * 100) + '%';
      b.style.top = (y0 / f.height * 100) + '%';
      b.style.width = (Math.max(1, x1 - x0) / f.width * 100) + '%';
      b.style.height = (Math.max(1, y1 - y0) / f.height * 100) + '%';
      if (active) {
        b.dataset.detection = d.id;
        const tag = document.createElement('span');
        tag.className = 'vf-tag mono' + (y0 / f.height < 0.07 ? ' below' : '');
        tag.textContent = score(d.score) || 'Manual';
        b.appendChild(tag);
      } else {
        b.type = 'button';
        b.dataset.go = route(d.id);
        b.setAttribute('aria-label', `Open ${d.status || 'pending'} proposal${score(d.score) ? ', score ' + score(d.score) : ''}`);
      }
      frag.appendChild(b);
    }
    $.boxes.replaceChildren(frag);

    const parts = [
      f.credit && esc(f.credit),
      f.source && link(f.source_url, f.source),
      f.license && link(f.license_url, f.license),
      f.date && esc(day(f.date)),
      f.width && f.height && `${esc(f.width)} × ${esc(f.height)} px`,
    ].filter(Boolean);
    $.attr.innerHTML = parts.join('<span class="sep" aria-hidden="true">/</span>');

    $.strip.innerHTML = frames.map((x, i) => {
      const pending = x.detections.filter(d => d.status === 'pending').length;
      return `<button type="button" class="vf-thumb" data-frame="${esc(x.id)}"${x === f ? ' aria-current="true"' : ''} ` +
        `aria-label="Photo ${i + 1} of ${frames.length}${pending ? ', ' + pending + ' pending' : x.detections.length ? '' : ', no proposals'}">` +
        `<img src="${esc(x.thumbnail || x.url)}" alt="" loading="lazy" draggable="false"><span class="mono">${pad2(i + 1)}</span>` +
        (pending ? '<i class="vf-dot"></i>' : '') + '</button>';
    }).join('');
  }

  // ---------- rail ----------
  function renderRail() {
    const { det, frame, list, idx } = cur;
    const sample = store.state.mode === 'sample';
    const hint = store.state.checks?.drafts?.[frame.id];
    const next = addressMatch(store.state, frame, det);
    const key = JSON.stringify([next?.key, hint?.reason, store.state.auto_review?.state, det ? [det.id, det.status, det.address, det.proof, det.label, det.score, det.address_source, det.address_url] : frame.id, idx, list.length, sample]);
    match = next;
    if (key !== railKey) { railKey = key; buildRail(sample); }
    if (!sample && det && det.status === 'pending') loadAddresses(frame);
    syncDock();
  }

  function buildRail(sample) {
    const { det, frame, list, idx } = cur;
    const active = document.activeElement;
    const fk = active && host.contains(active) ? active.getAttribute('data-f') : null;
    const sel = fk && active.selectionStart != null ? [active.selectionStart, active.selectionEnd] : null;
    const nav = `<span class="grow"></span>
      <button type="button" class="vf-nav" data-step="-1" data-f="prev" aria-label="Previous proposal" title="Previous (P)"${list.length < (det ? 2 : 1) ? ' disabled' : ''}>←</button>
      <button type="button" class="vf-nav" data-step="1" data-f="next" aria-label="Next proposal" title="Next (N)"${list.length < (det ? 2 : 1) ? ' disabled' : ''}>→</button>`;

    if (!det) {
      addrKey = null;
      $.body.innerHTML = `<div class="vf-head"><span class="eyebrow">No proposal</span>${nav}</div>
        <div class="vf-title"><h2>No proposals in this photo</h2></div>
        <p class="vf-quiet">The detector proposed no camera here. Pick another photo, or go back to the proposals.</p>`;
      $.dock.innerHTML = '';
      return;
    }

    const draft = det.status === 'pending' ? draftOf(det.id) : null, sc = score(det.score);
    if (!draft) seen = false;
    let html = `<div class="vf-head"><span class="eyebrow">Proposal <b>${idx + 1} / ${list.length}</b></span>${nav}</div>
      <div class="vf-title"><h2>${esc(det.label || 'Camera candidate')}</h2>${statusPill(det.status)}</div>
      <div class="vf-crop"></div>
      <div class="vf-conf"><span class="eyebrow">Confidence</span><span class="mono">${esc(sc || 'Manual')}</span><div class="vf-track"><i></i></div></div>`;
    let dock = '<p class="vf-error" role="alert" hidden></p>';

    if (det.status === 'pending' && sample) {
      html += '<p class="vf-quiet">Practice photo. Inspect the proposal or reject it. Sample photos cannot enter a report.</p>';
      dock += `<div class="vf-actions"><button type="button" class="btn danger" data-act="reject">Reject</button>
        <button type="button" class="btn accent" data-step="1"${list.length < 2 ? ' disabled' : ''}>Next proposal</button></div>`;
    } else if (det.status === 'pending') {
      const hint = store.state.checks?.drafts?.[frame.id];
      const pending = store.state.running || ['running','waiting'].includes(store.state.auto_review?.state);
      const manual = draft.edited || draft.address || draft.proof;
      if (match) {
        html += `<section class="vf-match">
          <div class="eyebrow">Number match · verify in photo</div>
          <strong>${esc(match.address)}</strong>
          <div class="vf-number"></div>
          <p>Number ${esc(match.number)} matches one ${link(match.url, match.source)} record.</p>
          <button type="button" class="vf-custom" data-act="edit-match">Use a different address</button>
        </section>`;
      } else {
        const why = pending ? 'Checking the photo for a building number…' :
          !hint?.address ? hint?.reason || 'No unique number match. Check the building in the photo.' :
          frame.detections.length > 1 ? 'Multiple proposals in this photo. Match each fixture to its building.' :
          'This address needs a separate check.';
        html += `<p class="vf-why">${esc(why)}</p>`;
      }
      html += `<div class="vf-form"${match && !manual ? ' hidden' : ''}>` + `
        <label class="vf-label" for="vf-address">Which address is this building?</label>
        <input id="vf-address" class="vf-input" data-f="address" type="text" maxlength="220" autocomplete="off" spellcheck="false" placeholder="Number, street, city, state ZIP" value="${esc(draft.address)}">
        <div class="vf-cands" role="group" aria-label="Nearby address records"></div>
        <label class="vf-label" for="vf-proof">How does the building match?</label>
        <input id="vf-proof" class="vf-input" data-f="proof" type="text" maxlength="500" autocomplete="off" placeholder="Name on canopy matches the city hotel list" value="${esc(draft.proof)}">
        <label class="vf-check"><input type="checkbox" data-f="seen"${seen ? ' checked' : ''}><span>I can see the camera and verify this address.</span></label>
      </div>`;
      dock += `<p class="vf-need" id="vf-need"></p>
        <div class="vf-actions">
          <button type="button" class="btn danger" data-act="reject" data-f="reject" title="Reject (R)">Reject</button>
          <button type="button" class="btn accent" data-act="confirm" data-f="confirm" aria-describedby="vf-need" disabled>Confirm camera</button>
        </div>`;
    } else {
      html += det.status === 'confirmed'
        ? `<div class="vf-saved">
            <div class="eyebrow">Confirmed address</div><p class="vf-lead">${esc(det.address)}</p>
            <div class="eyebrow">Building match</div><p>${esc(det.proof)}</p>
            <p class="vf-quiet">Address source: ${link(det.address_url, det.address_source || 'Reviewer')}</p>
          </div>`
        : '<div class="vf-saved"><p class="vf-quiet">Rejected by reviewer. It will not appear in the report.</p></div>';
      dock += '<div class="vf-actions one"><button type="button" class="btn" data-act="reopen" data-f="reopen">Reopen for review</button></div>';
    }
    $.body.innerHTML = html;
    $.dock.innerHTML = dock;
    if (match && q('.vf-number')) {
      q('.vf-number').appendChild(crop(frame, match.box));
      const edited = draft.edited || draft.address || draft.proof;
      if (edited) q('.vf-match').hidden = true;
      else {
        const btn = q('[data-act="confirm"]');
        btn.dataset.act = 'approve-match';
        btn.textContent = 'Approve camera & address';
      }
    }

    if (cropFor !== det.id && Array.isArray(det.box) && det.box.length >= 4) { cropNode = crop(frame, det.box); cropFor = det.id; }
    if (cropNode) q('.vf-crop').appendChild(cropNode);
    const bar = q('.vf-track i');
    if (bar) bar.style.width = (typeof det.score === 'number' ? Math.max(0, Math.min(1, det.score)) * 100 : 0) + '%';
    if (!sc) q('.vf-track').hidden = true;
    renderCands();

    if (fk) {
      const again = q(`[data-f="${fk}"]`);
      if (again && !again.disabled) {
        again.focus({ preventScroll: true });
        if (sel) { try { again.setSelectionRange(sel[0], sel[1]); } catch (_) { /* not a text field */ } }
      }
    }
  }

  // Address candidates: the same call and merge the classic app uses (loadAddresses / addressOptions).
  function loadAddresses(frame) {
    const s = store.state, known = Array.isArray(s.addresses) ? s.addresses : [];
    const stage = s.stages && s.stages.addresses;
    const key = JSON.stringify([run, frame.id, known.length, stage]);
    if (key === addrKey) return;
    addrKey = key;
    if (!known.length && s.running && (stage === 'pending' || stage === 'running')) {
      addr = { status: 'searching', rows: [] };
      return renderCands();
    }
    if (addr.status === 'idle') { addr = { status: 'loading', rows: known }; renderCands(); }
    store.api('addresses?' + new URLSearchParams({run_id:run, frame_id:frame.id})).then(data => {
      if (!alive || key !== addrKey || store.state?.id !== run || cur.frame?.id !== frame.id) return;
      const rows = data && Array.isArray(data.addresses) ? data.addresses : [];
      const used = new Set(rows.map(r => r.address));
      const rest = (store.state && Array.isArray(store.state.addresses) ? store.state.addresses : []).filter(r => !used.has(r.address));
      addr = { status: 'done', rows: [...rows, ...rest] };
      renderCands();
    }).catch(e => {
      console.warn(e);
      if (!alive || key !== addrKey || store.state?.id !== run || cur.frame?.id !== frame.id) return;
      addr = { status: 'error', rows: known };
      renderCands();
    });
  }

  function renderCands() {
    const box = q('.vf-cands');
    if (!box) return;
    const query = q('#vf-address')?.value.trim().toLowerCase() || '';
    const terms = query.split(/[ ,]+/).filter(Boolean);
    const rows = addr.rows.filter(r => r && r.complete && r.address);
    const selected = rows.find(r => r.address.toLowerCase() === query);
    top = selected ? [selected] : rows.filter(r => terms.every(t => r.address.toLowerCase().includes(t))).slice(0, 5);
    if (!top.length) {
      box.innerHTML = `<p class="vf-quiet">${addr.status === 'loading' || addr.status === 'idle' ? 'Looking up nearby addresses…'
        : addr.status === 'searching' ? 'Searching public address records…' : rows.length && query ? 'No matching record. You can enter a verified address.' : 'No address records near this photo'}</p>`;
      return;
    }
    const kind = drafts.get(cur.det.id)?.ranked ? 'First ranked address' : 'Selected address';
    box.innerHTML = (selected ? `<div class="eyebrow" role="status">${kind} · Unverified</div>` : '') +
      top.map((r, i) => `<button type="button" class="vf-cand" data-cand="${i}" data-f="cand${i}" aria-pressed="false" title="${esc(r.address + ' · ' + (r.source || 'Public record'))}">` +
      `<span>${esc(r.address)}</span><small class="mono">${Number.isFinite(r.distance) ? Math.round(r.distance) + ' m · ' : ''}${esc(brief(r.source))}</small></button>`).join('');
    if (selected) box.insertAdjacentHTML('beforeend', '<button type="button" class="vf-custom" data-act="change-address">Choose another address</button>');
    markCands();
  }
  function markCands() {
    const d = cur.det && drafts.get(cur.det.id), value = d ? d.address.trim().toLowerCase() : '';
    for (const b of host.querySelectorAll('.vf-cand')) {
      const row = top[Number(b.dataset.cand)];
      b.setAttribute('aria-pressed', String(!!row && !!value && String(row.address).toLowerCase() === value));
    }
  }

  // Same gate as the classic form: photo loaded, checkbox ticked, address required, match note of 5+ characters.
  function canConfirm() {
    const d = cur.det && cur.det.status === 'pending' && drafts.get(cur.det.id);
    return !!(store.state?.id === run && store.state.mode === 'live' &&
      d && loaded && !busy && seen && d.address.trim() && d.proof.trim().length >= 5);
  }
  function showManual() {
    const d = draftOf(cur.det.id);
    d.edited = true;
    const card = q('.vf-match');
    if (card) card.hidden = true;
    const form = q('.vf-form');
    if (form) form.hidden = false;
    const btn = q('[data-act="approve-match"]');
    if (btn) btn.dataset.act = 'confirm';
    syncDock();
  }
  function canApprove() {
    const d = drafts.get(cur.det?.id);
    return !!(match && loaded && !busy && d && !d.address && !d.proof && !d.edited &&
      store.state?.id === run && cur.det?.status === 'pending' &&
      $.img.getAttribute('src') === cur.frame.url && $.img.naturalWidth === cur.frame.width &&
      $.img.naturalHeight === cur.frame.height && store.selected.detection === cur.det.id &&
      store.selected.frame === cur.frame.id && q('.vf-box.is-current')?.dataset.detection === cur.det.id);
  }
  function syncDock() {
    if (!built || !$.dock) return;
    const err = $.dock.querySelector('.vf-error');
    if (err) { err.textContent = error; err.hidden = !error; }
    const confirm = $.dock.querySelector('[data-act="confirm"]'), need = $.dock.querySelector('.vf-need');
    if (confirm) { confirm.disabled = !canConfirm(); confirm.textContent = busy ? 'Saving…' : 'Confirm camera'; }
    const quick = $.dock.querySelector('[data-act="approve-match"]');
    if (quick) {
      quick.disabled = !canApprove();
      quick.textContent = busy ? 'Saving…' : 'Approve camera & address';
      need.textContent = !loaded ? 'Waiting for the original photo.' :
        'Approve only if you can see the camera on ' + match.address + ' and verify the number.';
    } else if (need && cur.det) {
      const d = draftOf(cur.det.id), missing = [];
      if (!loaded) missing.push(failed ? 'a photo that loads' : 'the photo');
      if (!d.address.trim()) missing.push('address');
      if (d.proof.trim().length < 5) missing.push('match note');
      if (!seen) missing.push('checkbox');
      need.textContent = missing.length ? 'Needs ' + missing.join(' · ') : '';
    }
    for (const b of $.dock.querySelectorAll('[data-act="reject"],[data-act="reopen"]')) b.disabled = busy;
  }

  async function decide(status, proposed = null) {
    const det = cur.det, frame = cur.frame;
    if (busy || !alive || !built || !det || !frame || store.state?.id !== run) return;
    const draft = draftOf(det.id);
    const address = proposed?.address || (status === 'confirmed' ? draft.address.trim() : '');
    const proof = proposed?.proof || (status === 'confirmed' ? draft.proof.trim() : '');
    if (status === 'confirmed' && !(proposed ? canApprove() : canConfirm())) { error = 'Enter a postal address and a building match, then tick the box.'; return syncDock(); }
    busy = true; error = ''; syncDock();
    let saved = false;
    try {
      if (proposed) {
        await store.refresh();
        if (!alive || !built || !loaded || store.state?.id !== run || cur.det?.id !== det.id ||
            store.selected.detection !== det.id || match?.key !== proposed.key || draft.edited ||
            location.hash !== '#' + route(det.id)) throw new Error('The match changed. Check the latest photo and address.');
      }
      const response = await store.api('review', { run_id: run, frame_id: frame.id, detection_id: det.id, status, address, proof });
      if (store.state?.id !== run) return;
      if (response.id !== run) throw new Error('This search has changed. Refresh the review.');
      saved = true;
      drafts.delete(det.id);
      seen = false;
      await store.refresh();
    } catch (e) {
      error = (saved ? 'Saved, but the list could not be refreshed: ' : '') + ((e && e.message) || 'The request failed.');
    } finally {
      busy = false;
      if (alive && store.state?.id === run) syncDock();
    }
    if (!alive || store.state?.id !== run || cur.det?.id !== det.id || cur.frame?.id !== frame.id) return;
    if (!saved || status === 'pending' || error) return render();
    const list = store.proposals(), at = list.findIndex(p => p.id === det.id);
    if (at < 0 || list[at].status !== status) return;
    const order = [...list.slice(at + 1), ...list.slice(0, Math.max(0, at))];
    const next = order.find(p => p.status === 'pending' && p.id !== det.id);
    ctx.go(next ? route(next.id) : 'evidence');
  }

  function step(n) {
    const { list, idx, det } = cur;
    if (!list.length || (det && list.length < 2)) return;
    const to = det ? (idx + n + list.length) % list.length : (n > 0 ? 0 : list.length - 1);
    open(list[to].id);
  }
  function open(target) {
    if (target === id) { emptyFrame = null; render(); } else ctx.go(route(target));
  }

  // ---------- events ----------
  function uncheck() {
    seen = false;
    const tick = q('[data-f="seen"]');
    if (tick) tick.checked = false;
  }
  function onClick(e) {
    const t = e.target.closest('[data-go],[data-step],[data-z],[data-frame],[data-cand],[data-act]');
    if (!t || !host.contains(t) || t.disabled) return;
    const d = t.dataset;
    if (d.go !== undefined) { e.preventDefault(); ctx.go(d.go); }
    else if (d.step) step(Number(d.step));
    else if (d.z) { if (d.z === 'in') zoomStep(1.5); else if (d.z === 'out') zoomStep(1 / 1.5); else if (d.z === 'fit') fit(); else zoomBox(); }
    else if (d.frame !== undefined) {
      const f = store.frames().find(x => x.id === d.frame);
      if (!f || (cur.det && f === cur.frame)) return;
      const first = f.detections.find(x => x.status === 'pending') || f.detections[0];
      if (first) open(first.id);
      else {
        if (cur.det) uncheck();
        emptyFrame = f.id;
        render();
      }
    } else if (d.cand !== undefined) {
      const row = top[Number(d.cand)];
      if (!row || !cur.det) return;
      const draft = draftOf(cur.det.id);
      if (draft.address !== row.address) uncheck();
      Object.assign(draft, { edited: true, selected: true, ranked: false, address: row.address });
      const input = q('[data-f="address"]'), proof = q('[data-f="proof"]');
      if (input) input.value = row.address;
      error = ''; renderCands(); syncDock();
      if (proof) proof.focus();
    } else if (d.act === 'change-address') {
      const input = q('#vf-address');
      input.value = '';
      input.dispatchEvent(new Event('input', { bubbles: true }));
      input.focus();
    } else if (d.act === 'edit-match') {
      showManual();
      q('#vf-address').focus();
    } else if (d.act === 'approve-match' && match) decide('confirmed', match);
    else if (d.act === 'confirm') decide('confirmed');
    else if (d.act === 'reject') decide('rejected');
    else if (d.act === 'reopen') decide('pending');
  }
  function onInput(e) {
    const k = e.target && e.target.getAttribute && e.target.getAttribute('data-f');
    if (!cur.det || !k) return;
    const d = draftOf(cur.det.id);
    if (k === 'address' || k === 'proof') d.edited = true;
    if (k === 'address') {
      if (d.address !== e.target.value) { uncheck(); d.selected = false; d.ranked = false; }
      d.address = e.target.value;
      if (e.type === 'input') renderCands();
    }
    else if (k === 'proof') { if (d.proof !== e.target.value) uncheck(); d.proof = e.target.value; }
    else if (k === 'seen') seen = !!e.target.checked;
    else return;
    error = '';
    syncDock();
  }
  function onFieldKey(e) {
    if (e.key !== 'Enter' || e.isComposing) return;
    const k = e.target.getAttribute && e.target.getAttribute('data-f');
    if (k === 'address') { e.preventDefault(); const p = q('[data-f="proof"]'); if (p) p.focus(); }
    else if (k === 'proof') { e.preventDefault(); if (canConfirm()) decide('confirmed'); }
  }
  function onKey(e) {
    if (!alive || e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey) return;
    const t = e.target;
    if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName || ''))) return;
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    if (k === 'Escape') ctx.go('evidence');
    else if (!built) return;
    else if (k === 'n' || k === 'j') step(1);
    else if (k === 'p' || k === 'k') step(-1);
    else if (k === 'a') { const a = q('[data-f="address"]'); if (!a) return; if (match && q('.vf-form').hidden) showManual(); a.focus(); }
    else if (k === 'r') { if (!cur.det || cur.det.status !== 'pending') return; decide('rejected'); }
    else if (k === 'f') fit();
    else if (k === 'z') zoomBox();
    else return;
    e.preventDefault();
  }

  host.addEventListener('click', onClick);
  host.addEventListener('input', onInput);
  host.addEventListener('change', onInput);
  host.addEventListener('keydown', onFieldKey);
  document.addEventListener('keydown', onKey);
  const off = store.on(what => { if (what !== 'select') render(); });
  render();

  return function unmount() {
    alive = false;
    seen = false;
    document.removeEventListener('keydown', onKey);
    host.removeEventListener('click', onClick);
    host.removeEventListener('input', onInput);
    host.removeEventListener('change', onInput);
    host.removeEventListener('keydown', onFieldKey);
    if (typeof off === 'function') off();
    if (ro) { ro.disconnect(); ro = null; }
    host.remove();
  };
}
