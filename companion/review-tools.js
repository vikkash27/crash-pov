// Optional extension of the vanilla review UI. All case changes stay in the existing queue.
(() => {
  const menu = document.querySelector('main > nav .status');
  if (!menu) return;
  const shortcuts = document.createElement('div');
  shortcuts.className = 'case-links';
  for (const [url, label] of [['/static/next/index.html','Atlas'],['/zones','Coverage'],['/views','Viewpoints'],['/immersive','Street & 3D'],['/recap','Briefing'],['/replay','Replay']]) {
    const a = document.createElement('a');
    a.textContent = label;
    a.href = url;
    a.title = {Atlas:'Open the interactive case map',Replay:'Illustrative crossing, separate from evidence', Coverage:'Check coverage and public leads',
      'Street & 3D':'On-demand Google Maps views', Viewpoints:'Compare two source photos', Briefing:'Play a visual evidence summary'}[label];
    a.target = '_blank';
    a.rel = 'noopener';
    shortcuts.append(a);
  }
  menu.prepend(shortcuts);
  const css = document.createElement('style');
  css.textContent = `
    .case-links{display:flex;gap:16px;font-size:14px;font-weight:500;align-items:center;margin-right:6px}
    .case-links a{color:#244f43;text-decoration:none}
    .case-links{flex-wrap:wrap;row-gap:5px}
    #progress[data-detail] .tag{font-size:0;gap:4px}
    #progress[data-detail] .tag::after{content:attr(data-detail);font-size:12px}
    @media(max-width:1080px){main>nav{height:auto;min-height:62px;flex-wrap:wrap}main>nav .status{flex-wrap:wrap;margin:5px 0}}
    @media(max-width:360px){header .brand span{display:none}header{grid-template-columns:minmax(0,1fr) auto}#search{min-width:0}}
    .case-links a:hover{text-decoration:underline}
    #frontageDraft{margin:10px 0;padding:10px 12px;background:#edf3ed;border-left:3px solid var(--green);border-radius:3px}
    #frontageDraft strong{display:block;overflow-wrap:anywhere;font-size:14px}
    #frontageDraft p{margin:4px 0;color:#38453c}
    #frontageDraft button{height:30px;padding:0;color:var(--green);font-size:13px;text-decoration:underline;text-underline-offset:3px}
    #overlay #detailPass{background:#171916ed;border:1px solid #ffffff30;font-weight:500}
    #overlay #detailPass:hover{background:#383b36}
    #overlay #detailPass:disabled{opacity:.87}
    /* Keep controls out of the image coordinate system. The viewer measures
       #viewport for fitting, zoom and pointer-to-pixel conversion. */
    #stage{container-type:inline-size}
    #stage #viewport{top:49px}
    #stage #overlay{display:flex;align-items:flex-start;gap:8px;padding:7px}
    #overlay #position,#overlay #photoTools,#overlay #zoom{position:static}
    #overlay #position{margin-right:auto;white-space:nowrap}
    #overlay #photoTools{order:1}
    #overlay #hint{bottom:8px;left:8px}
    @container(max-width:670px){
      #stage #viewport{bottom:49px}
      #overlay #zoom{position:absolute;bottom:7px;right:7px}
      #overlay #position{font-size:0;padding:0 7px}
      #overlay #position::after{content:attr(data-counter);font:11px/35px var(--mono)}
    }
    @container(max-width:420px){
      #overlay #photoTools{gap:4px}
      #overlay #mark,#overlay #detailPass{font-size:12px;padding:0 7px}
      #overlay #mark svg{display:none}
    }
    @container(max-width:340px){
      #overlay #mark svg{display:block}
      #overlay #mark span{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
    }
    @media(max-width:850px){
      #photos #meta{max-height:none;overflow:visible;flex:none;gap:3px 6px;padding:9px 0 12px;line-height:1.45}
      #meta a{min-width:0;max-width:100%}
      #stage:not(.expanded){height:clamp(350px,calc(66vw + 98px),470px)}
    }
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
  const counter = document.getElementById('position');

  // Follow the first proposal once, only across an observed live completion.
  // Any interaction leaves the original 'Review pending' shortcut in charge.
  let observedId = null, waiting = false, touched = false;
  function preserveSelection() { touched = true; }
  for (const event of ['pointerdown','wheel','keydown','input','click']) {
    document.addEventListener(event, preserveSelection, {capture:true, passive:true});
  }
  function safeToJump() {
    return !busy && !drawing && !gesture && !chosen() && !drafts.size && !edits &&
      !forceEmpty && queueStatus === 'pending' && !document.getElementById('evidence').hidden &&
      !document.querySelector('dialog[open],#decision');
  }
  function followCompletion() {
    if (!state || !isLive()) { observedId = null; waiting = false; return; }
    if (state.id !== observedId) {
      observedId = state.id;
      waiting = state.running;
      touched = target.has('frame') && target.get('run') === state.id;
    }
    if (!waiting || state.running || ['waiting','running'].includes(review?.state)) return;
    waiting = false;
    if (touched || scanning || !safeToJump()) return;
    const first = queue('pending')[0];
    if (first) goTo(first);
  }
  const target = new URLSearchParams(location.search);
  let deepLink = target.has('frame'), session = null, review = null, notified = false;
  const progress = document.getElementById('progress');
  const declined = new Set();
  function openTarget() {
    if (!deepLink || !state) return;
    deepLink = false;
    const f = target.get('run') === state.id && state.frames.find(f => f.id === target.get('frame'));
    if (!f) return notify('That photo is from an earlier search. Showing the current case.');
    touched = true;
    select(f, f.detections.find(d => d.id === target.get('detection')) || f.detections.find(d => d.status === 'pending') || f.detections[0]);
  }
  // One local pass per case, including searches opened in multiple tabs.
  // The server owns the scan and deduplicates this request with manual checks.
  async function startReview(id) {
    try {
      await api('auto-review',{run_id:id});
      if (state?.id === id && !busy) schedule(120);
    } catch {
      if (state?.id === id) {
        review = {state:'unavailable'};
        notify('Automatic detail scan unavailable. Review the original photos.');
      }
    }
  }
  function followReview() {
    if (!state) return;
    if (state.id !== session) {
      session = state.id;
      declined.clear();
      review = null;
      notified = false;
      for (const link of shortcuts.querySelectorAll('a')) {
        if (['/views','/recap','/immersive','/replay'].includes(link.pathname))
          link.search = new URLSearchParams({run:session}).toString();
      }
      if (isLive() && state.detector?.ready) {
        review = {state:'waiting'};
        startReview(session);
      }
    }
    if (state.auto_review && state.auto_review.state!=='idle') review = state.auto_review;
    const active = isLive() && ['waiting','running'].includes(review?.state);
    const tag = progress.querySelector('.tag');
    if (active && !state.running && !busy) {
      schedule(850);
      const message = review.total ? 'Detail scan · '+review.checked+'/'+review.total : 'Checking details…';
      progress.dataset.detail = message;
      if(tag)tag.dataset.detail = message;
      progress.setAttribute('aria-label',message);
      waiting = true;
    } else {
      delete progress.dataset.detail;
      progress.removeAttribute('aria-label');
    }
    if (isLive() && !notified && review?.state && !active) {
      notified = true;
      if (review.state==='partial') notify('Some detail checks failed. Review original photos.');
      if (review.added && !touched) notify('Detail scan added '+review.added+' for final review. No automatic confirmations.');
    }
  }
  // A server draft matches digits to one public record. Neither the digits
  // nor a fixture cross-check establish that both belong to the same building.
  function frontage() {
    const frame = state && current(), mark = frame && chosen();
    const hint = state?.checks?.drafts?.[frame?.id];
    if (!mark || !isLive() || mark.status !== 'pending' || !hint?.address ||
        state.running || state.addresses_partial || ['waiting','running'].includes(review?.state) ||
        frame.detections.filter(d => d.status === 'pending').length !== 1 ||
        !['KartaView','Wikimedia Commons'].includes(frame.source) ||
        !/^(?:OWLv2|YOLOE)/.test(mark.model)) return;
    const box = hint.box;
    if (!Array.isArray(box) || box.length !== 4 || !box.every(Number.isInteger) ||
        box[0] < 0 || box[1] < 0 || box[2] <= box[0] || box[3] <= box[1] ||
        box[2] > frame.width || box[3] > frame.height) return;
    const number = hint.address.match(/^[1-9]\d{1,4}\b/)?.[0];
    if (!number) return;
    const matches = state.addresses.filter(r => r.address?.match(/^\d+/)?.[0] === number);
    const row = matches[0];
    if (matches.length !== 1 || !row.complete || !row.source || row.address !== hint.address ||
        (row.source_url || '') !== hint.source_url) return;
    const local = state.checks.grounding?.[mark.id]?.verdict;
    const opinion = state.checks.opinions?.[mark.id]?.verdict;
    if (local === 'conflict' || opinion === 'other_fixture' || hint.property_status === 'no_exact_match') return;
    return {key:draftKey(), address:hint.address, source:row.source, number,
      automatic:review?.state === 'complete' && local === 'supported' && !!hint.source_url &&
        (!opinion || opinion === 'camera_like') && (!hint.property_status || hint.property_status === 'street_match')};
  }

  function suggestAddress() {
    const form = document.getElementById('decision');
    if (!form || busy || scanning) return;
    const field = form.querySelector('#address'), proof = form.querySelector('#proof'), seen = form.querySelector('#seen');
    if (!field || !proof || !seen) return;
    const hint = frontage();
    let note = form.querySelector('#frontageDraft');
    // Update Classic's source line only. A bubbling input would record a
    // reviewer edit and could change which candidate the UI selects next.
    const fill = value => { field.value = value; field.oninput?.(); };
    const pristine = () => !drafts.has(draftKey()) && !proof.value && !seen.checked;
    if (note && (!hint || note.dataset.key !== hint.key || note.dataset.address !== hint.address)) {
      if (note.dataset.applied && pristine() && field.value === note.dataset.address) fill('');
      note.remove();
      note = null;
    }
    if (!hint || note || !pristine() || field.value || chosen().address) return;
    note = document.createElement('div');
    note.id = 'frontageDraft';
    note.dataset.key = hint.key;
    note.dataset.address = hint.address;
    const title = document.createElement('strong'), explanation = document.createElement('p');
    const action = document.createElement('button');
    action.type = 'button';
    explanation.textContent = 'Number ' + hint.number + ' matches one ' + hint.source +
      ' record. Check that the number and fixture belong to the same building.';
    note.append(title, explanation, action);
    form.querySelector('h3').after(note);
    function show(applied) {
      note.dataset.applied = applied ? 'yes' : '';
      title.textContent = applied ? 'Suggested address · verify before confirming' : hint.address;
      action.textContent = applied ? 'Undo suggestion' : 'Use suggestion';
      if (applied) fill(hint.address);
    }
    show(hint.automatic && !declined.has(hint.key) && !form.contains(document.activeElement));
    action.onclick = () => {
      if (busy || scanning || !note.isConnected || !pristine()) return;
      const next = frontage();
      if (next?.key !== hint.key || next.address !== hint.address) return;
      if (note.dataset.applied && field.value === hint.address) {
        declined.add(hint.key);
        fill('');
        show(false);
      } else if (!field.value) show(true);
    };
    form.addEventListener('input', () => note.remove(), {once:true});
  }
  function update() {
    if (deepLink && state) openTarget();
    followReview();
    followCompletion();
    suggestAddress();
    const f = state && current();
    if (f) counter.dataset.counter = counter.textContent.replace(/^FRAME\s+/, '').replace(/\s/g, '');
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
      if (found && current()?.id === frame && safeToJump()) select(current(),found);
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
