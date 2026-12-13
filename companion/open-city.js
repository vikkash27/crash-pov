// User-initiated OpenFreeMap view. Only the basemap is fetched remotely.
// https://maplibre.org/maplibre-gl-js/docs/examples/display-buildings-in-3d/
(() => {
  'use strict';
  const active = new WeakMap();
  const valid = p => Number.isFinite(p?.lat) && Math.abs(p.lat) <= 85.051129 &&
    Number.isFinite(p.lng) && Math.abs(p.lng) <= 180;
  const coord = p => [p.lng, p.lat];

  window.showCity = async (root, point, frames, select) => {
    if (!valid(point)) throw Error('Choose a valid map location.');
    active.get(root)?.remove();
    const pane = document.createElement('div');
    pane.style.cssText = 'width:100%;height:clamp(320px,48vh,560px);position:relative';
    pane.setAttribute('aria-label', 'Three-dimensional street map and photo positions');
    const bar = document.createElement('div');
    bar.style.cssText = 'display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:10px 0';
    const note = document.createElement('p');
    note.style.cssText = 'font-size:13px;flex:1 1 230px';
    note.textContent = 'Building shapes and heights are approximate. Numbers mark photo positions. The orange dot marks the crash point.';
    bar.append(note);
    root.replaceChildren(pane, bar);
    let map;
    try {
      const lib = await window.loadMapLibre();
      if (!root.contains(pane)) throw Error();
      const start = {center: coord(point), zoom: 17.2, pitch: 54, bearing: -20};
      map = new lib.Map({container: pane, style: 'https://tiles.openfreemap.org/styles/bright',
        ...start, maxPitch: 70, attributionControl: false});
      active.set(root, map);
      map.once('remove', () => {
        if (active.get(root) === map) active.delete(root);
        pane.remove();
        bar.remove();
      });
      await new Promise((resolve, reject) => {
        const timer = setTimeout(fail, 18000);
        function done() {
          clearTimeout(timer);
          map.off('error', fail);
          map.off('remove', fail);
          map.off('webglcontextlost', fail);
        }
        function fail() { done(); reject(Error('Map loading failed.')); }
        map.on('error', fail);
        map.on('remove', fail);
        map.on('webglcontextlost', fail);
        map.once('load', () => {
          try {
            const layers = map.getStyle().layers;
            const building = layers.find(l => l['source-layer'] === 'building');
            const label = layers.find(l => l.type === 'symbol' && l.layout?.['text-field']);
            map.addLayer({
              id: 'sightline-buildings', type: 'fill-extrusion', source: building.source,
              'source-layer': 'building', minzoom: 14, filter: ['!=', ['get', 'hide_3d'], true],
              paint: {
                'fill-extrusion-color': ['interpolate', ['linear'], ['get', 'render_height'],
                  0, '#d7d9d1', 30, '#94aaa0', 100, '#486d65'],
                'fill-extrusion-height': ['coalesce', ['get', 'render_height'], 0],
                'fill-extrusion-base': ['coalesce', ['get', 'render_min_height'], 0],
                'fill-extrusion-opacity': 0.8
              }
            }, label?.id);
            map.once('render', () => { done(); resolve(); });
          } catch { fail(); }
        });
      });
      if (!root.contains(pane)) throw Error();
      // TileJSON supplies the OpenFreeMap, OpenMapTiles and OSM attribution links.
      map.addControl(new lib.AttributionControl({compact: false}), 'bottom-right');
      map.addControl(new lib.NavigationControl({visualizePitch: true}), 'top-right');
      function action(label, handler) {
        const button = document.createElement('button');
        button.type = 'button';
        button.textContent = label;
        button.addEventListener('click', handler);
        bar.append(button);
      }
      action('Change tilt', () => map.easeTo({pitch: map.getPitch() > 30 ? 0 : 54}));
      action('Recenter', () => map.flyTo(start));
      const dot = document.createElement('span');
      dot.style.cssText = 'display:block;width:18px;height:18px;border-radius:50%;background:#ff692f;border:3px solid white;box-shadow:0 0 0 2px #191b19';
      dot.title = 'Crash point';
      new lib.Marker({element:dot}).setLngLat(start.center).addTo(map);
      // Keep the user's tilt, zoom and position as the live search fills in.
      const pins = [];
      map.setPhotoFrames = photos => {
        for (const marker of pins) marker.remove();
        pins.length = 0;
        // Cycle through photos at the exact same pin without displacing them.
        const groups = new Map();
        for (const f of photos.filter(valid)) {
          const key = coord(f).join(',');
          if (!groups.has(key)) groups.set(key, []);
          groups.get(key).push(f);
        }
        for (const group of groups.values()) {
          const pin = document.createElement('button');
          pin.type = 'button';
          pin.style.cssText = 'min-width:32px;height:32px;min-height:32px;padding:0 5px;border-radius:17px;background:#166348;color:white;border:2px solid white;box-shadow:0 1px 5px #191b1966;font:bold 12px monospace';
          const numbers = group.map(f => f.photoNumber);
          pin.textContent = numbers[0] + (group.length > 1 ? '+' : '');
          pin.title = group.length > 1 ? 'Cycle through photos ' + numbers.join(', ') : 'Photo ' + numbers[0];
          pin.setAttribute('aria-label', pin.title);
          let index = 0;
          pin.addEventListener('click', event => {
            event.stopPropagation();
            const frame = group[index++ % group.length];
            pin.textContent = frame.photoNumber + (group.length > 1 ? '+' : '');
            map.flyTo({center:coord(frame), zoom:Math.max(18, map.getZoom()), duration:650});
            select(frame.id);
          });
          pins.push(new lib.Marker({element:pin, anchor:'bottom'}).setLngLat(coord(group[0])).addTo(map));
        }
      };
      map.setPhotoFrames(frames);
      map.resize();
      return map;
    } catch {
      if (map && active.get(root) === map) map.remove();
      pane.remove();
      bar.remove();
      throw Error('The 3D city map could not load. Check WebGL and your connection, or use the photo plot.');
    }
  };
})();
