// Keep handles in the same grid cells as the panels, outside the markup
// that Atlas replaces during a refresh. No changes to selection or scroll.
const desktop = '(min-width: 961px)';
const clamp = (n, max) => Math.max(0, Math.min(n, max));
const arrows = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };

function controls(kind, label) {
  const bar = document.createElement('div');
  bar.className = 'a-dock a-dock-' + kind;
  bar.innerHTML = `
    <button type="button" class="a-grip" aria-label="Move ${label}. Use arrow keys to move or Home to reset."
        title="Drag or use arrow keys to move · Double-click to reset">
      <svg width="16" height="18" viewBox="0 0 16 18" fill="currentColor" aria-hidden="true">
        <circle cx="5" cy="4" r="1.5"/><circle cx="11" cy="4" r="1.5"/>
        <circle cx="5" cy="9" r="1.5"/><circle cx="11" cy="9" r="1.5"/>
        <circle cx="5" cy="14" r="1.5"/><circle cx="11" cy="14" r="1.5"/>
      </svg>
    </button>
    <button type="button" class="a-restore" aria-label="Reset ${label} position" title="Reset ${label} position" hidden>
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M2.5 3v4h4M2.8 6.5a5.4 5.4 0 1 1 .8 4.6"/>
      </svg>
    </button>`;
  return bar;
}

// A free panel remembers its offset from the view. Snapping to an edge
// keeps it docked there even when its content or the viewport changes size.
function axis(value, room, snap) {
  if (snap && value < 12) return 0;
  if (snap && value > room - 12) return Infinity;
  return clamp(value, room);
}

let dispose;
export function installDock() {
  const view = document.getElementById('view');
  if (!view || dispose) return dispose;
  const media = matchMedia(desktop);
  const panels = [
    { kind: 'list', selector: '.a-nearby', label: 'results list' },
    { kind: 'card', selector: '.a-card', label: 'selection card' },
  ];
  const resize = new ResizeObserver(layout);
  resize.observe(view);
  const abort = new AbortController();
  const { signal } = abort;
  let active;

  function place(p, point, snap = false) {
    const box = p.node.getBoundingClientRect();
    if (!box.width || !box.height) return;
    const bounds = view.getBoundingClientRect();
    const maxX = Math.max(0, bounds.width - box.width - 16);
    const maxY = Math.max(0, bounds.height - box.height - 16);
    const left = bounds.left + 8, top = bounds.top + 8;
    if (point) {
      p.pos = { x: axis(point.x - left, maxX, snap), y: axis(point.y - top, maxY, snap) };
    }
    const x = p.pos ? left + clamp(p.pos.x, maxX) - box.left + p.x : 0;
    const y = p.pos ? top + clamp(p.pos.y, maxY) - box.top + p.y : 0;
    if (p.x !== x || p.y !== y) {
      p.x = x; p.y = y;
      const offset = x || y ? x + 'px ' + y + 'px' : '';
      p.node.style.translate = p.bar.style.translate = offset;
    }
    p.restore.hidden = !p.pos;
  }

  function layout() {
    for (const p of panels) if (p.node) place(p);
  }

  function stop() {
    if (!active) return;
    const { p, id } = active;
    active = null;
    p.bar.classList.remove('is-dragging');
    if (p.grip.hasPointerCapture(id)) p.grip.releasePointerCapture(id);
  }

  function reset(p) {
    if (active?.p === p) stop();
    p.pos = null;
    if (!p.node) return;
    if (p.restore === document.activeElement) p.grip.focus({ preventScroll: true });
    place(p);
  }

  function wire(p) {
    p.bar = controls(p.kind, p.label);
    p.grip = p.bar.querySelector('.a-grip');
    p.restore = p.bar.querySelector('.a-restore');
    p.restore.addEventListener('click', () => reset(p));
    p.grip.addEventListener('dblclick', () => reset(p));
    p.grip.addEventListener('pointerdown', e => {
      if (e.button !== 0 || !e.isPrimary || active) return;
      const box = p.node.getBoundingClientRect();
      active = { p, id: e.pointerId, x: e.clientX, y: e.clientY, box, start: p.pos };
      p.grip.setPointerCapture(e.pointerId);
      p.bar.classList.add('is-dragging');
    });
    p.grip.addEventListener('pointermove', e => {
      if (active?.p !== p || active.id !== e.pointerId) return;
      const dx = e.clientX - active.x, dy = e.clientY - active.y;
      if (!active.moved && Math.hypot(dx, dy) < 3) return;
      active.moved = true;
      place(p, { x: active.box.left + dx, y: active.box.top + dy }, true);
    });
    for (const event of ['pointerup', 'pointercancel', 'lostpointercapture']) {
      p.grip.addEventListener(event, e => {
        if (active?.p === p && active.id === e.pointerId) stop();
      });
    }
    p.grip.addEventListener('keydown', e => {
      if (e.altKey || e.ctrlKey || e.metaKey) return;
      if (e.key === 'Home') { e.preventDefault(); reset(p); return; }
      if (!Object.hasOwn(arrows, e.key) || active) return;
      e.preventDefault();
      const [dx, dy] = arrows[e.key], step = e.shiftKey ? 48 : 12;
      const box = p.node.getBoundingClientRect();
      place(p, { x: box.left + step * dx, y: box.top + step * dy });
    });
  }

  function detach(p) {
    if (!p.node) return;
    if (active?.p === p) stop();
    resize.unobserve(p.node);
    p.node.style.translate = '';
    p.layer.classList.remove('a-docked', 'a-front');
    p.bar.remove();
    p.node = p.layer = null;
  }

  function sync() {
    const atlas = media.matches && view.querySelector('.atlas[data-state="street"]');
    for (const p of panels) {
      const node = atlas ? atlas.querySelector(p.selector) : null;
      if (node === p.node) continue;
      detach(p);
      if (!node) continue;
      p.node = node;
      p.layer = node.closest('.a-slot') || node;
      p.layer.classList.add('a-docked');
      p.bar.classList.remove('a-front');
      p.layer.after(p.bar);
      p.x = p.y = 0;
      resize.observe(node);
      place(p);
    }
  }

  // Raise either panel on interaction, including keyboard navigation.
  function raise(e) {
    const target = panels.find(p => p.node && (p.node.contains(e.target) || p.bar.contains(e.target)));
    if (!target) return;
    for (const p of panels) {
      p.layer?.classList.toggle('a-front', p === target);
      p.bar.classList.toggle('a-front', p === target);
    }
  }

  panels.forEach(wire);
  const observer = new MutationObserver(records => {
    if (records.some(r => r.target === view || r.target.matches('.atlas, .a-slot'))) sync();
  });
  observer.observe(view, { childList: true, subtree: true });
  media.addEventListener('change', sync, { signal });
  view.addEventListener('pointerdown', raise, { capture: true, signal });
  view.addEventListener('focusin', raise, { signal });
  document.addEventListener('atlas:reset', () => panels.forEach(reset), { signal });
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape' || !active) return;
    const { p, start } = active;
    stop();
    p.pos = start;
    place(p);
  }, { signal });
  sync();
  dispose = () => {
    abort.abort();
    observer.disconnect();
    resize.disconnect();
    panels.forEach(detach);
    dispose = null;
  };
  return dispose;
}
