// On-demand Google Maps 3D orientation. The host page owns the JS API loader.
// https://developers.google.com/maps/documentation/javascript/reference/3d-map
(() => {
  'use strict';

  window.showEarth = async function (point, root) {
    const { lat, lng } = point || {};
    const status = document.createElement('p');
    status.setAttribute('role', 'status');
    root.replaceChildren(status);
    if (!Number.isFinite(lat) || !Number.isFinite(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180) {
      status.textContent = 'Choose a valid location to open the 3D map.';
      return;
    }
    status.textContent = 'Loading Google Maps 3D…';
    const fail = () => {
      if (!root.contains(status)) return; // A new location superseded this view.
      const link = document.createElement('a');
      link.href = 'https://www.google.com/maps/@?api=1&map_action=map&basemap=satellite&zoom=18&center=' +
        encodeURIComponent(lat + ',' + lng);
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      link.textContent = 'Open satellite view in Google Maps ↗';
      status.textContent = '3D is unavailable. ';
      status.append(link);
      root.replaceChildren(status);
    };

    let deadline;
    try {
      const { Map3DElement, MapMode } = await Promise.race([
        window.google.maps.importLibrary('maps3d'),
        new Promise((_, reject) => { deadline = setTimeout(reject, 15000); })
      ]);
      if (!root.contains(status)) return;
      const start = { range: 350, heading: 0, tilt: 45 };
      const map = new Map3DElement({ center: { lat, lng }, mode: MapMode.HYBRID, ...start });
      map.classList.add('earth-map');
      map.setAttribute('aria-label', 'Interactive Google Maps 3D view');
      map.addEventListener('gmp-error', fail, { once: true });
      const panel = document.createElement('div');
      panel.className = 'earth-controls';
      const orbit = document.createElement('button');
      orbit.type = 'button';
      orbit.className = 'earth-orbit';
      let running = false;
      function finished() {
        running = false;
        orbit.textContent = 'Orbit · 12 s';
      }
      function unsupported() {
        finished();
        orbit.disabled = true;
        orbit.textContent = 'Orbit unavailable';
        status.textContent = 'Orbit is unavailable here. Adjust heading manually for orientation.';
      }
      function stop() {
        if (!running) return;
        finished();
        try { map.stopCameraAnimation(); } catch { unsupported(); }
      }
      finished();
      map.addEventListener('gmp-animationend', finished);
      orbit.addEventListener('click', () => {
        if (running) return stop();
        running = true;
        orbit.textContent = 'Stop orbit';
        try {
          map.flyCameraAround({
            camera: { center: { lat, lng }, range: map.range ?? start.range,
              heading: map.heading ?? start.heading, tilt: map.tilt ?? start.tilt },
            durationMillis: 12000, repeatCount: 1
          });
        } catch { unsupported(); }
      });
      const sync = [];
      // Range is the camera distance from the map centre, not a coverage radius.
      for (const [key, name, min, max, unit] of [
        ['range', 'View distance', 50, 1200, ' m'],
        ['heading', 'Heading', 0, 359, '°'],
        ['tilt', 'Tilt', 0, 80, '°']
      ]) {
        const label = document.createElement('label');
        const value = document.createElement('span');
        const input = document.createElement('input');
        input.type = 'range';
        input.min = min;
        input.max = max;
        input.setAttribute('aria-label', name);
        const reflect = () => {
          const current = Math.round(map[key] ?? start[key]);
          const n = key === 'heading' ? (current % 360 + 360) % 360 : current;
          input.value = n;
          value.textContent = n + unit;
          input.setAttribute('aria-valuetext', n + (unit === '°' ? ' degrees' : ' metres'));
        };
        input.addEventListener('input', () => {
          stop();
          map[key] = input.valueAsNumber;
          reflect();
        });
        map.addEventListener('gmp-' + key + 'change', reflect);
        sync.push(reflect);
        label.append(name, value, input);
        panel.append(label);
      }
      const reset = document.createElement('button');
      reset.type = 'button';
      reset.textContent = 'Reset view';
      reset.addEventListener('click', () => {
        stop();
        Object.assign(map, { center: { lat, lng }, ...start });
        sync.forEach(update => update());
      });
      const actions = document.createElement('div');
      actions.className = 'earth-actions';
      actions.append(reset, orbit);
      panel.append(actions);
      sync.forEach(update => update());
      status.textContent = 'For orientation only. Imagery dates and 3D detail vary by location.';
      if (typeof map.flyCameraAround !== 'function' || typeof map.stopCameraAnimation !== 'function') unsupported();
      root.replaceChildren(map, panel, status);
      return map;
    } catch {
      fail();
    } finally {
      clearTimeout(deadline);
    }
  };
})();
