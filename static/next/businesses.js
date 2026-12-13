// #businesses: List 1, businesses within 100 m. Read-only. No dial or mail links: the rule is never contact.
// Row fields come from businesses.py: name, address, phone, website, email, source_url, status,
// attributions[{provider, providerUri}], complete.
import { esc, el, metres } from './ui.js';

const http = url => (typeof url === 'string' && /^https?:\/\//i.test(url) ? url : '');
const host = url => { try { return new URL(url).hostname.replace(/^www\./, ''); } catch (e) { return ''; } };
const ext = (url, label) => (http(url)
  ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>` : esc(label));
const sourceName = url => { const h = host(url); return /(^|\.)google\.[a-z.]+$|(^|\.)goo\.gl$/.test(h) ? 'Google Maps' : h || 'Source'; };
const finite = v => (typeof v === 'number' && isFinite(v) ? v : null);

export function mount(root, ctx) {
  const { store } = ctx;
  let query = '', shown = [], bodyKey = '';

  const node = el(`<section class="biz" aria-label="Businesses within 100 m"><div class="biz-in">
    <header class="biz-head">
      <div><h1>Businesses within 100 m</h1><p class="biz-count" data-k="count"></p></div>
      <div class="biz-actions">
        <label class="biz-filter"><span class="eyebrow">Filter</span><input type="search" placeholder="Name or address" autocomplete="off" spellcheck="false"></label>
        <button type="button" class="btn" data-k="csv" hidden>Download CSV</button>
      </div>
    </header>
    <p class="biz-note" data-k="partial" hidden>This list may be incomplete. One of the business searches failed, so nearby businesses may be missing.</p>
    <div class="biz-wrap" data-k="wrap"></div>
    <footer class="biz-foot" data-k="foot" hidden>
      <span data-k="credit"></span>
      <span>Public data only. Never contact a business or resident.</span>
    </footer>
  </div></section>`);
  root.append(node);
  const $ = k => node.querySelector(`[data-k="${k}"]`);
  const input = node.querySelector('input');

  function rows() {
    const list = store.businesses().filter(r => r && typeof r === 'object').map((r, i) => {
      const rel = store.relative(r);
      return { r, i, d: finite(r.distance_m) ?? finite(r.distance) ?? (rel ? finite(rel.distance) : null) };
    });
    if (list.some(x => x.d !== null)) list.sort((a, b) => (a.d ?? Infinity) - (b.d ?? Infinity) || a.i - b.i);
    return list;
  }

  const missing = text => `<span class="biz-miss">${text}</span>`;

  function rowHtml({ r, d }, withDist) {
    const site = http(r.website);
    const contact = [site ? ext(site, host(site) || 'Website') : '', r.email ? `<span class="biz-email">${esc(r.email)}</span>` : '']
      .filter(Boolean).join('<br>') || missing('no website found');
    // complete = valid postal address + phone + website; an address can be present and still not mailable.
    const postalDoubt = r.address && r.phone && site && r.complete !== true;
    const credits = (Array.isArray(r.attributions) ? r.attributions : [])
      .filter(a => a && (a.provider || a.providerUri)).map(a => ext(a.providerUri, a.provider || 'Provider'));
    const source = [http(r.source_url) ? ext(r.source_url, sourceName(r.source_url)) : '', ...credits].filter(Boolean).join(' · ');
    return `<tr>
      <th scope="row" data-l="Business"><span class="biz-name">${esc(r.name) || missing('name missing')}</span>${r.status === 'CLOSED_TEMPORARILY' ? '<span class="biz-flag">Temporarily closed</span>' : ''}</th>
      <td data-l="Postal address">${r.address ? esc(r.address) : missing('address missing')}${postalDoubt ? '<br>' + missing('not a full postal address') : ''}</td>
      <td data-l="Phone" class="biz-num">${r.phone ? esc(r.phone) : missing('phone missing')}</td>
      <td data-l="Email / website">${contact}</td>
      ${withDist ? `<td data-l="Dist." class="biz-num biz-dist">${d === null ? '<span class="biz-faint">n/a</span>' : esc(metres(d))}</td>` : ''}
      <td data-l="Source" class="biz-src">${source || '<span class="biz-faint">not provided</span>'}</td>
    </tr>`;
  }

  function empty(title, text) {
    $('wrap').innerHTML = `<div class="biz-empty"><div class="eyebrow">${title}</div><p>${text}</p></div>`;
  }

  function render() {
    const s = store.state, all = rows();
    const q = query.trim().toLowerCase();
    shown = q ? all.filter(({ r }) => (String(r.name || '') + ' ' + String(r.address || '')).toLowerCase().includes(q)) : all;
    const complete = all.filter(({ r }) => r.complete === true).length;
    const live = !!s && s.mode !== 'sample';

    $('count').textContent = all.length
      ? `${all.length} ${all.length === 1 ? 'business' : 'businesses'} · ${complete} with all contact fields` + (q ? ` · ${shown.length} shown` : '')
      : '';
    $('partial').hidden = !(s && s.businesses_partial);
    $('csv').disabled = !shown.length;
    node.querySelector('.biz-actions').hidden = !all.length;
    $('foot').hidden = !all.length;
    $('credit').textContent = all.some(({ r }) => sourceName(r.source_url) === 'Google Maps') || (live && all.length) ? 'Business data: Google Maps' : '';

    const key = JSON.stringify([s && s.id, s && s.mode, s && s.running, s && s.stages && s.stages.businesses, q, shown.map(x => [x.r, x.d])]);
    if (key === bodyKey) return;
    bodyKey = key;

    if (!s) return empty('No search yet', 'Run a search from <a href="#atlas">Atlas</a>.');
    if (!all.length) {
      if (s.mode === 'sample') return empty('Sample mode', 'Sample images have no business search. Run a search from <a href="#atlas">Atlas</a> to load List 1.');
      const stage = s.stages && s.stages.businesses;
      if (s.running && (stage === 'pending' || stage === 'running')) return empty('Searching', 'Looking for businesses within 100 m.');
      if (stage === 'failed') return empty('Unavailable', 'The business search did not complete. This is not a finding that no businesses are here.');
      return empty('No businesses', 'The search returned no businesses within 100 m of this point.');
    }
    if (!shown.length) return empty('No match', 'No business name or address matches this filter.');

    const withDist = all.some(x => x.d !== null);
    $('wrap').innerHTML = `<table class="biz-table">
      <thead><tr><th scope="col">Business</th><th scope="col">Postal address</th><th scope="col">Phone</th><th scope="col">Email / website</th>
        ${withDist ? '<th scope="col" class="biz-num">Dist.</th>' : ''}<th scope="col">Source</th></tr></thead>
      <tbody>${shown.map(x => rowHtml(x, withDist)).join('')}</tbody></table>`;
  }

  // CSV is built in the page from the rows on screen and handed to the browser as a Blob. Nothing is sent anywhere.
  function cell(v) {
    let t = v == null ? '' : String(v);
    // Keep spreadsheet apps from reading a value as a formula; plain phone numbers may start with + or -.
    if (/^[=@\t\r]/.test(t) || (/^[+-]/.test(t) && !/^[+-]?[\d\s().-]+$/.test(t))) t = "'" + t;
    return /[",\r\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
  }
  function download() {
    if (!shown.length) return;
    const head = ['name', 'address', 'phone', 'website', 'email', 'distance_m', 'source'];
    const lines = shown.map(({ r, d }) => [r.name, r.address, r.phone, http(r.website), r.email, d === null ? '' : Math.round(d), http(r.source_url)].map(cell).join(','));
    const blob = new Blob(['﻿' + [head.join(','), ...lines].join('\r\n') + '\r\n'], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = 'sightline-businesses-100m.csv';
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  const onInput = () => { query = input.value; render(); };
  input.addEventListener('input', onInput);
  $('csv').addEventListener('click', download);
  const off = store.on(what => { if (what !== 'select') render(); });
  render();
  return () => { off(); input.removeEventListener('input', onInput); node.remove(); };
}
