// Called only after the user chooses Google 3D. The sketch never drives this camera.
(() => {
  'use strict';
  const unavailable = 'Google 3D could not load. Check browser access, WebGL and the connection.';
  const denied = 'Google Maps denied access. Check the browser key restrictions and billing.';
  let loading, authFailed = false;

  function loadMaps(browser) {
    if (authFailed) throw Error(denied);
    if (window.google?.maps?.importLibrary) return;
    if (loading) return loading;
    // The shared live-only loader requires config.point. A demo has its own point.
    loading = new Promise((resolve, reject) => {
      const script = document.createElement('script');
      const timeout = setTimeout(() => fail(unavailable), 12000);
      function fail(message) {
        clearTimeout(timeout);
        script.remove();
        reject(Error(message));
      }
      window.replayMapsReady = () => {
        clearTimeout(timeout);
        resolve();
      };
      window.gm_authFailure = () => {
        authFailed = true;
        fail(denied);
        window.dispatchEvent(new Event('replay-google-denied'));
      };
      script.async = true;
      script.referrerPolicy = 'strict-origin';
      script.onerror = () => {
        loading = null;
        fail(unavailable);
      };
      script.src = 'https://maps.googleapis.com/maps/api/js?' + new URLSearchParams({
        key: browser, v: 'weekly', loading: 'async', callback: 'replayMapsReady',
        auth_referrer_policy: 'origin'
      });
      document.head.append(script);
    });
    return loading;
  }

  window.createReplayGlobe = async (root, point, isCurrent) => {
    const {lat, lng} = point || {};
    if (!Number.isFinite(lat) || !Number.isFinite(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180) {
      throw Error('Choose a valid location for Google 3D.');
    }
    function check() {
      if (!isCurrent()) throw Error('The selected view changed.');
      if (authFailed) throw Error(denied);
    }
    check();
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 6000);
    let browser;
    try {
      const response = await fetch('/api/immersive', {
        cache: 'no-store', redirect: 'error', signal: controller.signal
      });
      if (!response.ok) throw Error();
      ({browser} = await response.json());
    } catch {
      throw Error('The local Google Maps configuration is unavailable.');
    } finally {
      clearTimeout(timeout);
    }
    check();
    if (!browser) throw Error('Google 3D needs a separate website-restricted Maps JavaScript API key.');
    await loadMaps(browser);
    check();
    let deadline, map;
    const home = {center: {lat, lng}, range: 245, heading: 25, tilt: 54};
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    try {
      const { Map3DElement, MapMode } = await Promise.race([
        window.google.maps.importLibrary('maps3d'),
        new Promise((_, reject) => { deadline = setTimeout(reject, 15000); })
      ]);
      check();
      const start = reduced ? home : {center: {lat, lng}, range: 820, heading: 0, tilt: 15};
      map = new Map3DElement({...start, mode: MapMode.HYBRID});
    } catch {
      check();
      throw Error(unavailable);
    } finally {
      clearTimeout(deadline);
    }

    // Reserve a separate row so controls never cover map credits or links.
    const panel = document.createElement('div');
    panel.style.cssText = 'display:flex;flex-direction:column;height:100%;width:100%;min-width:0';
    map.style.cssText = 'display:block;width:100%;min-height:0;flex:1';
    map.setAttribute('aria-label', 'Google 3D location reference');
    const bar = document.createElement('div');
    bar.style.cssText = 'display:flex;gap:4px;flex-wrap:wrap;justify-content:center;padding:5px;background:#fffefa';
    bar.setAttribute('role', 'group');
    bar.setAttribute('aria-label', 'Google 3D controls');
    panel.append(map, bar);
    let removed = false, orbiting = false, flight, notice;
    const options = {signal: controller.signal};
    function done() {
      orbiting = false;
      orbit.textContent = 'Orbit';
      orbit.setAttribute('aria-pressed', 'false');
    }
    function stop() {
      clearTimeout(flight);
      try { map.stopCameraAnimation?.(); } catch { /* The map may already be detached. */ }
      done();
    }
    function remove() {
      notice?.remove();
      if (removed) return;
      removed = true;
      controller.abort();
      stop();
      panel.remove();
    }
    function fail(message) {
      if (removed) return;
      const visible = isCurrent() && root.contains(panel);
      remove();
      if (visible) {
        notice = document.createElement('p');
        notice.setAttribute('role', 'status');
        notice.textContent = message;
        root.append(notice);
      }
    }
    function action(label, title, handle) {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = label;
      button.title = title;
      button.setAttribute('aria-label', title);
      button.style.cssText = 'padding:0 8px;min-width:32px;min-height:34px;font-size:14px';
      button.addEventListener('click', () => {
        if (!isCurrent()) return remove();
        const wasRunning = orbiting;
        stop();
        try { handle(wasRunning); } catch { fail(unavailable); }
      }, options);
      bar.append(button);
      return button;
    }
    function flyHome() {
      if (reduced || !map.flyCameraTo) Object.assign(map, home);
      else map.flyCameraTo({endCamera: home, durationMillis: 3200});
    }
    action('−', 'Zoom out', () => { map.range = Math.min(5000, map.range * 1.5); });
    action('+', 'Zoom in', () => { map.range = Math.max(35, map.range / 1.5); });
    action('↶', 'Rotate left', () => { map.heading = (map.heading + 330) % 360; });
    action('↷', 'Rotate right', () => { map.heading = (map.heading + 30) % 360; });
    action('Reset', 'Reset location view', flyHome);
    const orbit = action('Orbit', 'Toggle 12-second orbit', wasRunning => {
      if (wasRunning) return;
      map.flyCameraAround({
        camera: {...home, heading: map.heading, range: map.range, tilt: map.tilt},
        durationMillis: 12000, repeatCount: 1
      });
      orbiting = true;
      orbit.textContent = 'Stop';
      orbit.setAttribute('aria-pressed', 'true');
    });
    orbit.hidden = !map.flyCameraAround || !map.stopCameraAnimation;
    done();
    window.addEventListener('replay-google-denied', () => fail(denied), options);
    map.addEventListener('gmp-error', () => fail(unavailable), options);
    map.addEventListener('gmp-animationend', done, options);
    for (const event of ['pointerdown', 'wheel', 'keydown']) {
      map.addEventListener(event, stop, {...options, passive: true});
    }
    root.replaceChildren(panel);
    if (!reduced) flight = setTimeout(() => {
      if (!isCurrent() || !root.contains(panel)) return remove();
      try { flyHome(); } catch { Object.assign(map, home); }
    }, 500);

    return {remove, draw() {}, show() {}};
  };
})();
