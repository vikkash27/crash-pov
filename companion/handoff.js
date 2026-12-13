// Read-only companion for classic Review. Contacts never enter the download model.
(() => {
  'use strict';
  const links = document.querySelector('.case-links');
  const report = document.getElementById('report');
  if (!links || !report || document.getElementById('handoff')) return;

  const node = (tag, text, cls) => {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text;
    return el;
  };
  function link(label, href) {
    const a = node('a', label);
    a.href = href;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    return a;
  }
  function button(label, click) {
    const b = node('button', label);
    b.type = 'button';
    b.onclick = click;
    return b;
  }
  function run() {
    if (report.getAttribute('aria-disabled') !== 'false') return '';
    const url = new URL(report.href, location.origin);
    return url.origin === location.origin && url.pathname === '/api/report'
      ? url.searchParams.get('run_id') || '' : '';
  }

  // Same eight sectors and 100 m radius as Coverage. A point is a viewpoint only.
  function sector(origin, point) {
    if (![origin.lat, origin.lng, point.lat, point.lng].every(Number.isFinite)) return;
    const radians = Math.PI / 180;
    const a = origin.lat * radians, b = point.lat * radians, x = (point.lng - origin.lng) * radians;
    const east = Math.sin(x) * Math.cos(b);
    const north = Math.cos(a) * Math.sin(b) - Math.sin(a) * Math.cos(b) * Math.cos(x);
    const arc = Math.sin((b-a)/2)**2 + Math.cos(a)*Math.cos(b)*Math.sin(x/2)**2;
    if (!(arc > 0 && arc <= Math.sin(100/12742018)**2)) return;
    return ['N','NE','E','SE','S','SW','W','NW'][Math.round(Math.atan2(east, north)/radians/45 + 8) % 8];
  }

  function gaps(state) {
    if (!state.frames.length) return ['No street photos returned. Check nearby frontages in person.'];
    const photos = new Set(state.frames.map(frame => sector(state, frame)).filter(Boolean));
    if (!photos.size) return ['No mapped viewpoints within 100 m. Check nearby frontages.'];
    const directions = new Set(state.addresses.map(row => sector(state, row)).filter(Boolean));
    return [...directions].filter(d => !photos.has(d)).sort()
      .map(d => d + ' · Address candidates but no mapped viewpoint in this sector.');
  }

  const key = text => text.trim().replace(/\s+/g,' ').replace(/\s*,\s*/g,', ').toLowerCase();
  const restricted = /google(?:maps|usercontent|apis)?\b|goo\.gl\b|gstatic\.com|street\s*view/i;
  function licensed(f) {
    if (!f.credit || restricted.test([f.credit, f.modification, f.source_url].join(' '))) return false;
    const cc = /^CC BY(-SA)? (1\.0|2\.0|2\.5|3\.0|4\.0)$/.exec(f.license);
    const path = cc ? 'licenses/by' + (cc[1] ? '-sa' : '') + '/' + cc[2] : 'publicdomain/zero/1.0';
    if ((!cc && f.license !== 'CC0') || f.license_url !== 'https://creativecommons.org/' + path + '/') return false;
    return (f.source === 'KartaView' && f.license === 'CC BY-SA 4.0' &&
      /^https:\/\/kartaview\.org\/details\/\d+\/\d+\/track-info$/.test(f.source_url)) ||
      (f.source === 'Wikimedia Commons' && /^https:\/\/commons\.wikimedia\.org\/\?curid=\d+$/.test(f.source_url));
  }

  function prepare(state, manifest) {
    if (state.mode !== 'live' || state.id !== manifest.run_id ||
        manifest.schema !== 'sightline.evidence-manifest/1') throw Error();
    const frames = new Map(state.frames.map(frame => [frame.id, frame]));
    const tasks = new Map(), cameras = [], seen = new Set();
    for (const image of manifest.images) {
      const frame = frames.get(image.id);
      if (!frame || image.source_url !== frame.source_url || image.license !== frame.license ||
          image.source !== frame.source || !/^[a-f0-9]{64}$/.test(image.sha256)) throw Error();
      for (const finding of image.findings) {
        const mark = frame.detections.find(d => d.id === finding.id);
        if (!mark || mark.status !== 'confirmed' || !mark.address?.trim() || !mark.proof?.trim() ||
            !Array.isArray(finding.box) || finding.box.length !== 4 || !finding.box.every(Number.isFinite) ||
            JSON.stringify(mark.box) !== JSON.stringify(finding.box)) throw Error();
        if (restricted.test([mark.address, mark.address_source, mark.address_url, frame.source, frame.source_url].join(' '))) continue;
        const id = frame.id + '/' + mark.id;
        if (seen.has(id)) continue;
        seen.add(id);
        const address = mark.address.trim(), group = key(address);
        if (!tasks.has(group)) tasks.set(group, {address, frames: new Set()});
        tasks.get(group).frames.add(frame.id);
        // Restrict exports to native licensed providers. Never serialize state,
        // business records, agency links, reviewer notes, uploads or map URLs.
        if (!licensed(frame)) continue;
        const addressSource = /OpenStreetMap/.test(mark.address_source || '')
          ? '© OpenStreetMap contributors via Photon · ODbL · https://www.openstreetmap.org/copyright'
          : mark.address_source || 'Reviewer';
        cameras.push({address, address_source:addressSource, origin:finding.origin, box_px:finding.box.join(' '),
          capture_date:image.date || '', source:frame.source, source_url:frame.source_url,
          credit:frame.credit, license:frame.license, license_url:frame.license_url,
          modifications:frame.modification || '', served_jpeg_sha256:image.sha256});
      }
    }
    return {tasks:[...tasks.values()], fields:gaps(state), cameras,
      withheld:seen.size - cameras.length, missing:manifest.missing?.length || 0};
  }

  function calendar(date, days) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || !Number.isInteger(days) || days < 1 || days > 365) return '';
    const start = Date.parse(date + 'T00:00:00Z');
    if (!Number.isFinite(start) || new Date(start).toISOString().slice(0,10) !== date) return '';
    const result = new Date(start + days * 86400000).toISOString();
    return result.startsWith('+') ? '' : result.slice(0,10);
  }

  function csv(rows) {
    const columns = Object.keys(rows[0]);
    const cell = value => {
      let text = String(value).replace(/[\u0000-\u001f\u007f]/g, ' ');
      if (/^[\s\u200b-\u200f]*[=+@\-＝＋－＠]/u.test(text)) text = "'" + text;
      return '"' + text.replaceAll('"','""') + '"';
    };
    return [columns, ...rows.map(row => columns.map(k => row[k]))]
      .map(line => line.map(cell).join(',')).join('\r\n') + '\r\n';
  }

  function download(cameras, format) {
    const json = format === 'json';
    const data = json ? JSON.stringify({schema:'sightline.cameras/1',
      scope:'Reviewed findings only. No claim of recording. Boxes are left top right bottom in served JPEG pixels.',
      cameras}, null, 2) : csv(cameras);
    const blob = new Blob([data], {type:json ? 'application/json' : 'text/csv;charset=utf-8'});
    const a = node('a');
    a.download = 'cameras.' + format;
    a.href = URL.createObjectURL(blob);
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
  }

  const dialog = node('dialog');
  dialog.id = 'handoff';
  dialog.setAttribute('aria-labelledby','handoff-title');
  const head = node('div', null, 'ho-head');
  const title = node('h2','Matter update');
  title.id = 'handoff-title';
  head.append(title, button('Close', () => dialog.close()));
  const status = node('p', null, 'ho-status');
  status.setAttribute('role','status');
  const body = node('div', null, 'ho-body');
  dialog.append(head, node('p','Local preview only. No case system is connected and no messages are sent.', 'ho-note'), status, body);
  document.body.append(dialog);

  function timeline() {
    const section = node('div', null, 'ho-time');
    const date = node('input'), days = node('input');
    date.type = 'date';
    days.type = 'number';
    days.min = '1';
    days.max = '365';
    days.value = '30';
    const a = node('label','Incident date · optional'), b = node('label','Review window (days)');
    a.append(date);
    b.append(days);
    const output = node('output');
    const update = () => {
      const target = calendar(date.value, days.valueAsNumber);
      output.textContent = !date.value ? 'Set a date for a planning target across all tasks.' :
        target ? 'Review by ' + target + ' · Planning assumption only. Retention is unknown.' :
        'Use a valid date and 1–365 whole days.';
    };
    date.oninput = days.oninput = update;
    update();
    section.append(a, b, output);
    return section;
  }

  function contacts(state) {
    const details = node('details', null, 'ho-contacts');
    details.append(node('summary', 'View contacts (' + state.businesses.length + ')'),
      node('strong','Google Maps'), node('p','View only. Verify each branch. Camera findings are separate.'));
    if (state.businesses_partial || state.stages?.businesses === 'failed') details.append(node('p','Business coverage is incomplete.'));
    for (const row of state.businesses) {
      const item = node('div', null, 'ho-row');
      item.append(node('b', row.name), node('p', row.address || 'Address unavailable'),
        node('p', row.phone || 'Phone unavailable'), node('p', [row.website,row.email].filter(Boolean).join(' · ') || 'No website or email'));
      if (row.status === 'CLOSED_TEMPORARILY') item.append(node('p','Temporarily closed'));
      for (const credit of row.attributions || []) {
        const label = credit.provider || 'Provider';
        item.append(/^https?:\/\/[^\s\\@]+$/i.test(credit.providerUri) ? link(label, credit.providerUri) : node('span',label));
      }
      details.append(item);
    }
    return details;
  }

  function render(state, data) {
    const title = node('h3','Review tasks');
    const list = node('ol');
    function task(label, description) {
      const row = node('li');
      row.append(node('b', label), node('p',description));
      list.append(row);
      return row;
    }
    for (const item of data.tasks) {
      const row = task('Attorney review', item.address);
      let n = 0;
      for (const frame of item.frames) {
        row.append(link('Evidence photo ' + (++n), '/image/' + encodeURIComponent(state.id) + '/' + encodeURIComponent(frame) + '.jpg'));
      }
    }
    for (const gap of data.fields) task('Field check', gap);
    const agency = task('Public agency review','Check road jurisdiction, archive availability and agency policy.');
    agency.append(link('Public sources','/public-sources'));
    body.replaceChildren(title, timeline(), list);
    if (state.running || state.addresses_partial || state.stages?.imagery === 'failed') {
      body.append(node('p','Coverage may be incomplete. Refresh after the search finishes.'));
    }
    if (state.frames.length) body.append(node('p','Viewpoints locate the photographer. They cannot establish which frontages appear.'));
    body.append(node('h3','Camera evidence'), link('Open printable report', '/api/report?run_id=' + encodeURIComponent(state.id)));
    if (data.withheld || data.missing) body.append(node('p','Some findings lack eligible licensed photo records and are excluded from downloads.'));
    if (data.cameras.length) {
      const actions = node('div', null, 'ho-actions');
      actions.append(button('Camera CSV', () => load('csv')), button('Camera JSON', () => load('json')));
      body.append(node('p', data.cameras.length + ' licensed findings. Keep these files private. Contacts are excluded.'), actions);
    } else body.append(node('p','No eligible camera records to download.'));
    body.append(contacts(state), button('Refresh preview', () => load()));
  }

  let active = '', controller, version = '';
  function reset() {
    controller?.abort();
    active = version = '';
    status.textContent = '';
    body.replaceChildren();
  }
  async function load(format) {
    controller?.abort();
    const request = controller = new AbortController();
    const id = active;
    const current = () => request === controller && dialog.open && id && active === id && run() === id;
    const read = async path => {
      const response = await fetch(path, {signal:request.signal, cache:'no-store', redirect:'error', mode:'same-origin'});
      if (!response.ok) throw Error();
      return response.json();
    };
    status.textContent = 'Checking current case…';
    const timeout = setTimeout(() => request.abort(), 12000);
    try {
      const state = await read('/api/state');
      if (!current()) return;
      if (state.id !== id || state.mode !== 'live') throw Error();
      const manifest = await read('/api/manifest?run_id=' + encodeURIComponent(id));
      if (!current()) return;
      const data = prepare(state, manifest);
      const next = JSON.stringify(data.cameras);
      if (format && version === next && data.cameras.length) {
        download(data.cameras, format);
        status.textContent = 'Camera ' + format.toUpperCase() + ' prepared locally.';
      } else {
        render(state, data);
        version = next;
        status.textContent = format ? 'Evidence changed. Review the updated preview before downloading.' :
          data.tasks.length + ' reportable premises · ' + data.fields.length +
          (data.fields.length === 1 ? ' field check' : ' field checks') + ' · 1 agency review';
      }
    } catch {
      if (!current()) return;
      version = '';
      status.textContent = 'Unable to verify this case. Refresh Review if the case has changed.';
      body.replaceChildren(button('Retry', () => load()));
    } finally {
      clearTimeout(timeout);
    }
  }

  const open = button('Hand off', () => {
    reset();
    active = run();
    if (!active) return;
    dialog.showModal();
    load();
  });
  open.id = 'handoff-open';
  open.setAttribute('aria-haspopup','dialog');
  open.setAttribute('aria-controls','handoff');
  function sync() {
    const id = run();
    open.hidden = !id;
    if (dialog.open && id !== active) dialog.close();
  }
  links.append(open);
  dialog.addEventListener('close', reset);
  dialog.addEventListener('keydown', event => { if (event.key === 'Escape') event.stopPropagation(); });
  new MutationObserver(sync).observe(report, {attributes:true,attributeFilter:['href','aria-disabled']});
  window.addEventListener('pagehide', () => { if (dialog.open) dialog.close(); });
  sync();
})();
