import { land } from './scene-us.js';

const rad = Math.PI / 180;
const { sin, cos, hypot } = Math;
const amber = [255, 180, 74];
const duration = 2500;

function smooth(a, b, value) {
  const t = Math.max(0, Math.min(1, (value - a) / (b - a)));
  return t * t * (3 - 2 * t);
}

// Mesh vertices contain position, colour in byte units, and point diameter in CSS px.
function vertex(out, p, rgb, size = 1) {
  out.push(...p, ...rgb, size);
}

function sphere(lat, lng) {
  return [cos(lat) * sin(lng), sin(lat), cos(lat) * cos(lng)];
}

function globe() {
  const grid = [],
    dots = [];
  function arc(count, sample) {
    let a = sample(0);
    for (let i = 1; i <= count; i++) {
      const b = sample(i * rad);
      vertex(grid, a, [58, 58, 59]);
      vertex(grid, b, [58, 58, 59]);
      a = b;
    }
  }
  for (let n = -80; n <= 80; n += 10) arc(360, (t) => sphere(n * rad, t));
  for (let e = 0; e < 360; e += 10) arc(180, (t) => sphere(t - 90 * rad, e * rad));
  for (const [row, ...runs] of land) {
    const lat = row * 0.4 * rad;
    for (let i = 0; i < runs.length; i += 2) {
      for (let j = runs[i]; j <= runs[i + 1]; j++) {
        vertex(dots, sphere(lat, (j * 0.4 * rad) / cos(lat)), [148, 147, 142], 1.7);
      }
    }
  }
  return { grid, dots };
}

// East, north and elevation in metres. Rotate the street grid, never the compass.
function city(lat, lng, markers, polygons = null) {
  let seed = Math.round(lat * 1e6) ^ Math.imul(Math.round(lng * 1e6), 2654435761);
  function random() {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  }
  const faces = [],
    edges = [],
    lights = [],
    lots = [];
  const angle = 0.47 + random() * 0.18,
    c = cos(angle),
    s = sin(angle);
  const point = (x, y, z) => [x * c + y * s, y * c - x * s, z];
  function line(a, b, color) {
    if (polygons) return;
    vertex(edges, a, color);
    vertex(edges, b, color);
  }
  function quad(a, b, d, e, color) {
    if (polygons) {
      polygons.push({ points: [a, b, d, e], fill: 'rgb(' + color.join(',') + ')' });
      return;
    }
    for (const p of [a, b, d, a, d, e]) vertex(faces, p, color);
  }
  function corners(x, y, w, h, z) {
    return [point(x - w, y - h, z), point(x + w, y - h, z), point(x + w, y + h, z), point(x - w, y + h, z)];
  }
  function outline(rect, color) {
    rect.forEach((p, i) => line(p, rect[(i + 1) % 4], color));
  }

  // Only the two through streets have centre markings. Keep the junction clear.
  for (let d = 7; d < 450; d += 9) {
    for (const sign of [-1, 1]) {
      const a = sign * d,
        b = sign * (d + 3.5);
      line(point(a, 0, 0), point(b, 0, 0), [42, 42, 43]);
      line(point(0, a, 0), point(0, b, 0), [42, 42, 43]);
    }
  }
  const pitch = 36;
  for (let i = -14; i < 14; i++) {
    for (let j = -14; j < 14; j++) {
      const x = (i + 0.5) * pitch,
        y = (j + 0.5) * pitch;
      if (hypot(x, y) > 490) continue;
      outline(corners(x, y, 14, 14, 0), [34, 34, 36]);
      if (random() < 0.12) continue;
      const w = 8 + random() * 5,
        h = 7 + random() * 6;
      const near = hypot(x, y) < 60;
      const z = 5 + Math.floor(random() ** 2 * (near ? 5 : 10)) * 3;
      if (i === 0 && j === -1) continue;
      lots.push({ x, y, w, h, z });
    }
  }

  // Use distance to the footprint so a pin inside a large block selects that block.
  const selected = new Set();
  for (const m of markers.values()) {
    if (!m.selected || m.kind === 'crash') continue;
    const u = m.east * c - m.north * s,
      v = m.east * s + m.north * c;
    let best = Infinity,
      nearest;
    for (const lot of lots) {
      const d = hypot(Math.max(0, Math.abs(lot.x - u) - lot.w), Math.max(0, Math.abs(lot.y - v) - lot.h));
      if (d < best) {
        best = d;
        nearest = lot;
      }
    }
    selected.add(nearest);
  }
  for (const lot of lots) {
    const { x, y, w, h, z } = lot;
    const active = selected.has(lot);
    const base = corners(x, y, w, h, 0),
      roof = corners(x, y, w, h, z);
    // The orbit can expose any side. Keep the roof last for Canvas 2D.
    quad(base[0], base[1], roof[1], roof[0], active ? [113, 74, 27] : [19, 19, 21]);
    quad(base[1], base[2], roof[2], roof[1], active ? [79, 52, 22] : [14, 14, 16]);
    quad(base[2], base[3], roof[3], roof[2], active ? [91, 60, 23] : [17, 17, 19]);
    quad(base[3], base[0], roof[0], roof[3], active ? [121, 81, 32] : [21, 21, 23]);
    const g = 23 + random() * 5;
    quad(...roof, active ? [177, 118, 43] : [g, g, g + 3]);
    if (polygons) continue;
    outline(roof, active ? amber : [67, 67, 70]);
    for (let k = 0; k < 4; k++) line(base[k], roof[k], active ? amber : [39, 39, 42]);
    if (random() < 0.68) outline(corners(x, y, w * 0.48, h * 0.4, z), active ? amber : [44, 44, 47]);
    for (let level = 2.6; level < z - 1; level += 3.4) {
      for (let k = -2; k <= 2; k++) {
        if (random() < 0.065) vertex(lights, point(x + (k * w) / 3, y - h, level), [158, 136, 103], 2.2);
        if (random() < 0.045) vertex(lights, point(x + w, y + (k * h) / 3, level), [140, 120, 94], 2);
      }
    }
  }
  return { faces, edges, lights };
}

const vertexShader = `
attribute vec3 position, color;
attribute float diameter;
uniform vec2 viewport, center;
uniform vec3 right, up, front;
uniform float scale, ratio, opacity;
uniform bool earth, screen;
varying vec4 ink;
void main() {
  vec3 p = vec3(dot(right,position), dot(up,position), dot(front,position));
  vec2 xy = center + p.xy * scale;
  gl_Position = screen ? vec4(position.xy,0.,1.) :
    vec4(2.*xy/viewport-1., -p.z/1000., 1.);
  // Keep land samples distinct on smaller globes, even on high-DPI screens.
  float density = earth && diameter < 2. ? min(1.,scale/355.) : 1.;
  gl_PointSize = max(1., diameter * ratio * density);
  float fog = earth ? smoothstep(0.,.45,p.z) :
    1. - .98*smoothstep(90.,460.,length(position.xy));
  ink = vec4(color/255., fog*opacity);
}`;

const fragmentShader = `
precision highp float;
uniform vec2 viewport, center;
uniform float scale, ratio, opacity, tilt;
uniform bool screen, earth, roundPoint, locator;
varying vec4 ink;
void main() {
  vec2 pixel = gl_FragCoord.xy/ratio;
  vec2 v = (pixel-center)/scale;
  vec2 uv = (pixel/viewport-.5)*2.;
  float vignette = 1.-.55*smoothstep(.48,1.35,length(uv));
  vec3 ground = vec3(5./255.);
  if (screen && earth) {
    float r = length(v);
    float d = (r-1.)*scale;
    float light = max(0.,dot(v,vec2(.35,.88)));
    float shade = .035+.035*light+.075*pow(min(r,1.),5.)*(.2+light);
    shade += (.14+.25*light)*exp(-abs(d)*.92);
    float alpha = 1.-smoothstep(0.,1.5,d);
    // Fine graduations sit outside the limb, with a longer mark at each 30°.
    if (d > 5. && d < 18.) {
      float angle = atan(v.y,v.x);
      float tick = abs(sin(60.*angle))*scale/60.;
      bool major = cos(12.*angle) > .999;
      alpha = (major ? .5 : .22)*(1.-smoothstep(.08,.85,tick));
      float extent = major ? 17. : 10.;
      alpha *= smoothstep(5.,6.,d)*(1.-smoothstep(extent-1.,extent,d));
      shade = .82;
    }
    gl_FragColor = vec4(vec3(shade),opacity*alpha);
  } else if (screen) {
    vec2 q = v/vec2(1.,tilt);
    float r = length(q);
    float d = (r-100.)*scale;
    if (d < -2. || d > 4.*scale+2.) discard;
    float dash = smoothstep(-.2,.2,sin(128.*atan(q.y,q.x)));
    float slope = length(normalize(q)/vec2(1.,tilt));
    d /= slope;
    float line = .83*(1.-smoothstep(.26,1.35,abs(d)));
    float outer = (r-104.)*scale/slope;
    line += .32*dash*(1.-smoothstep(.18,1.15,abs(outer)));
    gl_FragColor = vec4(vec3(.94,.94,.91),line*opacity);
  } else {
    float alpha = ink.a;
    if (locator) {
      float d = length(gl_PointCoord-.5)*44.;
      alpha *= 1.-smoothstep(3.6,4.8,d) + .45*(1.-smoothstep(.1,1.,abs(d-17.)));
    } else if (roundPoint) {
      alpha *= 1.-smoothstep(.30,.50,length(gl_PointCoord-.5));
    }
    gl_FragColor = vec4(mix(ground,ink.rgb,vignette),alpha);
  }
}`;

function renderer(gl) {
  const program = gl.createProgram();
  const buffers = new Map();
  function release() {
    for (const { buffer } of buffers.values()) gl.deleteBuffer(buffer);
    buffers.clear();
    gl.useProgram(null);
    gl.deleteProgram(program);
  }
  function attach(type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
    gl.deleteShader(shader);
  }
  attach(gl.VERTEX_SHADER, vertexShader);
  attach(gl.FRAGMENT_SHADER, fragmentShader);
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    release();
    return null;
  }
  gl.useProgram(program);
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
  gl.depthFunc(gl.LEQUAL);
  gl.polygonOffset(1, 1);
  gl.clearColor(5 / 255, 5 / 255, 5 / 255, 1);
  const u = {};
  for (const name of [
    'center',
    'viewport',
    'right',
    'up',
    'front',
    'scale',
    'ratio',
    'opacity',
    'earth',
    'screen',
    'roundPoint',
    'locator',
    'tilt'
  ])
    u[name] = gl.getUniformLocation(program, name);
  const attributes = ['position', 'color', 'diameter'].map((name) => gl.getAttribLocation(program, name));

  function upload(name, data) {
    const buffer = buffers.get(name)?.buffer || gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW);
    buffers.set(name, { buffer, count: data.length / 7 });
  }
  function draw(name, type, alpha) {
    const { buffer, count } = buffers.get(name);
    if (!count || alpha <= 0) return;
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    attributes.forEach((a, i) => {
      gl.enableVertexAttribArray(a);
      gl.vertexAttribPointer(a, i === 2 ? 1 : 3, gl.FLOAT, false, 28, i * 12);
    });
    gl.uniform1f(u.opacity, alpha);
    gl.uniform1i(u.screen, name === 'screen');
    gl.uniform1i(u.locator, name === 'hub');
    gl.uniform1i(u.roundPoint, type === gl.POINTS);
    gl.drawArrays(type, 0, count);
  }
  const screen = [];
  for (const p of [
    [-1, -1, 0],
    [3, -1, 0],
    [-1, 3, 0]
  ])
    vertex(screen, p, amber);
  upload('screen', screen);
  for (const [name, data] of Object.entries(globe())) upload(name, data);

  let cityKey;
  function render(view, markers, dirty) {
    const { width, height, ratio, cx, cy, lat, lng, radius, scale, tilt, blend } = view;
    gl.viewport(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.uniform2f(u.viewport, width, height);
    gl.uniform2f(u.center, cx, height - cy);
    gl.uniform1f(u.ratio, ratio);
    if (dirty) {
      const pins = [],
        hub = [];
      vertex(hub, sphere(view.targetLat, view.targetLng), amber, 44);
      upload('hub', hub);
      for (const m of markers.values()) {
        const crash = m.kind === 'crash';
        vertex(
          pins,
          [m.east, m.north, 0],
          crash || m.selected ? amber : [208, 208, 204],
          crash ? 11 : m.selected ? 8 : m.kind === 'photo' ? 3 : 5
        );
      }
      upload('pins', pins);
    }
    if (blend < 1) {
      gl.uniform1i(u.earth, 1);
      gl.uniform1f(u.scale, radius);
      gl.uniform3f(u.right, cos(lng), 0, -sin(lng));
      gl.uniform3f(u.up, -sin(lat) * sin(lng), cos(lat), -sin(lat) * cos(lng));
      gl.uniform3f(u.front, cos(lat) * sin(lng), sin(lat), cos(lat) * cos(lng));
      draw('screen', gl.TRIANGLES, 1 - blend);
      draw('grid', gl.LINES, 0.57 * (1 - blend));
      draw('dots', gl.POINTS, 1 - blend);
      draw('hub', gl.POINTS, 1 - blend);
    }
    if (blend > 0) {
      if (cityKey !== view.cityKey) {
        const blocks = city(view.targetLat / rad, view.targetLng / rad, markers);
        for (const [name, data] of Object.entries(blocks)) upload(name, data);
        cityKey = view.cityKey;
      }
      const lift = Math.sqrt(1 - tilt * tilt);
      gl.uniform1i(u.earth, 0);
      gl.uniform1f(u.scale, scale);
      gl.uniform1f(u.tilt, tilt);
      const { c, s } = view;
      gl.uniform3f(u.right, c, s, 0);
      gl.uniform3f(u.up, -s * tilt, c * tilt, lift);
      gl.uniform3f(u.front, s * lift, -c * lift, tilt);
      gl.enable(gl.DEPTH_TEST);
      gl.enable(gl.POLYGON_OFFSET_FILL);
      draw('faces', gl.TRIANGLES, blend);
      gl.disable(gl.POLYGON_OFFSET_FILL);
      draw('edges', gl.LINES, 0.76 * blend);
      draw('lights', gl.POINTS, blend);
      gl.disable(gl.DEPTH_TEST);
      draw('screen', gl.TRIANGLES, blend);
      draw('pins', gl.POINTS, blend);
    }
  }
  return { render, release };
}

// Browsers without WebGL can still show the same geography and footprints.
// Paint on state changes and during a flight, leaving idle frames static.
function canvasRenderer(ctx) {
  const { grid, dots } = globe();
  let cityKey, polygons, bearing;
  function dot(x, y, r, color) {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();
  }
  function render(view, markers) {
    const { width, height, ratio, cx, cy, radius, lat, lng, scale, tilt, blend } = view;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.globalAlpha = 1;
    ctx.fillStyle = '#050505';
    ctx.fillRect(0, 0, width, height);
    ctx.translate(cx, cy);
    if (blend < 1) {
      const a = cos(lng),
        b = sin(lng),
        c = cos(lat),
        s = sin(lat);
      function project(p, i) {
        const x = p[i],
          y = p[i + 1],
          z = p[i + 2];
        const depth = b * x + a * z;
        if (s * y + c * depth < 0.02) return null;
        return [(a * x - b * z) * radius, (s * depth - c * y) * radius];
      }
      ctx.globalAlpha = 1 - blend;
      dot(0, 0, radius, '#101011');
      ctx.lineWidth = 1;
      ctx.strokeStyle = '#535355';
      ctx.stroke();
      ctx.beginPath();
      for (let i = 0; i < grid.length; i += 14) {
        const p = project(grid, i),
          q = project(grid, i + 7);
        if (p && q) {
          ctx.moveTo(...p);
          ctx.lineTo(...q);
        }
      }
      ctx.strokeStyle = '#272729';
      ctx.stroke();
      ctx.fillStyle = '#858581';
      const size = Math.max(1 / ratio, 1.4 * Math.min(1, radius / 355));
      for (let i = 0; i < dots.length; i += 7) {
        const p = project(dots, i);
        if (p) ctx.fillRect(p[0] - size / 2, p[1] - size / 2, size, size);
      }
      const hub = project(sphere(view.targetLat, view.targetLng), 0);
      if (hub) dot(...hub, 4.5, '#ffb44a');
    }
    if (blend <= 0) return;
    if (cityKey !== view.cityKey) {
      polygons = [];
      city(view.targetLat / rad, view.targetLng / rad, markers, polygons);
      cityKey = view.cityKey;
      bearing = null;
    }
    const lift = Math.sqrt(1 - tilt * tilt);
    const { c, s } = view;
    if (bearing !== view.angle) {
      // Draw the far walls first as the camera rotates around the blocks.
      for (const face of polygons) {
        face.depth = face.points.reduce((sum, [x, y]) => sum + c * y - s * x, 0);
      }
      polygons.sort((a, b) => b.depth - a.depth);
      bearing = view.angle;
    }
    ctx.strokeStyle = '#343436';
    ctx.lineWidth = 0.8;
    for (const { points, fill } of polygons) {
      const [x, y] = points[0];
      const sx = cx + (c * x + s * y) * scale;
      const sy = cy - (c * y - s * x) * scale * tilt;
      if (sx < -50 * scale || sx > width + 50 * scale || sy < -75 * scale || sy > height + 75 * scale)
        continue;
      ctx.globalAlpha = blend * (1 - smooth(110, 420, hypot(x, y)));
      ctx.fillStyle = fill;
      ctx.beginPath();
      for (const [east, north, z] of points)
        ctx.lineTo((c * east + s * north) * scale, -((c * north - s * east) * tilt + z * lift) * scale);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    }
    ctx.globalAlpha = blend;
    ctx.lineWidth = 1.3;
    for (const r of [100, 104]) {
      ctx.strokeStyle = r === 100 ? '#cfcfcb' : '#585859';
      ctx.setLineDash(r === 100 ? [] : [5, 6]);
      ctx.beginPath();
      ctx.ellipse(0, 0, r * scale, r * scale * tilt, 0, 0, Math.PI * 2);
      ctx.stroke();
    }
    ctx.setLineDash([]);
    for (const m of markers.values()) {
      const crash = m.kind === 'crash';
      dot(
        (c * m.east + s * m.north) * scale,
        -(c * m.north - s * m.east) * scale * tilt,
        crash ? 4.5 : 2.5,
        crash || m.selected ? '#ffb44a' : '#cececc'
      );
    }
  }
  return { render, static: true };
}

function attempt(fn) {
  try {
    return fn();
  } catch {
    return null;
  }
}

export function createScene(canvas, options = {}) {
  const reduced = !!options?.reducedMotion;
  const doc = canvas?.ownerDocument || globalThis.document;
  const win = doc?.defaultView || globalThis;
  const now = () => win.performance?.now() ?? Date.now();
  let width = 1,
    height = 1,
    ratio = 1;
  let mode = 'earth',
    targetLat = 39 * rad,
    targetLng = -98 * rad;
  let elapsed = 0,
    previous = now(),
    started = 0;
  let frame = null,
    destroyed = false,
    dirty = true,
    painter = null;
  let view,
    flight,
    transition,
    selection = '';
  const markers = new Map(),
    listeners = new Set();
  const clamp = (x, a, b) => Math.max(a, Math.min(x, b));
  const ground = () => ({ east: 0, north: 0, angle: 0, tilt: null, zoom: 1 });
  let street = ground(), earth = null, drag = null;
  let left = 0, top = 0;

  // The camera and HTML labels share a single CSS-pixel transform. Oscillating
  // longitude keeps the target on the near hemisphere even if Earth is left open.
  function camera() {
    let t = mode === 'street' ? 1 : 0;
    if (mode === 'flight') {
      const age = elapsed - started;
      if (reduced) t = 1;
      else if (flight) t = Math.min(1, age / duration);
      else {
        const phase = age % 6200;
        t = phase < duration ? phase / duration : 1 - smooth(3400, 5600, phase);
      }
    }
    if (transition) {
      const f = Math.min(1, (elapsed - started) / duration);
      t = transition.from + (t - transition.from) * f;
      if (f === 1) transition = null;
    }
    const blend = smooth(0.29, 0.62, t);
    const descent = smooth(0.24, 1, t);
    const orbit = reduced ? 0 : sin(elapsed / 22000);
    const globeWeight = 1 - smooth(0, 0.36, t);
    const lat = targetLat + (earth ? earth.lat - targetLat : 0) * globeWeight;
    const lng = targetLng + (earth ? earth.longitudeOffset : orbit * 0.13) * globeWeight;
    const radius = Math.min(height * 0.394, width * 0.34) * (1 + 6 * smooth(0, 0.74, t) ** 2) *
      (1 + ((earth?.zoom ?? 1) - 1) * globeWeight);
    const scale = (1 + (street.zoom - 1) * descent) *
      (Math.min(width * 0.395, height * 0.314, width * 0.205 + 38) * (0.235 + 0.765 * descent)) / 100;
    const tilt = 0.94 + ((street.tilt ?? (0.635 - 0.012 * orbit)) - 0.94) * descent;
    const angle = street.angle * descent, c = cos(angle), s = sin(angle);
    const cx = width * (0.5 + 0.13 * smooth(480, 1050, width) * (1 - smooth(0, 0.55, t))) -
      (street.east * c + street.north * s) * scale * descent;
    const cy = height * 0.5 + (street.north * c - street.east * s) * scale * tilt * descent;
    const cityKey = [targetLat, targetLng, selection].join('/');
    return {
      width,
      height,
      ratio,
      cx,
      cy,
      lat,
      lng,
      targetLat,
      targetLng,
      radius,
      scale,
      tilt,
      angle, c, s,
      blend,
      t,
      cityKey
    };
  }

  function project(id) {
    const m = markers.get(id);
    if (!m || !view || destroyed) return null;
    const { cx, cy, radius, lat, lng, scale, tilt, blend, c, s } = view;
    let x = cx + (m.east * c + m.north * s) * scale,
      y = cy - (m.north * c - m.east * s) * scale * tilt;
    const orbital = blend < 0.5;
    if (orbital) {
      x = cx + radius * cos(targetLat) * sin(targetLng - lng);
      y = cy - radius * (cos(lat) * sin(targetLat) - sin(lat) * cos(targetLat) * cos(targetLng - lng));
    }
    const facing = sin(lat) * sin(targetLat) + cos(lat) * cos(targetLat) * cos(targetLng - lng);
    const visible = (!orbital || (m.kind === 'crash' && facing > 0.02)) &&
      x >= 0 && x <= width && y >= 0 && y <= height;
    return { x: x + left, y: y + top, visible };
  }

  // Navigation changes the camera only. Keep the search point, distances and
  // model geometry fixed when the store refreshes or the selection changes.
  function manual() {
    if (destroyed || mode === 'flight' || !view) return false;
    if (transition) {
      transition = null;
      view = camera();
    }
    if (mode === 'earth') {
      earth ??= { lat: view.lat, longitudeOffset: view.lng - targetLng, zoom: 1 };
    } else street.tilt ??= view.tilt;
    return true;
  }

  function redraw() {
    view = camera();
    schedule();
  }

  function pan(dx, dy) {
    // Invert the same heading, foreshortening and scale used by project().
    const u = dx / view.scale, v = -dy / (view.scale * view.tilt);
    street.east -= view.c * u - view.s * v;
    street.north -= view.s * u + view.c * v;
    const limit = Math.max(1, hypot(street.east, street.north) / 220);
    street.east /= limit;
    street.north /= limit;
  }

  function rotate(angle) {
    const key = mode === 'earth' ? 'longitudeOffset' : 'angle';
    const nav = mode === 'earth' ? earth : street;
    const a = nav[key] + angle;
    nav[key] = Math.atan2(sin(a), cos(a));
  }

  function zoom(factor, x = width / 2, y = height / 2) {
    if (mode === 'earth') {
      earth.zoom = clamp(earth.zoom * factor, 0.65, 3.8);
    } else {
      // Keep the ground point beneath the cursor stationary during wheel zoom.
      const next = clamp(street.zoom * factor, 0.6, 5);
      const k = street.zoom / next - 1;
      pan((x - width / 2) * k, (y - height / 2) * k);
      street.zoom = next;
    }
  }

  function navigate(action) {
    if (!['in', 'out', 'reset', 'left', 'right'].includes(action) || !manual()) return false;
    endDrag();
    if (action === 'reset') {
      if (mode === 'earth') earth = { lat: targetLat, longitudeOffset: 0, zoom: 1 };
      else street = { ...ground(), tilt: 0.635 };
    } else if (action === 'in' || action === 'out') zoom(action === 'in' ? 1.25 : 0.8);
    else rotate((action === 'left' ? -1 : 1) * (mode === 'earth' ? -15 : 15) * rad);
    redraw();
    return true;
  }

  function pointerDown(e) {
    if (drag || e.isPrimary === false || ![0, 2].includes(e.button) || !manual()) return;
    e.preventDefault();
    drag = { id: e.pointerId, rotate: e.button === 2 || e.shiftKey, x: e.clientX, y: e.clientY };
    canvas.dataset.dragging = drag.rotate || mode === 'earth' ? 'rotate' : 'pan';
    attempt(() => canvas.setPointerCapture(e.pointerId));
    redraw();
  }

  function pointerMove(e) {
    if (!drag || e.pointerId !== drag.id) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    drag.x = e.clientX;
    drag.y = e.clientY;
    if (mode === 'earth') {
      rotate(-dx / (view.radius * Math.max(0.35, cos(earth.lat))));
      earth.lat = clamp(earth.lat + dy / view.radius, -Math.PI / 2, Math.PI / 2);
    } else if (drag.rotate) {
      rotate(dx * 0.006);
      street.tilt = clamp(street.tilt + dy * 0.0025, 0.36, 0.98);
    } else pan(dx, dy);
    redraw();
  }

  function endDrag(e) {
    if (!drag || (e?.pointerId != null && e.pointerId !== drag.id)) return;
    const { id } = drag;
    drag = null;
    delete canvas.dataset.dragging;
    attempt(() => canvas.releasePointerCapture(id));
  }

  function wheel(e) {
    if (e.ctrlKey || e.metaKey || !e.deltaY || drag || !manual()) return;
    e.preventDefault();
    const units = e.deltaMode === 1 ? 18 : e.deltaMode === 2 ? height : 1;
    zoom(Math.exp(clamp(-e.deltaY * units * 0.002, -0.65, 0.65)), e.clientX - left, e.clientY - top);
    redraw();
  }

  function contextMenu(e) {
    if (mode !== 'flight') e.preventDefault();
  }

  function settle() {
    const current = flight;
    flight = null;
    current?.resolve();
  }

  function schedule(idle = false) {
    if (destroyed || doc?.hidden || frame !== null || !win.requestAnimationFrame) return;
    // Orbit and drift move by fractions of a pixel. Keep full cadence for flights.
    frame = attempt(() =>
      win.requestAnimationFrame(() => {
        if (idle && !drag && !dirty && !transition && mode !== 'flight' && now() - previous < 32) {
          frame = null;
          schedule(true);
        } else render();
      })
    );
  }

  function dispose() {
    attempt(() => painter?.release?.());
    painter = null;
  }

  function render() {
    frame = null;
    if (destroyed || doc?.hidden) return;
    const time = now();
    if (!reduced) elapsed += Math.max(0, time - previous);
    previous = time;
    if (flight && elapsed - started >= duration) {
      mode = 'street';
      settle();
    }
    view = camera();
    if (painter) {
      try {
        painter.render(view, markers, dirty);
        dirty = false;
      } catch {
        dispose();
      }
    }
    for (const fn of [...listeners]) attempt(fn);
    const drift = mode === 'earth' ? !earth : street.tilt === null;
    if (!reduced && ((drift && painter && !painter.static) || transition || mode === 'flight')) schedule(true);
  }

  function resize() {
    if (destroyed) return;
    const rect = attempt(() => canvas.getBoundingClientRect());
    left = rect?.left || 0;
    top = rect?.top || 0;
    width = rect?.width || canvas?.clientWidth || win.innerWidth || 1;
    height = rect?.height || canvas?.clientHeight || win.innerHeight || 1;
    ratio = Math.min(2, win.devicePixelRatio || 1);
    attempt(() => {
      const w = Math.round(width * ratio),
        h = Math.round(height * ratio);
      if (canvas.width !== w) canvas.width = w;
      if (canvas.height !== h) canvas.height = h;
    });
    view = camera();
    schedule();
  }

  function setTarget(point) {
    if (destroyed || !Number.isFinite(point?.lat) || !Number.isFinite(point?.lng)) return;
    if (Math.abs(point.lat) > 90 || Math.abs(point.lng) > 180) return;
    if (targetLat === point.lat * rad && targetLng === point.lng * rad) return;
    endDrag();
    street = ground();
    earth = null;
    targetLat = point.lat * rad;
    targetLng = point.lng * rad;
    dirty = true;
    view = camera();
    schedule();
  }

  function setMarkers(list) {
    if (destroyed) return;
    markers.clear();
    selection = '';
    if (Array.isArray(list))
      for (const item of list) {
        if (item?.id == null) continue;
        const distance = Number.isFinite(item.distance) ? item.distance : 0;
        const bearing = Number.isFinite(item.bearing) ? item.bearing * rad : 0;
        if (item.selected && item.kind !== 'crash') selection += distance + ',' + bearing + '/';
        markers.set(item.id, {
          kind: item.kind,
          selected: !!item.selected,
          east: distance * sin(bearing),
          north: distance * cos(bearing)
        });
      }
    dirty = true;
    view = camera();
    schedule();
  }

  function setMode(next, config = {}) {
    if (destroyed || !['earth', 'flight', 'street'].includes(next)) return;
    if (next === mode && config.animate !== false) return;
    endDrag();
    if (flight && next !== 'flight') settle();
    const animate = config?.animate && !reduced && mode !== next && next !== 'flight';
    transition = animate ? { from: view.t } : null;
    mode = next;
    if (!flight) {
      started = elapsed;
      previous = now();
    }
    view = camera();
    schedule();
  }

  function flyIn() {
    if (destroyed) return Promise.resolve();
    endDrag();
    if (reduced || !win.requestAnimationFrame) {
      setMode('street');
      return Promise.resolve();
    }
    if (!flight) {
      let resolve;
      const promise = new Promise((done) => {
        resolve = done;
      });
      flight = { resolve, promise };
      transition = null;
      mode = 'flight';
      started = elapsed;
      previous = now();
      view = camera();
      schedule();
    }
    return flight.promise;
  }

  function onFrame(fn) {
    if (destroyed || typeof fn !== 'function') return () => {};
    listeners.add(fn);
    schedule();
    return () => listeners.delete(fn);
  }

  function pause() {
    if (frame !== null) attempt(() => win.cancelAnimationFrame(frame));
    frame = null;
  }
  function visibility() {
    previous = now();
    if (doc.hidden) { endDrag(); pause(); }
    else schedule();
  }
  function lost(event) {
    event.preventDefault();
    painter = null; // The browser discards all resources on context loss.
    schedule();
  }
  function init() {
    if (destroyed) return;
    const gl = attempt(() => canvas.getContext('webgl', { alpha: false, antialias: true, depth: true }));
    painter = gl
      ? attempt(() => renderer(gl))
      : attempt(() => {
          const ctx = canvas.getContext('2d');
          return ctx && canvasRenderer(ctx);
        });
    dirty = true;
    resize();
  }
  const events = [
    [doc, 'visibilitychange', visibility],
    [win, 'resize', resize],
    [win, 'blur', endDrag],
    [canvas, 'pointerdown', pointerDown],
    [canvas, 'pointermove', pointerMove],
    [canvas, 'pointerup', endDrag],
    [canvas, 'pointercancel', endDrag],
    [canvas, 'lostpointercapture', endDrag],
    [canvas, 'contextmenu', contextMenu],
    [canvas, 'wheel', wheel, { passive: false }],
    [canvas, 'webglcontextlost', lost],
    [canvas, 'webglcontextrestored', init]
  ];
  for (const [target, name, fn, config] of events) attempt(() => target.addEventListener(name, fn, config));
  const observer = attempt(() => new win.ResizeObserver(resize));
  attempt(() => observer?.observe(canvas));
  init();

  function destroy() {
    if (destroyed) return;
    destroyed = true;
    endDrag();
    pause();
    for (const [target, name, fn] of events) attempt(() => target.removeEventListener(name, fn));
    attempt(() => observer?.disconnect());
    listeners.clear();
    markers.clear();
    dispose();
    settle();
  }
  return { setMode, setTarget, setMarkers, project, onFrame, flyIn, navigate, resize, destroy };
}
