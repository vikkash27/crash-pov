// Illustrative centreline alignment only. No network, lane inference or extrapolation.
(() => {
  'use strict';
  const compass = {N: 0, E: 90, S: 180, W: 270};
  const roads = /^(?:(?:trunk|primary|secondary|tertiary)(?:_link)?|minor|residential|unclassified|living_street|road|service)$/;
  const metres = 6371008.8 * Math.PI / 180;
  const distance = ([x,y]) => Math.hypot(x,y);
  const sub = ([x,y],[u,v]) => [x-u,y-v];
  const along = ([x,y],[u,v],t) => [x+(u-x)*t,y+(v-y)*t];
  const cross = ([x,y],[u,v]) => x*v-y*u;
  const bearing = ([x,y]) => (Math.atan2(x,y)*180/Math.PI+360)%360;
  const delta = (a,b) => Math.abs((a-b+540)%360-180);
  const key = ([x,y]) => Math.round(x*100)+','+Math.round(y*100);
  const flagged = value => value != null && !/^(?:0|no|false|none|)$/i.test(String(value));

  function roadDirection(properties) {
    const p = {...properties?.tags, ...properties};
    if (!roads.test(p.class || p.highway) || flagged(p.brunnel) || flagged(p.bridge) ||
        flagged(p.tunnel) || flagged(p.layer) || flagged(p.ramp) || flagged(p.construction) ||
        /^(?:motorway|path|footway|cycleway|steps|rail|construction|proposed)$/.test(p.subclass) ||
        /^(?:driveway|parking_aisle)$/.test(p.service) || p.junction === 'roundabout' ||
        p.motor_vehicle === 'no' || p.access === 'no') return null;
    if (!flagged(p.oneway)) return 0;
    if (/^(?:yes|true|1)$/i.test(p.oneway)) return 1;
    return /^(?:-1|reverse)$/i.test(p.oneway) ? -1 : null;
  }

  function intersect(a,b) {
    const r = sub(a.end,a.start), s = sub(b.end,b.start);
    const den = cross(r,s);
    if (Math.abs(den) < 1e-8) return null;
    const d = sub(b.start,a.start);
    const t = cross(d,s)/den, u = cross(d,r)/den;
    if (Math.min(t,u) < -1e-8 || Math.max(t,u) > 1+1e-8) return null;
    return along(a.start,a.end,t);
  }

  // Work backwards against travel, continuing along the straightest connected
  // inbound edge. A short or broken approach cannot support a five-second path.
  function trace(center, first, incoming, mph) {
    const length = mph*5*.44704, path = [center], marks = [0], headings = [];
    let leg = first, travelled = 0;
    const seen = new Set([key(center)]);
    while (leg) {
      const here = path.at(-1), next = leg.from;
      const span = distance(sub(next,here));
      if (span < .001 || seen.has(key(next))) return null;
      headings.push(leg.heading);
      if (travelled+span >= length-1e-6) {
        path.push(along(here,next,Math.min(1,(length-travelled)/span)));
        marks.push(length);
        return {path, sample(t) {
          const d = -t*length/5;
          let i = 0;
          while (i+2 < marks.length && d > marks[i+1]) i++;
          return [along(path[i],path[i+1],(d-marks[i])/(marks[i+1]-marks[i])),headings[i]];
        }};
      }
      path.push(next);
      travelled += span;
      marks.push(travelled);
      seen.add(key(next));
      let best = null, turn = 50;
      for (const option of incoming.get(key(next)) || []) {
        const angle = delta(option.heading,leg.heading);
        if (angle < turn) { best = option; turn = angle; }
      }
      leg = best;
    }
    return null;
  }

  function matchRoads(point, features, model) {
    const {lat,lng} = point || {}, {aDir,bDir,aMph,bMph} = model || {};
    if (![lat,lng,aMph,bMph,compass[aDir],compass[bDir]].every(Number.isFinite) ||
        Math.abs(lat)>85.051129 || Math.abs(lng)>180 || !Array.isArray(features) ||
        delta(compass[aDir],compass[bDir]) !== 90 || Math.min(aMph,bMph)<1 || Math.max(aMph,bMph)>60) return null;
    // Local east/north metres over a maximum span of 35 m + five seconds at 60 mph.
    const east = metres*Math.cos(lat*Math.PI/180);
    const xy = p => Array.isArray(p) && Number.isFinite(p[0]) && Number.isFinite(p[1]) &&
      Math.abs(p[0])<=180 && Math.abs(p[1])<=90 ? [((p[0]-lng+540)%360-180)*east,(p[1]-lat)*metres] : null;
    const ll = ([x,y]) => [((lng+x/east+540)%360)-180,lat+y/metres];
    const incoming = new Map(), nearby = [], segments = new Set(), junctions = new Map();
    function addLeg(to,from,dir,list) {
      if (dir < 0 || key(to) === key(from)) return;
      list.push({from, heading:bearing(sub(to,from))});
    }
    function connect(to,from,dir) {
      const k = key(to);
      if (!incoming.has(k)) incoming.set(k,[]);
      addLeg(to,from,dir,incoming.get(k));
    }
    for (const f of features) {
      const dir = roadDirection(f?.properties || f?.tags);
      if (dir === null) continue;
      const g = f.geometry;
      if (!Array.isArray(g?.coordinates)) continue;
      const lines = g.type === 'MultiLineString' ? g.coordinates : g.type === 'LineString' ? [g.coordinates] : [];
      for (const line of lines) {
        if (!Array.isArray(line)) continue;
        let end = null;
        for (const p of line) {
          const start = end;
          end = xy(p);
          if (!start || !end || key(start) === key(end)) continue;
          // Lower bound on distance to the segment's bounding box.
          const near = Math.max(Math.min(start[0],end[0]), -Math.max(start[0],end[0]),
                                Math.min(start[1],end[1]), -Math.max(start[1],end[1]));
          if (near > 171) continue;
          const id = key(start)+'/'+key(end)+'/'+dir;
          if (segments.has(id)) continue; // Duplicate buffered tiles.
          segments.add(id);
          connect(end,start,dir);
          connect(start,end,-dir);
          if (near <= 35.001) nearby.push({start,end,dir});
        }
      }
    }
    for (let i=0;i<nearby.length;i++) for (let j=0;j<i;j++) {
      const center = intersect(nearby[i],nearby[j]);
      if (!center || distance(center)>35+1e-6) continue;
      const k = key(center);
      if (!junctions.has(k)) junctions.set(k,{center, edges:new Set()});
      const group = junctions.get(k);
      group.edges.add(nearby[i]);
      group.edges.add(nearby[j]);
    }
    for (const {center,edges} of [...junctions.values()].sort((a,b)=>distance(a.center)-distance(b.center))) {
      const legs = [], arms = [];
      for (const {start,end,dir} of edges) {
        for (const p of [start,end]) {
          if (key(p) === key(center)) continue;
          const angle = bearing(sub(p,center));
          if (arms.every(other=>delta(angle,other)>10)) arms.push(angle);
        }
        addLeg(center,start,dir,legs);
        addLeg(center,end,-dir,legs);
      }
      if (arms.length < 3) continue; // A bend, including duplicate tiles, is not a junction.
      const candidates = dir => legs.filter(l=>delta(l.heading,compass[dir])<=40)
        .sort((a,b)=>delta(a.heading,compass[dir])-delta(b.heading,compass[dir]));
      const bs = candidates(bDir);
      for (const left of candidates(aDir)) {
        const a = trace(center,left,incoming,aMph);
        if (!a) continue;
        for (const right of bs) {
          if (Math.abs(delta(left.heading,right.heading)-90)>40) continue;
          const b = trace(center,right,incoming,bMph);
          if (!b) continue;
          return {center:ll(center), offset:distance(center),
            a:a.path.map(ll).reverse(), b:b.path.map(ll).reverse(),
            at(t) {
              t = Math.max(-5,Math.min(0,t));
              const [pa,aHeading] = a.sample(t), [pb,bHeading] = b.sample(t);
              return {a:ll(pa), b:ll(pb), aHeading,bHeading};
            }};
        }
      }
    }
    return null;
  }

  if (typeof window !== 'undefined') window.matchRoads = matchRoads;
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = matchRoads;
    module.exports.matchRoads = matchRoads;
  }
})();
