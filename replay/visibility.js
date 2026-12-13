// Plan-view intersection with mapped building footprints only. A clear segment
// makes no assertion about height, camera orientation, visibility or recordings.
(() => {
  'use strict';
  const metre = 6371008.8 * Math.PI / 180;
  const tolerance = .1; // metres: treat grazing a digitized edge as indeterminate
  const zero = [0,0];
  const valid = p => Array.isArray(p) && Number.isFinite(p[0]) && Math.abs(p[0]) <= 180 &&
    Number.isFinite(p[1]) && Math.abs(p[1]) <= 85.051129;
  const dot = (a,b) => a[0]*b[0]+a[1]*b[1];
  const cross = (a,b) => a[0]*b[1]-a[1]*b[0];
  const sub = (a,b) => [a[0]-b[0],a[1]-b[1]];
  const scaled = (v,t) => [v[0]*t,v[1]*t];

  function nearEdge(p,a,b) {
    const v = sub(b,a), u = sub(p,a);
    const t = Math.min(1,Math.max(0,dot(u,v)/(dot(v,v)||1)));
    const delta = sub(u,scaled(v,t));
    return dot(delta,delta) <= tolerance*tolerance;
  }

  function footprint(coords,project) {
    if (!Array.isArray(coords) || !coords.length) return null;
    const edges = [];
    let xmin=Infinity, ymin=Infinity, xmax=-Infinity, ymax=-Infinity;
    for (const ring of coords) {
      if (!Array.isArray(ring) || ring.length < 4 || !ring.every(valid)) return null;
      const first = ring[0], last = ring.at(-1);
      if (first[0] !== last[0] || first[1] !== last[1]) return null;
      let a = project(first), area = 0;
      for (let i=1;i<ring.length;i++) {
        const b = project(ring[i]);
        if (a[0]===b[0] && a[1]===b[1]) continue;
        xmin=Math.min(xmin,b[0]); ymin=Math.min(ymin,b[1]);
        xmax=Math.max(xmax,b[0]); ymax=Math.max(ymax,b[1]);
        area += cross(a,b);
        edges.push([a,b]);
        a=b;
      }
      if (Math.abs(area)<1e-6) return null;
    }
    return {edges,xmin,ymin,xmax,ymax};
  }

  // Even-odd containment includes courtyards independent of ring winding.
  function inside(p,edges) {
    let contained = false;
    for (const [a,b] of edges) {
      if (nearEdge(p,a,b)) return null;
      if ((a[1]>p[1]) !== (b[1]>p[1]) &&
          p[0] < a[0]+(p[1]-a[1])*(b[0]-a[0])/(b[1]-a[1])) contained = !contained;
    }
    return contained;
  }

  function overlaps(p,box) {
    return box.xmin <= Math.max(0,p[0])+tolerance && box.xmax >= Math.min(0,p[0])-tolerance &&
      box.ymin <= Math.max(0,p[1])+tolerance && box.ymax >= Math.min(0,p[1])-tolerance;
  }

  function clear(p,polygons) {
    if (dot(p,p)<=tolerance*tolerance) return null;
    let uncertain = false;
    for (const poly of polygons) {
      if (!overlaps(p,poly)) continue;
      const cuts = [0,1];
      for (const [a,b] of poly.edges) {
        // The origin was already checked. Test the other three endpoints for
        // near misses, including rays collinear with a wall.
        if (nearEdge(a,zero,p) || nearEdge(b,zero,p) || nearEdge(p,a,b)) uncertain = true;
        const sideA = cross(p,a), sideB = cross(p,b);
        if (sideA === sideB || (sideA>0 && sideB>0) || (sideA<0 && sideB<0)) continue;
        const t = cross(a,b)/(sideB-sideA);
        if (t>=0 && t<=1) cuts.push(t);
      }
      if (cuts.length===2) continue;
      // Between consecutive boundary crossings the ray is wholly inside or
      // outside. A vertex touch alone is insufficient to establish a blockage.
      cuts.sort((a,b)=>a-b);
      uncertain = true;
      for (let i=1;i<cuts.length;i++) {
        const mid = (cuts[i-1]+cuts[i])/2;
        if (inside(scaled(p,mid),poly.edges)) return false;
      }
    }
    return uncertain ? null : true;
  }

  function checkSightline(origin,match,buildings) {
    const samples = Array.from({length:21},(_,i)=>({t:i/4-5,a:null,b:null}));
    const unknown = {state:'unknown',samples};
    if (!valid(origin) || typeof match?.at !== 'function' || !Array.isArray(buildings)) return unknown;
    const east = metre*Math.cos(origin[1]*Math.PI/180);
    const project = p => [((p[0]-origin[0]+540)%360-180)*east,(p[1]-origin[1])*metre];
    const polygons = [];
    let boundary = false;
    for (const feature of buildings) {
      const g = feature?.geometry;
      const parts = g?.type==='Polygon' ? [g.coordinates] :
        g?.type==='MultiPolygon' ? g.coordinates : null;
      if (!Array.isArray(parts) || !parts.length) return unknown;
      for (const coords of parts) {
        const poly = footprint(coords,project);
        if (!poly) return unknown;
        if (overlaps(zero,poly)) {
          const interior = inside(zero,poly.edges);
          if (interior) return {state:'inside',samples};
          if (interior===null) boundary = true;
        }
        polygons.push(poly);
      }
    }
    if (boundary || !polygons.length) return unknown;
    let known = false;
    for (const sample of samples) {
      let pose;
      try { pose = match.at(sample.t); } catch { continue; }
      for (const key of ['a','b']) {
        if (valid(pose?.[key])) sample[key] = clear(project(pose[key]),polygons);
        if (sample[key]!==null) known = true;
      }
    }
    return {state:known?'ready':'unknown',samples};
  }

  if (typeof window!=='undefined') window.checkSightline = checkSightline;
  if (typeof module!=='undefined' && module.exports) {
    module.exports = checkSightline;
    module.exports.checkSightline = checkSightline;
  }
})();
