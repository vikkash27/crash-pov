// Manual panorama orientation. No image requests, API keys or local storage.
// https://developers.google.com/maps/documentation/urls/get-started
(() => {
  'use strict';
  const directions = ['North', 'Northeast', 'East', 'Southeast', 'South', 'Southwest', 'West', 'Northwest'];
  const labels = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];

  function pair(text) {
    if (typeof text !== 'string' || !/^\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*$/.test(text)) return;
    const xy = text.split(',').map(Number);
    if (Math.abs(xy[0]) <= 90 && Math.abs(xy[1]) <= 180) return xy;
  }

  function panorama(point, raw) {
    let supplied;
    try { supplied = new URL(raw); } catch { return; }
    if (supplied.origin !== 'https://www.google.com' || supplied.pathname !== '/maps/@' ||
        supplied.username || supplied.password || supplied.hash) return;
    const q = supplied.searchParams;
    // Preserve the optional final period accepted by street_availability.py.
    const pano = q.get('pano');
    if (q.get('api') !== '1' || q.get('map_action') !== 'pano' ||
        !pano || pano.length > 256 || q.getAll('pano').length !== 1 ||
        !/^[A-Za-z0-9_-]+\.?$/.test(pano)) return;
    const here = pair(point), there = pair(q.get('viewpoint'));
    // Coverage formats the case to six decimals, the metadata service to seven.
    if (!here || !there || here.some((v, i) => Math.abs(v - there[i]) > 0.000001)) return;
    // Rebuild from the permitted fields only, never forward arbitrary query strings.
    const target = new URL('https://www.google.com/maps/@?api=1&map_action=pano');
    target.searchParams.set('viewpoint', there.join(','));
    target.searchParams.set('pano', pano);
    return target;
  }

  function choice(name, value, label, checked, accessible = label) {
    return '<label><input type="radio" name="sv-' + name + '" value="' + value +
      '" aria-label="' + accessible + '"' + (checked ? ' checked' : '') + '><span>' + label + '</span></label>';
  }

  window.renderOrientation = function (pointString, result, runId) {
    const root = document.getElementById('orientation');
    if (!root) return;
    root.replaceChildren();
    if (!runId || result?.status !== 'available') return;
    const url = panorama(pointString, result.url);
    if (!url) {
      root.textContent = 'Panorama link unavailable. Check Street View again for this case.';
      return;
    }
    const dial = labels.map((label, i) =>
      choice('bearing', i * 45, label, i === 0, directions[i] + ', ' + i * 45 + ' degrees')).join('');
    root.innerHTML = `
      <div class="sv-picker">
        <div class="sv-head"><strong>Street View</strong><span class="sv-date"></span></div>
        <div class="sv-layout">
          <fieldset class="sv-dial">
            <legend class="sr">Viewing direction, clockwise from north</legend>
            ${dial}
            <svg viewBox="0 0 100 100" aria-hidden="true">
              <circle cx="50" cy="50" r="48" fill="none" stroke="currentColor" stroke-dasharray="1 6.54"/>
              <g>
                <path class="sv-cone" fill="#ffd5bf"/>
                <path d="M50 12 58 52 50 47 42 52Z" fill="#e74910"/>
                <circle cx="50" cy="50" r="5" fill="currentColor" stroke="white" stroke-width="2"/>
              </g>
            </svg>
          </fieldset>
          <div class="sv-options">
            <output aria-live="polite"></output>
            <fieldset><legend>Field of view</legend><div>
              ${choice('fov', 90, 'Standard', true, 'Standard, 90 degrees')}
              ${choice('fov', 45, 'Close', false, 'Close, 45 degrees')}
            </div></fieldset>
            <fieldset><legend>Tilt</legend><div>
              ${choice('pitch', 0, 'Level', true)}
              ${choice('pitch', 15, 'Up 15°', false)}
            </div></fieldset>
          </div>
        </div>
        <p id="sv-disclosure">Opening Google Maps shares the location and selected view with Google. Use it for orientation only. This view is not evidence.</p>
        <a target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" aria-describedby="sv-disclosure">Inspect in Google Maps <span aria-hidden="true">↗</span></a>
      </div>`;
    const picker = root.firstElementChild;
    const get = selector => picker.querySelector(selector);
    get('.sv-date').textContent = /^\d{4}-(?:0[1-9]|1[0-2])$/.test(result.date) ? result.date : 'Date unavailable';
    const selected = name => Number(get('input[name="sv-' + name + '"]:checked').value);
    function refresh() {
      const heading = selected('bearing'), fov = selected('fov'), pitch = selected('pitch');
      get('output').textContent = directions[heading / 45] + ' · ' + heading + '°';
      get('svg g').setAttribute('transform', 'rotate(' + heading + ' 50 50)');
      get('.sv-cone').setAttribute('d', fov === 90
        ? 'M50 50 L17.5 17.5 A46 46 0 0 1 82.5 17.5 Z'
        : 'M50 50 L32.4 7.5 A46 46 0 0 1 67.6 7.5 Z');
      url.searchParams.set('heading', heading);
      url.searchParams.set('fov', fov);
      url.searchParams.set('pitch', pitch);
      get('a').href = url.href;
    }
    picker.addEventListener('change', refresh);
    refresh();
  };
})();
