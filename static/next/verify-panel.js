// Independent of the viewfinder. Only the explicit action below can request a paid opinion.
import { el, esc } from './ui.js';

function selection(state) {
  const route = /^#evidence\/([^/]+)$/.exec(location.hash);
  if (!state || !route) return null;
  let id;
  try { id = decodeURIComponent(route[1]); } catch { return null; }
  for (const frame of state.frames || []) {
    const mark = frame.detections?.find(d => d.id === id);
    if (mark) return {
      frame, mark, state,
      key: JSON.stringify([state.id, frame.id, frame.url, mark.id, mark.box, mark.status]),
    };
  }
  return null;
}

// Choosing a thumbnail with no proposals can intentionally leave the old hash in place.
function displayed(store) {
  const item = selection(store.state);
  if (!item || store.selected.frame !== item.frame.id || store.selected.detection !== item.mark.id) return null;
  const photo = document.querySelector('#view .vf-port.ready .vf-canvas img');
  const box = document.querySelector('#view .vf-box.is-current');
  if (box?.dataset.detection !== item.mark.id ||
      !photo?.complete || photo.getAttribute('src') !== item.frame.url ||
      photo.naturalWidth !== item.frame.width || photo.naturalHeight !== item.frame.height) return null;
  return {...item, photo};
}

function link(value, label) {
  try {
    const url = new URL(value);
    if (url.protocol === 'https:' && !url.username && !url.password) {
      return `<a target="_blank" rel="noopener noreferrer" href="${esc(url.href)}">${esc(label)} ↗</a>`;
    }
  } catch { /* A legacy frame may have no source link. */ }
  return esc(label);
}

function showCrop(target, image, box, label) {
  if (!Array.isArray(box) || box.length !== 4 || !box.every(Number.isInteger)) return false;
  const [x, y, right, bottom] = box, width = right - x, height = bottom - y;
  if (width <= 0 || height <= 0 || x < 0 || y < 0 ||
      right > image.naturalWidth || bottom > image.naturalHeight) return false;
  const canvas = document.createElement('canvas');
  const scale = Math.min(1, 256 / width, 256 / height);
  canvas.width = Math.max(1, Math.round(width * scale));
  canvas.height = Math.max(1, Math.round(height * scale));
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', label);
  canvas.getContext('2d').drawImage(image, x, y, width, height, 0, 0, canvas.width, canvas.height);
  target.replaceChildren(canvas);
  return true;
}

function propertyText(status) {
  switch (status) {
    case 'street_match': return 'Street and city match. Verify ZIP and unit separately.';
    case 'no_exact_match': return 'No exact property match. Recheck this address.';
    case 'invalid': return 'The address could not be checked.';
    case 'unavailable': return 'Property check unavailable.';
    default: return 'No independent property check recorded.';
  }
}

function opinionText(opinion) {
  const labels = {camera_like: 'Camera-like fixture', other_fixture: 'Other fixture', unclear: 'Unclear'};
  const label = labels[opinion.verdict] || 'Unclear';
  const feature = opinion.feature && opinion.feature !== 'unknown' ?
    ' · ' + String(opinion.feature).replaceAll('_', ' ') : '';
  return label + feature;
}

export function installVerification(store) {
  const report = document.getElementById('report');
  if (!report || document.getElementById('vp-open')) return;
  const trigger = el(`<button id="vp-open" type="button" class="btn" aria-haspopup="dialog"
    aria-controls="vp-dialog" aria-label="Check evidence" title="Check evidence" hidden>
    <svg width="17" height="17" viewBox="0 0 20 20" fill="none" stroke="currentColor"
      stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <path d="M7 3H3v4m10-4h4v4M3 13v4h4m10-4v4h-4M6 10l3 3 5-6"/>
    </svg><span>Check evidence</span></button>`);
  report.before(trigger);
  const dialog = el(`<dialog id="vp-dialog" aria-labelledby="vp-title">
    <div class="vp-head"><h2 id="vp-title">Check evidence</h2>
      <button type="button" aria-label="Close evidence checks" autofocus>×</button></div>
    <div class="vp-body"></div></dialog>`);
  document.body.append(dialog);
  const body = dialog.querySelector('.vp-body');
  let session = null;
  const busy = new Set();
  const current = s => session === s && dialog.open && displayed(store)?.key === s.key;
  dialog.querySelector('button').onclick = () => dialog.close();
  dialog.onkeydown = event => event.stopPropagation();
  function dialogKeys(event) {
    if (!dialog.open) return;
    // A disabled submit button can return focus to the body. Do not forward
    // Escape or the reviewer's decision shortcuts to the viewfinder below.
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      dialog.close();
    } else if (!dialog.contains(event.target)) event.stopPropagation();
  }
  dialog.onclick = event => { if (event.target === dialog) dialog.close(); };
  dialog.onclose = () => {
    if (dialog.open) return;
    session = null;
    body.replaceChildren();
  };

  function sync() {
    const next = displayed(store);
    trigger.hidden = !next;
    if (dialog.open && next?.key !== session?.key) dialog.close();
  }
  function photoChanged(event) {
    if (event.target.matches?.('.vf-canvas img')) requestAnimationFrame(sync);
  }

  function render(s, item) {
    const {frame, mark, state} = item;
    const checks = state.checks || {};
    const local = checks.grounding?.[mark.id];
    const draft = checks.drafts?.[frame.id];
    const opinion = checks.opinions?.[mark.id];
    const address = mark.address || draft?.address;
    const property = mark.address ? mark.property_check?.status : draft?.property_status;
    const badge = local?.verdict === 'supported' ? ['ok', 'Supported'] :
      local?.verdict === 'conflict' ? ['bad', 'Conflict'] : ['wait', local ? 'Unclear' : 'Unchecked'];
    const manual = mark.model === 'Manual';
    const live = state.mode === 'live';
    const eligible = live && mark.status === 'pending' && !manual &&
      ['KartaView', 'Wikimedia Commons'].includes(frame.source) &&
      Array.isArray(checks.eligible) && checks.eligible.includes(mark.id);
    const reason = !live ? 'Sample photos stay local.' : !checks.available ?
      'Visual checks are unavailable.' : checks.remaining === 0 ? 'No checks left for this search.' :
      busy.has(s.key) ? 'A check is already in progress.' : 'Only eligible pending public proposals can be sent.';
    const canAsk = eligible && checks.available === true && checks.remaining > 0 && !busy.has(s.key);
    body.innerHTML = `
      <div class="vp-source">${link(frame.source_url, frame.source || 'Source unknown')}
        <span class="mono">${esc(frame.date || 'Undated')}</span></div>
      <div class="vp-crop">Loading crop…</div>
      <p class="vp-credit">${[esc(frame.credit), frame.license ? link(frame.license_url, frame.license) : '',
        esc(frame.modification)].filter(Boolean).join(' · ')}</p>
      <section><div class="vp-row"><h3>Fixture check</h3><span class="pill ${badge[0]}">${badge[1]}</span></div>
        <p>${esc(local?.reason || (manual ? 'Manually marked. Check the fixture in the original.' :
          'No local cross-check recorded. Inspect the original for a visible camera.'))}</p>
      </section>
      <section><h3>${mark.address ? 'Reviewed address' : address ? 'Suggested address' : 'Address check'}</h3>
        <div class="vp-address"><div class="vp-digits" hidden></div>
          <div>${address ? `<strong>${esc(address)}</strong>` : ''}
          <p>${esc(mark.proof || draft?.reason || 'No building number match available. Verify the premises independently.')}</p></div></div>
        ${address ? `<p>${esc(propertyText(property))}</p>` : ''}
        ${(mark.address ? mark.address_url : draft?.source_url) ?
          link(mark.address ? mark.address_url : draft.source_url, 'Address source') : ''}
      </section>
      <section class="vp-ask"><h3>${esc(opinion?.model || 'GPT-6.3 Astra')} · Crop inspection</h3>
        <div class="vp-result" role="status"></div>
        ${!opinion && canAsk ? `
          <p>OpenAI receives only the fixture crop. This paid check excludes the full photo, address and notes.</p>
          <label><input type="checkbox" disabled><span>I confirm the crop contains no people, plates or private details. I agree to send it.</span></label>
          <button type="button" class="btn accent" disabled>Send crop to OpenAI</button>
          <span class="vp-budget mono">${esc(checks.remaining)} left</span>` : ''}
      </section>
      <p class="vp-note">Checks are advisory. A reviewer must verify the fixture and premises. A photo cannot prove recording.</p>`;
    const crop = body.querySelector('.vp-crop');
    const digits = body.querySelector('.vp-digits');
    const result = body.querySelector('.vp-result');
    const consent = body.querySelector('input');
    const send = body.querySelector('.vp-ask button');
    result.textContent = opinion ? opinionText(opinion) : canAsk ? '' : reason;
    const image = displayed(store)?.photo;
    if (!image || frame.url !== '/image/' + state.id + '/' + frame.id + '.jpg' ||
        image.naturalWidth !== frame.width || image.naturalHeight !== frame.height ||
        !showCrop(crop, image, mark.box, 'Selected fixture crop')) {
      crop.textContent = 'Crop unavailable. Open the original in Review.';
      return;
    }
    if (!mark.address && draft?.address) {
      digits.hidden = !showCrop(digits, image, draft.box, 'Building number in the same photo');
    }
    if (!send) return;
    consent.disabled = false;
    consent.onchange = () => { send.disabled = !consent.checked; };
    send.onclick = async () => {
      if (!current(s) || !consent.checked || send.disabled || busy.has(s.key)) return;
      busy.add(s.key);
      send.disabled = consent.disabled = true;
      consent.checked = false;
      send.textContent = 'Checking crop…';
      try {
        const reply = await store.api('visual-check', {
          run_id: state.id, frame_id: frame.id, detection_id: mark.id, consent: true,
        });
        if (!current(s) || reply.id !== state.id) return;
        result.textContent = opinionText(reply);
      } catch {
        if (current(s)) result.textContent = 'No opinion returned. Reopen to check the remaining budget before retrying.';
      } finally {
        busy.delete(s.key);
        if (current(s)) {
          send.remove();
          consent.parentElement.remove();
          body.querySelector('.vp-budget').remove();
        }
      }
    };
  }

  trigger.onclick = async () => {
    const selected = displayed(store);
    if (!selected || dialog.open) return;
    const s = session = { key: selected.key };
    body.textContent = 'Checking the current proposal…';
    dialog.showModal();
    dialog.scrollTop = 0;
    try {
      // A write response can omit checks. Reload the authoritative budget and proposal.
      const fresh = selection(await store.api('state'));
      if (!current(s)) return;
      if (fresh?.key !== s.key) {
        body.textContent = 'The proposal changed. Refresh Review before continuing.';
        return;
      }
      render(s, fresh);
    } catch {
      if (current(s)) body.textContent = 'Could not refresh evidence checks. Reopen to try again.';
    }
  };
  const unsubscribe = store.on(sync);
  addEventListener('hashchange', sync);
  addEventListener('keydown', dialogKeys, true);
  document.addEventListener('load', photoChanged, true);
  document.addEventListener('error', photoChanged, true);
  sync();
  return () => {
    unsubscribe();
    removeEventListener('hashchange', sync);
    removeEventListener('keydown', dialogKeys, true);
    document.removeEventListener('load', photoChanged, true);
    document.removeEventListener('error', photoChanged, true);
    session = null;
    dialog.remove();
    trigger.remove();
  };
}
