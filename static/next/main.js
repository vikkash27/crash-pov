// Shell: routing, scene wiring, counts. Each view is an ES module that exports
// mount(root, ctx) and may return an unmount function. A view or the scene failing
// to load never takes the shell down.
import { store } from './store.js';

const $ = id => document.getElementById(id);
const sleep = ms => new Promise(r => setTimeout(r, ms));
// The local server drops a connection now and then; retry once so one lost request never blanks the page.
async function load(path) {
  try { return await import(path); }
  catch (e) { await sleep(200); return import(path + '?retry=' + Date.now()); }
}
// Stylesheets are added one at a time; a missing one is skipped quietly.
async function styles(names) {
  for (const name of names) {
    for (let attempt = 0; attempt < 2; attempt++) {
      const ok = await new Promise(done => {
        const link = document.createElement('link');
        link.rel = 'stylesheet';
        link.href = new URL(name + '.css' + (attempt ? '?retry=' + Date.now() : ''), import.meta.url);
        link.onload = () => done(true); link.onerror = () => { link.remove(); done(false); };
        document.head.append(link);
      });
      if (ok) break;
      await sleep(150);
    }
  }
}
const views = { atlas: './atlas.js', evidence: './evidence.js', businesses: './businesses.js' };
const nullScene = { setMode() {}, setTarget() {}, setMarkers() {}, project() { return null; }, onFrame() { return () => {}; }, flyIn() { return Promise.resolve(); }, resize() {}, destroy() {} };
let scene = nullScene, unmount = null, mode = 'earth';

function setMode(next, animate) {
  mode = next;
  document.body.dataset.mode = next;
  for (const b of document.querySelectorAll('.modes button')) b.setAttribute('aria-pressed', b.dataset.mode === next);
  for (const b of document.querySelectorAll('.camera-controls button')) b.disabled = next === 'flight';
  try { scene.setMode(next, { animate: animate !== false }); } catch (e) { console.warn(e); }
}

function markers() {
  const out = [];
  if (store.point()) out.push({ id: 'crash', kind: 'crash', distance: 0, bearing: 0 });
  store.businesses().forEach((b, i) => {
    const rel = store.relative(b);
    if (rel) out.push({ id: 'b' + i, kind: 'business', ...rel, selected: store.selected.business === i });
  });
  for (const f of store.frames()) {
    const rel = store.relative(f);
    if (rel) out.push({ id: 'f' + f.id, kind: f.detections.length ? 'camera' : 'photo', ...rel, selected: store.selected.frame === f.id });
  }
  return out;
}

function sync() {
  const s = store.state, p = store.point();
  $('nEvidence').textContent = s ? store.proposals().length : '';
  $('nBusinesses').textContent = s ? store.businesses().length : '';
  $('coord').textContent = p ? `${Math.abs(p.lat).toFixed(6)}° ${p.lat >= 0 ? 'N' : 'S'}   ${Math.abs(p.lng).toFixed(6)}° ${p.lng >= 0 ? 'E' : 'W'}` : 'No search yet';
  $('status').textContent = !s ? '' : s.running ? 'Searching…' : s.mode === 'sample' ? 'Sample images' : `${s.counts.frames} photos · ${s.counts.pending} pending`;
  $('caseReplay').href = s ? '/replay?run=' + encodeURIComponent(s.id) : '/replay';
  $('report').href = s && s.mode !== 'sample' ? '/api/report?run_id=' + encodeURIComponent(s.id) : '/';
  $('report').toggleAttribute('hidden', !s || s.mode === 'sample');
  try { if (p) scene.setTarget(p); scene.setMarkers(markers()); } catch (e) { console.warn(e); }
}

const ctx = {
  store,
  get scene() { return scene; },
  get mode() { return mode; },
  setMode,
  go(hash) { location.hash = hash; },
  async flyIn() {
    setMode('flight');
    try { await scene.flyIn(); }
    finally {
      // Selecting another mode cancels the flight. Keep that selection.
      if (mode === 'flight') setMode('street', false);
    }
  },
};

let revision = 0;
async function route() {
  const id = ++revision;
  const name = (location.hash.slice(1).split('/')[0]) || 'atlas';
  const key = views[name] ? name : 'atlas';
  document.body.dataset.view = key;
  for (const a of document.querySelectorAll('.tabs a')) a.toggleAttribute('aria-current', false), a.dataset.tab === key && a.setAttribute('aria-current', 'page');
  if (unmount) { try { unmount(); } catch (e) { console.warn(e); } unmount = null; }
  const root = $('view'); root.textContent = '';
  try {
    const mod = await load(views[key]);
    if (id !== revision) return;
    unmount = mod.mount(root, ctx, location.hash.slice(1).split('/').slice(1)) || null;
  } catch (e) {
    if (id !== revision) return;
    console.error(e);
    root.innerHTML = '<div class="empty"><div><div class="eyebrow">View not built yet</div><p>This part of the new interface is still in progress. The <a href="/" style="text-decoration:underline">classic review</a> has everything.</p></div></div>';
  }
}

async function loadScene() {
  try {
    const mod = await load('./scene.js');
    scene = mod.createScene($('scene'), { reducedMotion: matchMedia('(prefers-reduced-motion: reduce)').matches }) || nullScene;
    document.querySelector('.scene-controls').hidden = typeof scene.navigate !== 'function';
    setMode(mode, false);
    sync();

  } catch (e) { console.warn('Scene unavailable, continuing without it.', e); }
}

async function boot() {
  for (const b of document.querySelectorAll('.modes button')) {
    b.onclick = () => b.dataset.mode === 'flight' ? ctx.flyIn().catch(console.warn) : setMode(b.dataset.mode);
  }
  for (const b of document.querySelectorAll('.camera-controls button')) {
    b.onclick = () => scene.navigate?.(b.dataset.nav);
  }
  $('resetPanels').onclick = () => document.dispatchEvent(new Event('atlas:reset'));
  addEventListener('resize', () => { try { scene.resize(); } catch (e) {} });
  store.on(sync);
  addEventListener('hashchange', route);
  await styles(['atlas', 'sheet', 'businesses', 'viewfinder', 'mapped-atlas', 'verify-panel', 'responsive', 'dock', 'navigation']);
  load('./dock.js').then(m => m.installDock()).catch(console.warn);
  load('./verify-panel.js').then(m => m.installVerification(store)).catch(console.warn);
  load('./mapped-atlas.js').then(m => m.installMap(store)).catch(console.warn);
  for (let attempt = 0; attempt < 3 && !store.state; attempt++) {
    try { await store.refresh(); } catch (e) { console.warn(e); await sleep(250); }
  }
  if (store.state && store.state.running) store.poll();
  setMode(store.point() ? 'street' : 'earth', false);
  sync();
  await loadScene();
  await route();
  const resume = () => store.refresh().catch(() => {});
  addEventListener('pageshow', event => { if (event.persisted) resume(); });
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') resume();
  });
}
boot();
