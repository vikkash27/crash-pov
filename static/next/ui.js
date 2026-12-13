// Small shared helpers for views. No state here.
export const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const el = (html) => { const t = document.createElement('template'); t.innerHTML = html.trim(); return t.content.firstElementChild; };
export const metres = m => (m == null || !isFinite(m) ? '' : Math.round(m) + ' m');
export const score = s => (typeof s === 'number' ? s.toFixed(2) : '');
export function day(iso) {
  if (!iso) return '';
  const d = new Date(iso + (iso.length === 10 ? 'T00:00:00' : ''));
  return isNaN(d) ? esc(iso) : d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
}
// A zoomed crop of a detection, as a div using the frame image as background.
// box is [x0, y0, x1, y1] in native pixels of the frame. pad widens the view around the box.
export function crop(frame, box, { pad = 1.6, full = false } = {}) {
  const [x0, y0, x1, y1] = box, bw = Math.max(1, x1 - x0), bh = Math.max(1, y1 - y0);
  const node = document.createElement('div');
  node.className = 'crop';
  const apply = () => {
    const w = node.clientWidth || 160, h = node.clientHeight || 110;
    const scale = Math.min(w / (bw * pad * 2), h / (bh * pad * 2)) * 2; // displayed px per native px
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    node.style.backgroundImage = `url("${full ? frame.url : frame.url}")`;
    node.style.backgroundRepeat = 'no-repeat';
    node.style.backgroundSize = `${frame.width * scale}px ${frame.height * scale}px`;
    node.style.backgroundPosition = `${w / 2 - cx * scale}px ${h / 2 - cy * scale}px`;
  };
  requestAnimationFrame(apply);
  if ('ResizeObserver' in window) new ResizeObserver(apply).observe(node);
  return node;
}
export const statusPill = s => `<span class="pill ${s === 'confirmed' ? 'ok' : s === 'rejected' ? 'bad' : 'wait'}">${s === 'confirmed' ? 'Confirmed' : s === 'rejected' ? 'Rejected' : 'Pending'}</span>`;
