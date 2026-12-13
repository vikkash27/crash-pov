// Google owns the entire panorama surface, including imagery, controls and credit.
// https://developers.google.com/maps/documentation/javascript/reference/street-view-service
// https://developers.google.com/maps/documentation/javascript/reference/street-view
(() => {
  'use strict';
  const sessions = new WeakMap();
  class ViewerError extends Error {}
  const compass = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
  const noResult = 'No outdoor Street View panorama was found within 50 m of this point.';
  const unavailable = 'Google Street View could not load. Check the connection and Maps access, then try again.';

  function node(tag, className, label) {
    const el = document.createElement(tag);
    el.className = className;
    if (label) el.textContent = label;
    return el;
  }

  function release(session) {
    clearTimeout(session.timer);
    session.cancel = null;
    session.resize?.disconnect();
    for (const listener of session.listeners) listener?.remove();
    session.listeners.length = 0;
    session.pano?.setVisible?.(false);
    session.pano?.unbindAll?.();
    session.pano = null;
  }

  window.clearPano = function clearPano(root) {
    const session = sessions.get(root);
    if (!session) return;
    sessions.delete(root);
    session.cancel?.(new DOMException('Street View was closed.', 'AbortError'));
    release(session);
    session.container.remove();
  };

  function serviceLookup(library, point) {
    const service = new library.StreetViewService();
    const query = {
      location: {lat: point.lat, lng: point.lng},
      radius: 50,
      preference: library.StreetViewPreference.NEAREST,
      sources: [library.StreetViewSource.OUTDOOR]
    };
    return new Promise((resolve, reject) => {
      const receive = (data, status) => {
        if (status === 'OK' && data?.location?.pano) resolve(data);
        else reject(new ViewerError(status === 'ZERO_RESULTS' ? noResult : unavailable));
      };
      // Handle either documented return form without issuing a second search.
      const pending = service.getPanorama(query, receive);
      pending?.then?.(result => receive(result?.data, 'OK'), reject);
    });
  }

  function render(session, library, startId) {
    const surface = node('div', 'sl-pano-surface');
    surface.setAttribute('role', 'region');
    surface.setAttribute('aria-label', 'Google Street View panorama');
    const tools = node('div', 'sl-pano-tools');
    const directions = node('div', 'sl-pano-directions');
    directions.setAttribute('role', 'group');
    directions.setAttribute('aria-label', 'Face a compass direction');
    const bearing = node('span', 'sl-pano-bearing');
    const reset = node('button', 'sl-pano-reset', 'Reset view');
    reset.type = 'button';
    const hint = node('p', 'sl-pano-hint', 'Drag to look around. The first view is within 50 m of the search point. Navigation can take you farther away.');
    tools.append(directions, bearing, reset);
    session.container.replaceChildren(surface, tools, hint);

    const initial = {heading: 0, pitch: 0};
    const pano = session.pano = new library.StreetViewPanorama(surface, {
      visible: false, pov: initial, zoom: 1,
      imageDateControl: true, addressControl: true, linksControl: true,
      zoomControl: true, panControl: true, fullscreenControl: true,
      motionTracking: false, motionTrackingControl: false,
      scrollwheel: false, clickToGo: true, controlSize: 32
    });
    const buttons = compass.map((name, index) => {
      const button = node('button', 'sl-pano-dir', name);
      button.type = 'button';
      button.title = 'Face ' + name + ' · ' + index * 45 + '°';
      button.setAttribute('aria-label', button.title);
      button.onclick = () => pano.setPov({heading: index * 45, pitch: pano.getPov().pitch});
      directions.append(button);
      return button;
    });
    function sync() {
      const heading = ((pano.getPov().heading % 360) + 360) % 360;
      const sector = Math.round(heading / 45) % 8;
      buttons.forEach((button, i) => button.setAttribute('aria-pressed', String(i === sector)));
      bearing.textContent = compass[sector] + ' · ' + Math.round(heading) % 360 + '°';
    }
    reset.onclick = () => {
      if (pano.getPano() !== startId) pano.setPano(startId);
      pano.setPov(initial);
      pano.setZoom(1);
    };
    session.listeners.push(pano.addListener('pov_changed', sync));
    if (window.ResizeObserver && window.google.maps.event?.trigger) {
      session.resize = new ResizeObserver(() => window.google.maps.event.trigger(pano, 'resize'));
      session.resize.observe(surface);
    }

    return new Promise((resolve, reject) => {
      let ready = false;
      session.listeners.push(pano.addListener('status_changed', () => {
        if (pano.getStatus() !== 'OK') {
          if (!ready) reject(new ViewerError('The nearby Street View panorama could not be displayed.'));
          else {
            hint.textContent = 'This view is unavailable. Use Reset view to return to the starting panorama.';
            hint.setAttribute('role', 'alert');
          }
          return;
        }
        sync();
        if (ready) {
          hint.textContent = pano.getPano() === startId
            ? 'Starting panorama within 50 m of the search point. Drag to look around.'
            : 'Exploring another viewpoint. Use Reset view to return to the starting panorama.';
          hint.removeAttribute('role');
          return;
        }
        ready = true;
        requestAnimationFrame(() => resolve());
      }));
      pano.setPano(startId);
      pano.setVisible(true);
    });
  }

  window.showPano = async function showPano(point, root) {
    if (!root?.isConnected) throw new ViewerError('Mount the Street View panel before opening it.');
    window.clearPano(root);
    const container = node('section', 'sl-pano');
    container.setAttribute('aria-label', 'Street View for orientation');
    const message = node('p', 'sl-pano-message', 'Looking for outdoor Street View imagery within 50 m…');
    message.setAttribute('role', 'status');
    container.append(message);
    root.replaceChildren(container);
    const session = {container, listeners: []};
    sessions.set(root, session);
    const stop = new Promise((_, reject) => {
      session.cancel = reject;
      session.timer = setTimeout(() => reject(new ViewerError('Street View timed out. Try again.')), 20000);
    });
    try {
      if (!Number.isFinite(point?.lat) || !Number.isFinite(point?.lng) ||
          Math.abs(point.lat) > 90 || Math.abs(point.lng) > 180)
        throw new ViewerError('Street View requires a valid latitude and longitude.');
      if (!window.google?.maps?.importLibrary) throw new ViewerError('The Google Maps JavaScript API is unavailable.');
      const library = await Promise.race([window.google.maps.importLibrary('streetView'), stop]);
      if (sessions.get(root) !== session || !container.isConnected) throw new DOMException('Street View was closed.', 'AbortError');
      const data = await Promise.race([serviceLookup(library, point), stop]);
      if (sessions.get(root) !== session || !container.isConnected) throw new DOMException('Street View was closed.', 'AbortError');
      await Promise.race([render(session, library, data.location.pano), stop]);
      clearTimeout(session.timer);
      session.cancel = null;
    } catch (error) {
      if (sessions.get(root) !== session) throw error;
      release(session);
      message.setAttribute('role', 'alert');
      const empty = /ZERO_RESULTS/.test(error?.code || error?.message || error);
      message.textContent = empty ? noResult : error instanceof ViewerError ? error.message : unavailable;
      container.replaceChildren(message);
      throw new ViewerError(message.textContent);
    }
  };
})();
