// #evidence: contact sheet of camera proposals. #evidence/<detection id>: viewfinder review.
// Reads through store only. The one write here is Reject, which mirrors the classic review request.
import { esc, el, day, crop, statusPill } from './ui.js';
import { draftsFor, proposalAddress, reviewAll, pendingLeads } from './address-drafts.js';
import { openLeadSheet } from './lead-sheet.js';

const FILTERS = [['all', 'All'], ['pending', 'Pending'], ['confirmed', 'Confirmed'], ['rejected', 'Rejected']];
const SORTS = [['score', 'Confidence'], ['date', 'Photo date']];
const pad2 = n => String(n).padStart(2, '0');
const pct = s => (typeof s === 'number' && isFinite(s) ? Math.round(s * 100) + '%' : 'Manual');
const year = f => (f && typeof f.date === 'string' && /^\d{4}/.test(f.date) ? f.date.slice(0, 4) : '');
const idOf = v => (v && typeof v === 'object' ? v.id : v) ?? null;

export function mount(root, ctx, args) {
  let wanted = args && args[0] ? args[0] : null;
  try { if (wanted) wanted = decodeURIComponent(wanted); } catch (e) { /* keep the raw id */ }
  if (!wanted) return sheet(root, ctx, null);

  // Viewfinder is another module. Load it lazily; if it is missing or throws, show the sheet instead.
  let gone = false, inner = null;
  const fallback = () => { if (!gone) { root.textContent = ''; inner = sheet(root, ctx, wanted); } };
  import('./viewfinder.js').then(mod => {
    if (gone) return;
    try { inner = mod.mount(root, ctx, args) || null; } catch (e) { console.warn(e); fallback(); }
  }, e => { console.warn('Viewfinder unavailable, showing the contact sheet.', e); fallback(); });
  return () => { gone = true; if (typeof inner === 'function') { try { inner(); } catch (e) { console.warn(e); } } };
}

function sheet(root, ctx, preselect) {
  const { store } = ctx;
  const drafts = draftsFor(store);
  let reviewing = false, notice = '', lastRun = store.state?.id;
  let filter = 'all', sort = 'score', busy = false, error = '', gridKey = '', barKey = '', shellFor = '';
  let visible = [];

  const node = el('<section class="sheet" aria-label="Camera proposals"></section>');
  root.append(node);

  const all = () => store.proposals().map((p, i) => ({
    ...p, n: i + 1, display: proposalAddress(store.state, p, drafts.get(p.id))
  }));
  const selectedId = () => idOf(store.selected.detection);
  const pick = p => store.select({ frame: p ? p.frame.id : null, detection: p ? p.id : null });
  const open = p => ctx.go('evidence/' + encodeURIComponent(p.id));

  if (preselect) {
    const hit = store.proposals().find(p => p.id === preselect);
    if (hit) pick(hit);
  }

  function emptyState(kind) {
    const s = store.state;
    const copy = kind === 'none'
      ? ['No search yet', 'Run a search from <a href="#atlas">Atlas</a>.']
      : kind === 'searching'
        ? ['Searching', s.frames.length ? `${s.frames.length} ${s.frames.length === 1 ? 'photo' : 'photos'} found. Checking them for cameras.` : 'Looking for public street photos within 100 m.']
        : kind === 'frames'
          ? ['No photos', 'No public street photos within 100 m. No cameras are claimed here.']
          : ['No proposals', `${s.frames.length} ${s.frames.length === 1 ? 'photo' : 'photos'} checked, no camera proposals. You can mark one by hand in the <a href="/">classic review</a>.`];
    node.innerHTML = `<div class="sheet-in"><header class="sheet-head"><h1>Camera proposals</h1></header>
      <div class="sheet-empty"><div class="eyebrow">${copy[0]}</div><p>${copy[1]}</p></div></div>`;
    shellFor = ''; gridKey = ''; barKey = ''; visible = [];
  }

  function shell() {
    node.innerHTML = `<div class="sheet-in">
      <header class="sheet-head">
        <div><h1>Camera proposals</h1><p class="sheet-sub">Only proposals a reviewer confirms go in the report.</p></div>
        <div class="sheet-progress"><span class="mono" data-k="reviewed"></span>
          <div class="sheet-meter" role="progressbar" aria-label="Proposals reviewed" aria-valuemin="0"><i></i></div></div>
      </header>
      <div class="sheet-tools">
        <div class="sheet-tabs" role="group" aria-label="Filter by status">
          ${FILTERS.map(([k, label]) => `<button type="button" data-filter="${k}">${label} <b class="mono" data-n="${k}"></b></button>`).join('')}
        </div>
        <div class="sheet-sort" role="group" aria-label="Sort by">
          <span class="eyebrow">Sort</span>
          ${SORTS.map(([k, label]) => `<button type="button" data-sort="${k}">${label}</button>`).join('')}
        </div>
        <div class="sheet-bulk" hidden>
          <button type="button" class="btn" data-act="print-leads" hidden>Print unverified leads</button>
          <button type="button" class="btn accent" data-act="review-all" title="Use the first ranked public address for each pending proposal without a draft or photo-number match. All leads stay unverified. No cameras are confirmed.">Review all</button>
        </div>
      </div>
      <p class="sheet-notice" role="status"></p>
      <div class="sheet-grid" role="listbox" aria-label="Camera proposals"></div>
      <p class="sheet-none" hidden></p>
    </div>
    <div class="sheet-bar" hidden></div>`;
    shellFor = 'list';
    for (const b of node.querySelectorAll('[data-filter]')) b.onclick = () => { filter = b.dataset.filter; render(); };
    for (const b of node.querySelectorAll('[data-sort]')) b.onclick = () => { sort = b.dataset.sort; render(); };
    node.querySelector('[data-act="review-all"]').onclick = async () => {
      if (reviewing || store.state?.mode !== 'live') return;
      const run = store.state.id;
      reviewing = true; notice = ''; render();
      try {
        const n = await reviewAll(store, () => node.isConnected);
        if (store.state?.id !== run) return;
        notice = n ? `${n} unverified ${n === 1 ? 'lead' : 'leads'} added from the first ranked address per photo. Check each building before confirmation.`
          : 'No new leads. Existing drafts and photo matches were kept. Check any unmatched buildings manually.';
      } finally {
        reviewing = false;
        if (node.isConnected) render();
      }
    };
    node.querySelector('[data-act="print-leads"]').onclick = () => {
      if (!openLeadSheet(store.state, pendingLeads(store))) {
        notice = 'Could not open the lead sheet. Check your pending addresses and allow pop-ups for this page.';
        render();
      }
    };
  }

  function card(p, selected) {
    const c = el(`<article class="sheet-card" role="option" data-id="${esc(p.id)}" aria-selected="${selected}" tabindex="${selected ? 0 : -1}">
      <div class="sheet-shot"><span class="mono sheet-idx">${pad2(p.n)}</span><span class="mono sheet-score">${esc(pct(p.score))}</span></div>
      <div class="sheet-body">
        ${p.display.label ? `<div class="eyebrow sheet-hint">${esc(p.display.label)}</div>` : ''}
        <div class="sheet-addr${p.address || p.display.label ? '' : ' unset'}">${esc(p.display.text)}</div>
        <div class="sheet-meta">${statusPill(p.status)}<span class="grow"></span><span class="mono">${esc([year(p.frame), p.frame.source].filter(Boolean).join(' · '))}</span></div>
      </div></article>`);
    c.querySelector('.sheet-shot').prepend(crop(p.frame, p.box));
    c.onclick = () => pick(p);
    c.ondblclick = () => open(p);
    c.onfocus = () => { if (selectedId() !== p.id) pick(p); };
    return c;
  }

  function bar(p) {
    const box = node.querySelector('.sheet-bar');
    if (!box) return;
    const key = p ? JSON.stringify([p.id, p.status, p.display, p.n, busy, error]) : '';
    if (key === barKey) return;
    barKey = key;
    const hadFocus = box.contains(document.activeElement);
    box.hidden = !p;
    box.textContent = '';
    if (!p) return;
    const pending = p.status === 'pending';
    const inner = el(`<div class="sheet-bar-in">
      <div class="sheet-thumb"></div>
      <div class="sheet-sel">
        <div class="eyebrow">${pad2(p.n)} · ${esc(p.label || 'Camera proposal')}${p.display.label ? ' · ' + esc(p.display.label) : ''}</div>
        <div class="sheet-sel-addr">${esc(p.display.text)}</div>
        <div class="sheet-sel-src">${esc([p.frame.source, day(p.frame.date)].filter(Boolean).join(' · '))}</div>
      </div>
      <span class="grow"></span>
      <span class="sheet-msg" role="status" aria-live="polite">${esc(error)}</span>
      <button type="button" class="btn danger" data-act="reject" ${pending && !busy ? '' : 'disabled'} title="${pending ? 'Reject (R)' : 'Already ' + esc(p.status) + '. Reopen it in the photo view.'}">Reject</button>
      <button type="button" class="btn primary" data-act="inspect" title="Inspect photo (Enter)">Inspect photo</button>
    </div>`);
    inner.querySelector('.sheet-thumb').append(crop(p.frame, p.box, { pad: 2.4 }));
    inner.querySelector('[data-act="reject"]').onclick = () => reject(p);
    inner.querySelector('[data-act="inspect"]').onclick = () => open(p);
    box.append(inner);
    if (hadFocus) inner.querySelector('[data-act="inspect"]').focus({ preventScroll: true });
  }

  function markSelection() {
    const id = selectedId();
    for (const c of node.querySelectorAll('.sheet-card')) {
      const on = c.dataset.id === id;
      c.setAttribute('aria-selected', on);
      c.tabIndex = on ? 0 : -1;
    }
    if (!visible.some(p => p.id === id)) { const first = node.querySelector('.sheet-card'); if (first) first.tabIndex = 0; }
    bar(visible.find(p => p.id === id) || null);
  }

  function render() {
    const s = store.state;
    if (!s) return emptyState('none');
    if (!s.frames.length) return emptyState(s.running ? 'searching' : 'frames');
    const list = all();
    if (!list.length) return emptyState(s.running ? 'searching' : 'proposals');
    if (shellFor !== 'list') shell();

    const count = k => (k === 'all' ? list.length : list.filter(p => p.status === k).length);
    const reviewed = list.length - count('pending');
    if (s.id !== lastRun) { lastRun = s.id; notice = ''; }
    const bulk = node.querySelector('.sheet-bulk');
    bulk.hidden = s.mode !== 'live' || reviewed === list.length;
    const review = bulk.querySelector('[data-act="review-all"]');
    review.disabled = reviewing || busy;
    review.textContent = reviewing ? 'Ranking addresses…' : 'Review all';
    const print = bulk.querySelector('[data-act="print-leads"]');
    print.hidden = !pendingLeads(store).length;
    print.disabled = reviewing || busy;
    node.querySelector('.sheet-notice').textContent = bulk.hidden ? '' : notice;
    node.querySelector('[data-k="reviewed"]').textContent = `${reviewed} of ${list.length} reviewed`;
    const meter = node.querySelector('.sheet-meter');
    meter.setAttribute('aria-valuemax', list.length); meter.setAttribute('aria-valuenow', reviewed);
    meter.firstElementChild.style.width = (list.length ? reviewed / list.length * 100 : 0) + '%';
    for (const b of node.querySelectorAll('[data-filter]')) {
      b.setAttribute('aria-pressed', b.dataset.filter === filter);
      b.querySelector('b').textContent = count(b.dataset.filter);
    }
    for (const b of node.querySelectorAll('[data-sort]')) b.setAttribute('aria-pressed', b.dataset.sort === sort);

    visible = list.filter(p => filter === 'all' || p.status === filter);
    if (sort === 'date') visible.sort((a, b) => String(b.frame.date || '').localeCompare(String(a.frame.date || '')) || a.n - b.n);

    const key = JSON.stringify([s.id, filter, sort, visible.map(p => [p.id, p.status, p.display, p.score, p.n, p.box])]);
    const grid = node.querySelector('.sheet-grid'), none = node.querySelector('.sheet-none');
    if (key !== gridKey) {
      gridKey = key;
      const hadFocus = grid.contains(document.activeElement);
      const id = selectedId();
      grid.textContent = '';
      for (const p of visible) grid.append(card(p, p.id === id));
      none.hidden = visible.length > 0;
      none.textContent = visible.length ? '' : `No ${filter} proposals.`;
      if (hadFocus) { const c = grid.querySelector('[aria-selected="true"]') || grid.firstElementChild; if (c) c.focus({ preventScroll: true }); }
    }
    markSelection();
  }

  async function reject(p) {
    if (busy || !p || p.status !== 'pending' || !store.state) return;
    busy = true; error = ''; render();
    const at = visible.findIndex(v => v.id === p.id);
    const run = store.state.id;
    try {
      // Same body as decide('rejected') in static/app.js: POST /api/review.
      await store.api('review', { run_id: run, frame_id: p.frame.id, detection_id: p.id, status: 'rejected', address: '', proof: '' });
      if (store.state?.id === run) drafts.delete(p.id);
    } catch (e) {
      error = e && e.message ? e.message : 'Could not reject this proposal.';
    }
    busy = false;
    try { await store.refresh(); } catch (e) { console.warn(e); render(); }
    // If the card left the current filter, move on to its neighbour.
    if (!error && visible.length && !visible.some(v => v.id === p.id)) pick(visible[Math.min(Math.max(at, 0), visible.length - 1)]);
  }

  function move(delta) {
    if (!visible.length) return;
    const at = visible.findIndex(p => p.id === selectedId());
    const next = at < 0 ? 0 : Math.min(visible.length - 1, Math.max(0, at + delta));
    const p = visible[next];
    pick(p);
    const c = [...node.querySelectorAll('.sheet-card')].find(x => x.dataset.id === p.id);
    if (c) { c.focus({ preventScroll: true }); c.scrollIntoView({ block: 'nearest' }); }
  }

  function columns() {
    const grid = node.querySelector('.sheet-grid');
    if (!grid) return 1;
    return Math.max(1, getComputedStyle(grid).gridTemplateColumns.split(' ').filter(Boolean).length);
  }

  function onKey(e) {
    if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey || !visible.length) return;
    const t = e.target;
    if (t && t.closest && t.closest('input,textarea,select,[contenteditable="true"]')) return;
    const onControl = t && t.closest && t.closest('button,a');
    const current = visible.find(p => p.id === selectedId());
    const step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: columns(), ArrowUp: -columns() }[e.key];
    if (step) { e.preventDefault(); move(step); }
    else if (e.key === 'Enter' && current && !onControl) { e.preventDefault(); open(current); }
    else if ((e.key === 'r' || e.key === 'R') && current && current.status === 'pending') { e.preventDefault(); reject(current); }
  }

  const off = store.on(what => {
    if (what === 'select' && shellFor === 'list') { if (!busy) error = ''; markSelection(); } else render();
  });
  document.addEventListener('keydown', onKey);
  render();
  return () => { off(); document.removeEventListener('keydown', onKey); node.remove(); };
}
