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
    <section id="outerCheck" aria-labelledby="outerTitle">
      <h3 id="outerTitle">Across the corner · 100–150 m</h3>
      <p id="outerDescription">For a building visible beyond the search area, send the crash point to the US National Address Database. The main search stays at 100 m.</p>
      <button id="outerAddresses" type="button" class="plain" aria-describedby="outerDescription">Find addresses just beyond 100 m</button>
      <p id="outerStatus" role="status"></p>
      <div id="outerMatches" hidden>
        <p>Review candidates only. Match the building in the photo and verify the postal city and ZIP before using an address.</p>
        <label>Street number or name<input id="outerFilter" type="search" autocomplete="off" placeholder="Filter addresses"></label>
        <p id="outerCount" role="status"></p>
        <ul id="outerList" aria-label="Extended address candidates"></ul>
      </div>
    </section>
    <div id="bizCheck"></div>
    <h3>Pending camera proposals</h3>
    <p id="checkNote"></p>
    <div id="proposals"></div>
    <div id="opinion"><h3>Optional GPT-6.3 Astra check</h3>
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
    #checks #outerCheck{margin-top:16px;padding:0 0 14px;border-block:1px solid var(--line)}
    #checks #outerCheck h3{margin-top:14px}
    #checks #outerCheck p{font-size:13px;margin:7px 0 10px}
    #checks #outerAddresses{height:auto;min-height:38px;white-space:normal;max-width:100%;padding:7px 10px}
    #checks #outerStatus:empty{display:none}
    #checks #outerFilter{min-width:0}
    #checks #outerList{list-style:none;margin:0;padding:0;max-height:min(34dvh,310px);overflow:auto}
    #checks #outerList li{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 10px;align-items:center;padding:10px 0;border-top:1px solid var(--line);overflow-wrap:anywhere}
    #checks #outerList span{font-size:14px;font-weight:500;user-select:text}
    #checks #outerList small{font-size:12px;color:#50574e;grid-column:1}
    #checks #outerList button{grid-row:1/3;grid-column:2;font-size:13px;padding:0 9px}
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
  // A separate, opt-in search. Never write these candidates into the case or
  // the main address suggestions. Keep the filter stable across status polls.
  const outerButton=item('outerAddresses');
  let outerRun='', outerRows=[], outerRequest=0;
  function resetOuter(id) {
    outerRequest++;
    outerRun=id;
    outerRows=[];
    outerButton.disabled=false;
    item('outerFilter').value='';
    item('outerMatches').hidden=true;
    item('outerStatus').textContent='';
    item('outerList').replaceChildren();
  }
  function sourceLink(parent,row) {
    const title=row.source || 'Address source';
    let url;
    try {url=new URL(row.source_url);} catch {}
    if (!url || url.protocol!=='https:' || url.username || url.password) {
      parent.append(title);
      return;
    }
    const a=line(parent,title+' ↗','a');
    a.href=url.href;
    a.rel='noopener noreferrer';
    a.target='_blank';
  }
  function renderOuter() {
    const words=item('outerFilter').value.trim().toLowerCase().split(/\s+/);
    const matches=outerRows.filter(row=>{
      const street=row.address.split(',')[0].toLowerCase();
      return words.every(w=>street.includes(w));
    });
    item('outerCount').textContent=matches.length+' of '+outerRows.length+' candidates · distances rounded';
    const list=item('outerList');
    list.replaceChildren();
    list.scrollTop=0;
    for(const row of matches){
      const li=line(list,'','li');
      const address=line(li,row.address,'span');
      const info=line(li,Math.round(row.distance)+' m · ','small');
      sourceLink(info,row);
      if(row.city_source)info.append(' · Municipality used for city. Verify postal city.');
      const copy=line(li,'Copy','button');
      copy.type='button';
      copy.className='plain';
      copy.setAttribute('aria-label','Copy '+row.address);
      copy.onclick=async()=>{
        if(!panel.open || opened!==outerRun || state?.id!==outerRun)return;
        try {
          await navigator.clipboard.writeText(row.address);
          copy.textContent='Copied';
          setTimeout(()=>{copy.textContent='Copy';},1700);
        } catch {
          if(!address.isConnected || !panel.open)return;
          const selection=window.getSelection(), range=document.createRange();
          range.selectNodeContents(address);
          selection.removeAllRanges();
          selection.addRange(range);
          item('outerCount').textContent='Address selected. Copy it manually.';
        }
      };
    }
  }
  item('outerFilter').oninput=renderOuter;
  outerButton.onclick=async()=>{
    const id=opened;
    if(!panel.open || !id || !isLive() || id!==state?.id || id!==outerRun || outerButton.disabled)return;
    const request=++outerRequest;
    const valid=()=>request===outerRequest && id===opened && id===state?.id && panel.open;
    outerButton.disabled=true;
    item('outerMatches').hidden=true;
    item('outerStatus').textContent='Looking up public addresses beyond 100 m…';
    try {
      const result=await api('outer-addresses',{run_id:id});
      if(!valid())return;
      if(result.id!==id || !Array.isArray(result.rows))throw Error();
      outerRows=result.rows.filter(row=>typeof row?.address==='string' && row.address.trim() &&
        Number.isFinite(row.distance) && row.distance>100 && row.distance<=150);
      item('outerStatus').textContent=(result.partial?'Partial lookup. ':'')+
        (outerRows.length?'Extended results are separate from the main list.':'No additional address records returned.');
      item('outerMatches').hidden=!outerRows.length;
      renderOuter();
    } catch {
      if(valid())item('outerStatus').textContent='Extended address lookup unavailable. Try again or verify the address independently.';
    } finally {
      if(request===outerRequest)outerButton.disabled=false;
    }
  };
  panel.addEventListener('close',()=>{if(!panel.open)resetOuter('');});
  function refresh() {
    toggle.hidden = !state || !isLive();
    if (panel.open && state?.id!==opened) panel.close();
  }
  new MutationObserver(refresh).observe(document.getElementById('progress'),{childList:true});
  refresh();
  item('closeChecks').onclick=()=>panel.close();
  const selected = () => [...panel.querySelectorAll('#proposals input:checked')];
  function label() {
    const n = selected().length;
    action.disabled = pending || !n;
    action.textContent = pending?'Checking…':!n?'Choose crops above':'Send '+n+' crop'+(n===1?'':'s')+' to OpenAI';
  }
  async function show() {
    const turn = ++epoch;
    opened = state.id;
    if(outerRun!==opened)resetOuter(opened);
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
    const county=checks.county;
    if(county?.status==='ok')line(totals,county.matched+' of '+county.checked+' postal candidates agree with recognised or certified county records. '+county.undocumented+' have matching text only. '+county.conflicts+' conflicts.');
    if(county?.status==='unavailable')line(totals,'County records unavailable. Address candidates remain unverified.');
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
    const rank = mark => {
      const ai=checks.opinions[mark.id]?.verdict;
      const local=checks.grounding?.[mark.id]?.verdict;
      if(local==='conflict'||ai==='other_fixture')return 2;
      return local==='supported'||ai==='camera_like'?0:1;
    };
    all.sort((a,b)=>rank(a.d)-rank(b.d));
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
      const hint=checks.drafts?.[f.id], local=checks.grounding?.[d.id];
      if(local)line(info,local.reason,'strong');
      if(hint?.address)sourceLink(info,{source:hint.address,source_url:hint.source_url});
      if(hint)line(info,hint.reason);
      if(hint?.property_status)line(info, 'West Kite · '+({street_match:'Unique street match. Verify unit and ZIP.',no_exact_match:'No unique exact property match.'}[hint.property_status]||'Check unavailable.'));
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
    panel.querySelectorAll('#proposals input').forEach(el=>el.disabled=true);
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
