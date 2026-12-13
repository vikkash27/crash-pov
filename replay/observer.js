// Score only the map snapshot at the time of each explicit pick. No case writes.
(() => {
  'use strict';
  const times = Array.from({length:21}, (_, i) => i / 4 - 5);
  const labels = {both:'Both clear', one:'One clear', blocked:'Both blocked', unknown:'Unknown'};
  const seconds = t => (t < 0 ? '−' : '') + Math.abs(t).toFixed(2) + ' s';
  const distance = ([lng,lat], [x,y]) => {
    const rad = Math.PI / 180;
    const h = Math.sin((lat-y)*rad/2)**2 + Math.cos(lat*rad)*Math.cos(y*rad)*Math.sin((lng-x)*rad/2)**2;
    return 12742017.6 * Math.asin(Math.sqrt(h));
  };
  function category(sample) {
    if (typeof sample?.a !== 'boolean' || typeof sample?.b !== 'boolean') return 'unknown';
    return sample.a && sample.b ? 'both' : sample.a || sample.b ? 'one' : 'blocked';
  }
  function describe(sample) {
    return category(sample) === 'one' ? (sample.a ? 'Only A clear' : 'Only B clear') : labels[category(sample)];
  }
  function element(tag, className, text) {
    const node = document.createElement(tag);
    node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  window.mountObserver = function(container, city, match, onPick) {
    const map = city.map;
    const panel = element('section','observer');
    panel.setAttribute('aria-label','Test a viewpoint');
    panel.innerHTML = `
      <div class="ob-actions">
        <button type="button" class="ob-pick" aria-pressed="false">Test a viewpoint</button>
        <p class="ob-message" role="status"></p>
      </div>
      <div class="ob-list"></div>
      <div class="ob-legend" hidden>
        <span><i class="ob-both"></i>Both clear</span><span><i class="ob-one"></i>One clear</span>
        <span><i class="ob-blocked"></i>Both blocked</span><span><i class="ob-unknown"></i>Unknown</span>
        <span>−5 to 0 s · 0.25 s intervals</span>
      </div>
      <p class="ob-note">“Clear” means the line to a simulated car crosses no mapped building footprint in 2D.
      Maps can omit buildings. This ignores height and field of view and cannot confirm a camera or recording.</p>
      <p class="ob-note ob-sharing" hidden>Street View opens the chosen spot in Google Maps. The nearest panorama may be in a different position.</p>`;
    container.append(panel);
    const button = panel.querySelector('.ob-pick');
    const message = panel.querySelector('.ob-message');
    const list = panel.querySelector('.ob-list');
    const legend = panel.querySelector('.ob-legend');
    const canvas = map.getCanvas();
    const points = [];
    let picking = false, removed = false, tileError = false, current = 0;

    function summary() {
      button.disabled = points.length === 3;
      legend.hidden = !points.length;
      panel.querySelector('.ob-sharing').hidden = !points.length;
      if (picking) {
        message.textContent = 'Click just outside a building within 100 m of the junction. Esc cancels.';
        return;
      }
      if (!points.length) {
        message.textContent = 'Compare up to three spots for a clear line to both cars.';
        return;
      }
      const complete = points.filter(p => !p.unknown);
      const best = Math.max(0, ...complete.map(p => p.score));
      const ids = complete.filter(p => p.score === best).map(p => p.id);
      let result = best ? 'Check '+(ids.length === 1 ? 'point ' : 'points ')+ids.join(' or ')+
        ' first · both clear in '+best+'/21 samples.' : 'No complete test was clear to both cars. Try another spot.';
      if (!complete.length) result = tileError
        ? 'A map tile failed. Reopen the map to retry this test.'
        : 'Coverage unknown. Remove the point, fit both routes in view and retry just outside a wall once the map loads.';
      else if (points.length !== complete.length) result += ' Incomplete tests excluded.';
      message.textContent = result;
    }

    function setPicking(next) {
      picking = next;
      canvas.classList.toggle('ob-crosshair',next);
      button.setAttribute('aria-pressed',String(next));
      button.textContent = next ? 'Cancel' : 'Test a viewpoint';
      summary();
    }
    function begin() {
      if (picking) return setPicking(false);
      if (removed || points.length >= 3) return;
      onPick();
      if (removed) return;
      setPicking(true);
      canvas.scrollIntoView({block:'nearest'});
    }

    function evaluate(origin) {
      // A loaded viewport cannot tell us about off-screen rays or failed tiles.
      const unknown = {samples:times.map(t => ({t,a:null,b:null}))};
      try {
        if (tileError || !map.isSourceLoaded('city') || !map.areTilesLoaded() ||
            map.getZoom() < 14 || map.getPitch() > 0) return unknown;
        function visible(point) {
          const {x,y} = map.project(point);
          return x >= 0 && y >= 0 && x <= canvas.clientWidth && y <= canvas.clientHeight;
        }
        if (!visible(origin) || !times.every(t => {
          const pose = match.at(t);
          return visible(pose.a) && visible(pose.b);
        })) return unknown;
        const buildings = map.querySourceFeatures('city',{sourceLayer:'building'});
        if (!buildings.length) return unknown;
        const result = window.checkSightline(origin, match, buildings);
        if (result.state === 'inside') return result;
        if (result.state !== 'ready' || result.samples.length !== times.length ||
            !times.every((t,i) => result.samples[i]?.t === t)) return unknown;
        return result;
      } catch {
        return unknown;
      }
    }

    function highlight(point) {
      point.active?.classList.remove('ob-now');
      point.active = point.strip.children[current];
      point.active.classList.add('ob-now');
      point.label.textContent = seconds(times[current])+' · '+describe(point.samples[current]);
    }
    function draw(t) {
      if (removed || !Number.isFinite(t)) return;
      const index = Math.max(0,Math.min(20,Math.round((t+5)*4)));
      if (index === current) return;
      current = index;
      points.forEach(highlight);
    }

    function pick(event) {
      if (!picking || removed || points.length >= 3) return;
      const origin = [event.lngLat.lng,event.lngLat.lat];
      if (!(distance(origin,match.center) <= 100)) {
        message.textContent = 'Too far. Choose a spot within 100 m of the junction.';
        return;
      }
      if (points.some(p => distance(p.origin,origin) < 1)) {
        message.textContent = 'Already tested here. Choose a different spot.';
        return;
      }
      const result = evaluate(origin);
      if (result.state === 'inside') {
        message.textContent = 'Inside a mapped building. Click just outside the wall.';
        return;
      }
      const id = [1,2,3].find(n => !points.some(p => p.id === n));
      const pin = element('div','ob-pin',String(id));
      pin.setAttribute('aria-label','Test point '+id);
      const marker = new window.maplibregl.Marker({element:pin,anchor:'center'}).setLngLat(origin).addTo(map);
      const row = element('div','ob-row');
      const strip = element('div','ob-strip');
      const label = element('span','ob-current');
      const del = element('button','ob-remove','×');
      del.type = 'button';
      del.setAttribute('aria-label','Remove point '+id);
      const samples = result.samples;
      const score = samples.filter(s => category(s)==='both').length;
      const unknown = samples.filter(s => category(s)==='unknown').length;
      const point = {id,origin,marker,row,strip,label,samples,score,unknown};
      for (const sample of samples) {
        const tick = element('i','ob-'+category(sample));
        tick.title = seconds(sample.t)+' · '+describe(sample);
        strip.append(tick);
      }
      const count = unknown === times.length ? 'Unknown' : score+'/21 both clear'+(unknown?' ('+unknown+' unknown)':'');
      const stat = element('strong','ob-score',count);
      row.append(element('span','ob-number',String(id)),stat,strip,label,del);
      const street=element('button','ob-street','Street View ↗');
      street.type='button';
      street.setAttribute('aria-label','Open nearby Google Street View for point '+id);
      street.onclick=()=>{
        if(removed || !points.includes(point))return;
        const url=nearbyStreetURL({lat:origin[1],lng:origin[0]},
          {lat:match.center[1],lng:match.center[0]});
        if(url)window.open(url,'_blank','noopener,noreferrer');
      };
      row.append(street);
      list.append(row);
      points.push(point);
      highlight(point);
      del.onclick = () => {
        points.splice(points.indexOf(point),1);
        marker.remove();
        row.remove();
        summary();
        button.focus({preventScroll:true});
      };
      setPicking(false);
    }

    function escape(event) {
      if (picking && event.key === 'Escape') setPicking(false);
    }
    function error(event) {
      if (event.sourceId === 'city' || event.tile && !event.sourceId) tileError = true;
    }
    function remove() {
      if (removed) return;
      removed = true;
      document.removeEventListener('keydown',escape);
      map.off('click',pick);
      map.off('error',error);
      map.off('remove',remove);
      canvas.classList.remove('ob-crosshair');
      for (const point of points) point.marker.remove();
      points.length = 0;
      panel.remove();
    }
    button.onclick = begin;
    document.addEventListener('keydown',escape);
    map.on('click',pick);
    map.on('error',error);
    map.on('remove',remove);
    summary();
    return {draw,remove};
  };
})();
