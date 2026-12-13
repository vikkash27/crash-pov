// Optional extension of the vanilla review UI. All case changes stay in the existing queue.
(() => {
  const menu = document.querySelector('main > nav .status');
  if (!menu) return;
  const shortcuts = document.createElement('div');
  shortcuts.className = 'case-links';
  for (const [url, label] of [['/zones','Coverage'],['/replay','Replay']]) {
    const a = document.createElement('a');
    a.textContent = label;
    a.href = url;
    a.title = label === 'Replay' ? 'Illustrative crossing, separate from evidence' : 'Explore street imagery and address availability';
    a.target = '_blank';
    a.rel = 'noopener';
    shortcuts.append(a);
  }
  menu.prepend(shortcuts);
  const css = document.createElement('style');
  css.textContent = `
    .case-links{display:flex;gap:16px;font-size:14px;font-weight:500;align-items:center;margin-right:6px}
    .case-links a{color:#244f43;text-decoration:none}
    .case-links a:hover{text-decoration:underline}
    #overlay #detailPass{background:#171916ed;border:1px solid #ffffff30;font-weight:500}
    #overlay #detailPass:hover{background:#383b36}
    #overlay #detailPass:disabled{opacity:.87}
    @media(max-width:1110px){.case-links{gap:10px;font-size:13px}.status{gap:6px;flex-wrap:wrap}}
    @media(max-width:560px){.status{row-gap:8px}#mode:not(:empty){font-size:11px}.case-links{margin:0;font-size:12px}#progress{font-size:12px}}
    @media(max-width:420px){#mode:not(:empty){max-width:40vw}#overlay #detailPass{padding:0 8px;font-size:12px}}
  `;
  document.head.append(css);
  const tools = document.getElementById('photoTools');
  if (!tools || typeof current !== 'function' || typeof api !== 'function') return;
  const scan = document.createElement('button');
  scan.id = 'detailPass';
  scan.textContent = 'Second look';
  scan.title = 'Recheck this photo at higher detail. New boxes need review.';
  scan.hidden = true;
  tools.prepend(scan);
  let scanning = false;
  function update() {
    const f = state && current();
    scan.hidden = !(f && isLive() && ['KartaView','Wikimedia Commons'].includes(f.source) && state.detector?.ready);
    scan.disabled = scanning || busy || !f?.analysed;
    scan.textContent = scanning ? 'Scanning…' : 'Second look';
  }
  new MutationObserver(update).observe(document.getElementById('meta'), {childList:true});
  new MutationObserver(update).observe(document.getElementById('photo'), {attributes:true,attributeFilter:['src']});
  new MutationObserver(update).observe(document.getElementById('progress'), {childList:true,subtree:true});
  new MutationObserver(update).observe(document.getElementById('submit'), {attributes:true,attributeFilter:['disabled']});
  update();
  scan.onclick = async () => {
    if (!current() || scanning || busy || !isLive()) return;
    const id = state.id, frame = current().id;
    const old = new Set(current().detections.map(d => d.id));
    scanning = true;
    update();
    try {
      const result = await api('second-look',{run_id:id, frame_id:frame});
      if (state.id !== id || busy) return;
      const next = await api('state');
      if (next.id !== id || state.id !== id || busy) return;
      const found = next.frames.find(f => f.id === frame)?.detections.find(d => !old.has(d.id));
      apply(next);
      if (found && current()?.id === frame) select(current(),found);
      let note = result.already_checked ? 'Already checked this frame.' :
        result.added ? result.added + ' new suggestion' + (result.added===1?'':'s') + ' for review.' :
        'No additional suggestions. Check the original at full size.';
      if (result.hints?.length && current()?.id === frame)
        note += ' Check visible number against ' + result.hints[0].address + '.';
      notify(note);
    } catch (e) {
      if (state?.id === id) notify(e.message);
    } finally { scanning = false; update(); }
  };
})();
