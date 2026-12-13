// Local checks are automatic. The optional second opinion can only see selected crops.
(() => {
  const rail = document.querySelector('.railHead');
  if (!rail || typeof api !== 'function') return;
  const toggle = document.createElement('button');
  toggle.id = 'openChecks';
  toggle.textContent = 'Checks';
  toggle.hidden = true;
  toggle.setAttribute('aria-haspopup','dialog');
  document.querySelector('.case-links')?.prepend(toggle);
  const panel = document.createElement('dialog');
  panel.id = 'checks';
  panel.setAttribute('aria-labelledby','checksTitle');
  panel.innerHTML = `
    <div class="split"><h2 id="checksTitle">Evidence checks</h2><button class="plain" id="closeChecks">Close</button></div>
    <p id="checkHead" role="status"></p>
    <div id="totalsCheck"></div>
    <div id="bizCheck"></div>
    <h3>Pending camera proposals</h3>
    <p id="checkNote"></p>
    <div id="proposals"></div>
    <div id="opinion"><h3>Optional second opinion</h3>
    <p>Only select public fixture crops with no people, plates or private details. OpenAI receives the selected image pixels. Each check may incur a charge. No location, notes or full photo are sent.</p>
    <button id="compareAI" class="dark" disabled>Choose crops above</button></div>
    <p id="checkFeedback" role="status"></p>
    <p>Use the original photo to check the fixture and match the building to a separate postal source. A model opinion never approves an address or establishes recording.</p>`;
  const style = document.createElement('style');
  style.textContent = `
    #openChecks{height:auto;padding:3px 6px;color:#15523d;font-size:inherit;background:#deece2}
    #checks{width:min(660px,94vw);max-height:89dvh;padding:clamp(14px,3vw,27px);overflow:auto;color:var(--ink)}
    #checks .split{align-items:center}#checks h2{margin:0}#checks p{font-size:14px;color:#50574e;line-height:1.45;margin:10px 0}
    #checks h3{margin:20px 0 6px}#checks #checkHead{font-weight:550;color:var(--green)}
    #checks .record{display:grid;grid-template-columns:90px 1fr auto;gap:12px;align-items:center;border-top:1px solid var(--line);padding:12px 0}
    #checks .record p{font-size:13px;margin:2px 0;overflow-wrap:anywhere}
    #checks .record canvas{width:90px;height:74px;object-fit:contain;background:#20231e;border-radius:4px;display:block}
    #checks .record label{display:flex;gap:5px;align-items:center;font-size:13px;margin:6px 0 0}
    #checks .record input{width:16px;height:16px;margin:0;accent-color:var(--green)}
    #checks #totalsCheck{padding:10px 14px;border-radius:6px;background:#f0f1ea;font-size:14px}
    #checks #totalsCheck p{margin:5px 0}
    #checks #opinion{border-top:1px solid var(--line)}
    #checks #checkFeedback:not(:empty){color:var(--rust)}
    @media(max-width:510px){#checks .record{grid-template-columns:85px 1fr;gap:7px}#checks .record canvas{width:82px}
      #checks .record button{grid-column:2;justify-self:start;height:30px}}
  `;
  document.head.append(style);
  document.body.append(panel);
  const item = id => panel.querySelector('#'+id);
  const action = item('compareAI');
  let opened = '', pending = false, epoch = 0;
  const opinion = result => {
    const labels = {camera_like:'Camera-like fixture',other_fixture:'Possible non-camera fixture',unclear:'Unclear'};
    return 'OpenAI · '+labels[result.verdict]+' · '+result.feature.replaceAll('_',' ');
  };
  function line(node, text, name='p') {
    const el = document.createElement(name);
    el.textContent = text;
    node.append(el);
    return el;
  }
  function refresh() {
    toggle.hidden = !state || !isLive();
    if (panel.open && state?.id!==opened) panel.close();
  }
  new MutationObserver(refresh).observe(document.getElementById('progress'),{childList:true});
  refresh();
  item('closeChecks').onclick=()=>panel.close();
  const selected = () => [...panel.querySelectorAll('input:checked')];
  function label() {
    const n = selected().length;
    action.disabled = pending || !n;
    action.textContent = pending?'Checking…':!n?'Choose crops above':'Send '+n+' crop'+(n===1?'':'s')+' to OpenAI';
  }
  async function show() {
    const turn = ++epoch;
    opened = state.id;
    item('checkHead').textContent='Checking the current case…';
    for (const id of ['totalsCheck','proposals','checkNote','checkFeedback','bizCheck'])item(id).replaceChildren();
    item('opinion').hidden=true;
    if (!panel.open) panel.showModal();
    let result;
    try { result = await api('state'); } catch { item('checkHead').textContent='Unable to load this case.'; return; }
    if (turn!==epoch || !panel.open) return;
    if (result.id!==opened || !result.checks) {panel.close();notify('Search changed. Refresh the case.');return;}
    const s=result, c=s.counts, detail=s.auto_review, checks=s.checks;
    const updating = s.running || ['waiting','running'].includes(detail.state);
    item('checkHead').textContent=updating?'Scanning public sources…':
      c.pending+' awaiting review · '+c.confirmed+' confirmed marks · '+c.rejected+' rejected';
    const totals=item('totalsCheck');
    line(totals,c.frames ? c.analysed+' of '+c.frames+' source photos analysed.' : 'No photos available. Inspect coverage before drawing conclusions.');
    line(totals,detail.state==='complete' || detail.state==='partial' ?
      'Detail pass · '+detail.checked+' checked · '+detail.added+' new · '+detail.errors+' failed.' :
      'Detail pass · '+detail.state+'.');
    line(totals,s.addresses.filter(a=>a.complete).length+' complete address candidates'+(s.addresses_partial?' · partial search':'')+'.');
    if (s.addresses.some(a=>a.city_source)) line(totals,'Some abbreviated cities use the municipality on the same address record. Verify the postal city.');
    const complete=s.businesses.filter(b=>b.complete).length;
    line(totals, s.stages.businesses==='failed' ? 'Business search unavailable.' :
      s.messages.some(m=>m.startsWith('Contact lookup is disabled'))?'Business lookup disabled.':
      complete+' of '+c.businesses+' business listings have all fields'+(s.businesses_partial?' · partial search':'')+'.');
    const audit=checks.business;
    if (audit?.total) {
      line(totals,audit.complete+' pass format checks · '+audit.needs_review.length+
        ' flagged for review, including possible duplicates. These checks do not verify contact accuracy.');
      const panel=item('bizCheck');
      if (audit.duplicate_groups.length) {
        line(panel,'Possible duplicate listings · Google Maps','h3');
        for(const group of audit.duplicate_groups) {
          line(panel,group.map(i=>s.businesses[i].name+' · '+s.businesses[i].address).join(' / '));
        }
        line(panel,'May be different units. All original listings are retained.');
      }
      if(audit.needs_review.length) {
        const more=document.createElement('details');
        line(more,'View flagged business listings · Google Maps','summary');
        for(const i of audit.needs_review) {
          const b=s.businesses[i];
          line(more,[b.name,b.address||'Address missing',b.phone?'':'Phone missing',
            b.website||b.email?'':'Website or email missing'].filter(Boolean).join(' · '));
        }
        panel.append(more);
      }
    }
    if (updating) {
      setTimeout(()=>{if(panel.open && turn===epoch)show();},1000);
      return;
    }
    const all=s.frames.flatMap((f,i)=>f.detections.map((d,j)=>({f,i,d,j}))).filter(({d})=>d.status==='pending');
    item('checkNote').textContent=all.length?'Crops show the original proposal area. Inspect opens the full photo.':'No undecided proposals. Check photos for missed objects.';
    const ready=checks.available && checks.remaining>0;
    item('opinion').hidden=!ready || !checks.eligible.length;
    const images=new Map();
    for(const {f,i,d,j} of all) {
      const row=document.createElement('div');
      row.className='record';
      const canvas=document.createElement('canvas');
      row.append(canvas);
      const info=document.createElement('div');
      row.append(info);
      line(info,'Photo '+(i+1)+' · Mark '+(j+1),'strong');
      line(info,(f.date || 'Undated')+' · '+f.source);
      line(info,d.model==='Manual'?'Manually marked':d.model.includes('second look')?'Detail pass':'Initial detector');
      if (checks.numbers[f.id]?.length) line(info,'Possible number match · '+checks.numbers[f.id][0]+' · verify on the same building.');
      if (checks.opinions[d.id]) line(info, opinion(checks.opinions[d.id]));
      const go=line(row,'Inspect','button');
      go.className='plain';
      go.onclick=async()=>{
        const next=await api('state').catch(()=>null);
        if (turn!==epoch || !panel.open || busy) return;
        const frame=next?.frames.find(x=>x.id===f.id), mark=frame?.detections.find(x=>x.id===d.id && x.status==='pending');
        if (!mark || next.id!==opened || state.id!==opened) {panel.close();notify('This proposal changed. Refresh first.');return;}
        panel.close();apply(next);tab('evidence');select(frame,mark);document.getElementById('detail')?.click();
      };
      item('proposals').append(row);
      if(!images.has(f.id)) {
        const img=new Image();
        img.src=f.url;
        images.set(f.id,img.decode().then(()=>img).catch(()=>null));
      }
      images.get(f.id).then(img=>{
        if (!img || turn!==epoch || !panel.open) return;
        const [x,y,r,b]=d.box, w=r-x,h=b-y;
        const scale=Math.min(1,256/w,256/h);
        canvas.width=Math.max(1,Math.round(w*scale));
        canvas.height=Math.max(1,Math.round(h*scale));
        canvas.getContext('2d').drawImage(img,x,y,w,h,0,0,canvas.width,canvas.height);
        if (ready && checks.eligible.includes(d.id)) {
          const choice=document.createElement('label'), input=document.createElement('input');
          input.type='checkbox';input.dataset.fid=f.id;input.dataset.mid=d.id;
          input.disabled=pending;
          input.onchange=()=>{
            if (selected().length>checks.remaining) {
              input.checked=false;item('checkFeedback').textContent='Choose at most '+checks.remaining+' more this case.';
            }
            label();
          };
          choice.append(input,'Include crop');info.append(choice);
        }
      });
    }
    label();
  }
  toggle.onclick=show;
  action.onclick=async()=>{
    const turn=epoch, id=opened, batch=selected();
    if (pending || !batch.length || id!==state?.id || !panel.open) return;
    pending=true;label();
    panel.querySelectorAll('input').forEach(el=>el.disabled=true);
    const results=await Promise.allSettled(batch.map(el=>api('visual-check',{
      run_id:id,frame_id:el.dataset.fid,detection_id:el.dataset.mid,consent:true
    })));
    pending=false;
    if (turn!==epoch || !panel.open || state?.id!==id) {
      if (panel.open && state?.id===id) show();
      return;
    }
    await show();
    if (state?.id===id && results.some(r=>r.status==='rejected'))
      item('checkFeedback').textContent='At least one visual opinion was unavailable. Inspect the original.';
  };
})();
