// Keep original evidence and decisions intact. A refinement is a new manual proposal.
(() => {
  'use strict';
  if (typeof chosen !== 'function' || $('refineDialog')) return;
  const style = document.createElement('style');
  style.textContent = `
    #refineCrop { width:100%; margin-top:9px }
    #refineDialog { width:94vw; max-width:670px; max-height:94dvh; overflow:auto; padding:clamp(14px,3vw,24px) }
    #refineDialog .rfRow { display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap }
    #refineDialog h2 { margin:0; font-size:21px }
    #refineDialog p { font-size:13px; line-height:1.45; margin:9px 0; color:var(--quiet) }
    #refineDialog button { min-height:38px; padding-inline:12px }
    #refineCanvas { width:100%; height:clamp(160px,36dvh,340px); background:#212421; display:block;
      touch-action:none; border-radius:7px; cursor:crosshair; user-select:none }
    #refineDialog .rfCoords { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:8px; margin-top:10px }
    #refineDialog label { min-width:0; margin:0; font-size:12px }
    #refineDialog label input[type=number] { display:block; min-width:0; width:100%; padding:6px; margin:4px 0; font-size:16px; font-variant-numeric:tabular-nums }
    #refineDialog #refineStatus { color:var(--ink); min-height:1.5em; font-weight:600 }
    #refineDialog .rfActions { border-top:1px solid var(--line); padding-top:12px }
    @media(max-width:400px) { #refineDialog .rfCoords { grid-template-columns:repeat(2,minmax(0,1fr)) } }
  `;
  document.head.append(style);
  const dialog = document.createElement('dialog');
  dialog.id = 'refineDialog';
  dialog.setAttribute('aria-labelledby','refineTitle');
  dialog.setAttribute('aria-describedby','refineInfo');
  const edges = ['Left','Top','Right','Bottom'];
  dialog.innerHTML = `
    <div class="rfRow"><h2 id="refineTitle">Refine crop</h2>
      <button class="plain" id="refineFit">Full photo</button></div>
    <p>Drag the handles or move the box. Enter exact edges in original pixels.</p>
    <canvas id="refineCanvas" aria-label="Photo with adjustable selection"></canvas>
    <div class="rfCoords">${edges.map(edge=>`<label>${edge}<input type="number" step="1" required inputmode="numeric" id="refine${edge}"></label>`).join('')}</div>
    <div class="rfRow"><p id="refineStatus" role="status"></p><button class="plain" id="refineReset">Reset</button></div>
    <p id="refineInfo">This saves a separate pending mark. Notes stay with the original. If the original is wrong, reject it separately.</p>
    <div class="rfRow rfActions"><button id="refineCancel" class="plain">Cancel</button>
      <button id="refineSave" class="primary" disabled>Save manual mark</button></div>`;
  document.body.append(dialog);
  const canvas = $('refineCanvas'), ctx = canvas.getContext('2d');
  const fields = edges.map(edge=>$('refine'+edge));
  const save = $('refineSave'), status = $('refineStatus'), fit = $('refineFit');
  const equal = (a,b) => a?.length===4 && a.every((n,i)=>n===b[i]);
  let session, drag, view;

  function ready(f) {
    return f && loaded && photo.complete && photo.getAttribute('src')===f.url &&
      photo.naturalWidth===f.width && photo.naturalHeight===f.height;
  }
  function original(data,s) {
    const f = data?.frames?.find(row=>row.id===s.frame);
    if (data?.id!==s.run || !f || f.url!==s.url || f.width!==s.w || f.height!==s.h) return;
    if (f.detections.some(d=>d.id===s.id && d.status==='pending' && equal(d.box,s.initial))) return f;
  }
  function active(s) {
    return s===session && frameId===s.frame && detectionId===s.id && ready(original(state,s));
  }
  function dismiss(message) {
    session=drag=view=null;
    dialog.close();
    ctx.clearRect(0,0,canvas.width,canvas.height);
    if (message) notify(message);
  }
  function sync() {
    if (session && !session.saving && !active(session)) dismiss('The selection changed. Reopen the current proposal.');
    let button = $('refineCrop');
    if (chosen()?.status!=='pending' || chosen()?.refined_from) return button?.remove();
    if (!button) {
      button = document.createElement('button');
      button.type='button';
      button.id='refineCrop';
      button.className='plain';
      button.textContent='Refine crop';
      button.setAttribute('aria-haspopup','dialog');
      button.onclick=open;
      $('detail')?.nextElementSibling?.after(button);
    }
    button.disabled=busy || !ready(current());
  }
  function open() {
    const d=chosen(), f=current();
    if (session || busy || d?.status!=='pending' || !ready(f)) return;
    session={run:state.id,frame:f.id,id:d.id,url:f.url,w:f.width,h:f.height,initial:d.box.slice(),box:d.box.slice(),full:false};
    fields.forEach((input,i)=>{
      input.min=i<2?0:3;
      input.max=(i%2?f.height:f.width)-(i<2?3:0);
    });
    dialog.showModal();
    update(true);
  }
  function geometry() {
    const {x,y,scale}=view;
    return session.box.map((n,i)=>(i%2?y:x)+n*scale);
  }
  function draw(recenter) {
    const {w,h,box:[l,t,r,b],full}=session;
    const {width:W,height:H}=canvas.getBoundingClientRect();
    if (!W || !H) return;
    if (recenter || !view) {
      const ratio=Math.min(2,window.devicePixelRatio||1);
      canvas.width=Math.round(W*ratio);
      canvas.height=Math.round(H*ratio);
      ctx.setTransform(canvas.width/W,0,0,canvas.height/H,0,0);
      const whole=Math.min((W-18)/w,(H-18)/h);
      const scale=full?whole:Math.max(whole,Math.min(W/(2.4*(r-l)+12),H/(2.4*(b-t)+12)));
      const offset=(size,extent,center)=>extent*scale<=size-18?(size-extent*scale)/2:
        clamp(size/2-center*scale,size-9-extent*scale,9);
      view={scale,x:offset(W,w,(l+r)/2),y:offset(H,h,(t+b)/2)};
    }
    const {x,y,scale}=view, [a,c,e,g]=geometry();
    ctx.clearRect(0,0,W,H);
    ctx.imageSmoothingEnabled=scale<1;
    ctx.drawImage(photo,x,y,w*scale,h*scale);
    ctx.fillStyle='rgba(9,14,13,.47)';
    ctx.beginPath(); ctx.rect(0,0,W,H); ctx.rect(a,c,e-a,g-c); ctx.fill('evenodd');
    ctx.strokeStyle='#151713'; ctx.lineWidth=4; ctx.strokeRect(a,c,e-a,g-c);
    ctx.strokeStyle='#ff773e'; ctx.lineWidth=2; ctx.strokeRect(a,c,e-a,g-c);
    ctx.fillStyle='white'; ctx.strokeStyle='#232522'; ctx.lineWidth=1.5;
    const points=[[a,c],[a,g],[e,c],[e,g]];
    if(e-a>42) points.push([(a+e)/2,c],[(a+e)/2,g]);
    if(g-c>42) points.push([a,(c+g)/2],[e,(c+g)/2]);
    for(const [u,v] of points){
      ctx.beginPath(); ctx.arc(u,v,5,0,Math.PI*2); ctx.fill(); ctx.stroke();
    }
  }
  function issue(box,f) {
    const [l,t,r,b]=box;
    if (!box.every(Number.isInteger) || l<0 || t<0 || r>f.width || b>f.height || r-l<3 || b-t<3)
      return 'Keep the box inside the photo, at least 3 × 3 pixels.';
    if (equal(box,session.initial)) return 'Adjust the box to save a new mark.';
    if (f.detections.some(d=>equal(d.box,box))) return 'This box already exists.';
    if (f.detections.length>=60) return 'This photo has reached the 60-mark limit.';
    return '';
  }
  function update(recenter=false,typed=false) {
    const s=session;
    if (!s || s.saving || !active(s)) return;
    if (!typed) fields.forEach((input,i)=>input.value=s.box[i]);
    const box=fields.map(input=>input.valueAsNumber);
    const error=issue(box,current());
    save.disabled=!!error;
    status.textContent=error || (box[2]-box[0])+' × '+(box[3]-box[1])+' px';
    fit.textContent=s.full?'Zoom to crop':'Full photo';
    if (fields.every(input=>input.validity.valid) && box[2]-box[0]>=3 && box[3]-box[1]>=3) s.box=box;
    draw(recenter);
  }
  fields.forEach(input=>input.oninput=()=>update(true,true));
  fit.onclick=()=>{ session.full=!session.full; update(true,true); };
  $('refineReset').onclick=()=>{ session.box=session.initial.slice(); session.full=false; update(true); };
  $('refineCancel').onclick=()=>dismiss();
  dialog.onkeydown=e=>e.stopPropagation();
  dialog.oncancel=e=>{ e.preventDefault(); if(!session?.saving) dismiss(); };
  window.addEventListener('resize',()=>{ if(session && !drag) update(true,true); });

  canvas.onpointerdown=e=>{
    if(!session || session.saving || drag || e.button!==0 || !view) return;
    const rect=canvas.getBoundingClientRect(), x=e.clientX-rect.left, y=e.clientY-rect.top;
    const [l,t,r,b]=geometry();
    if(x<l-15 || x>r+15 || y<t-15 || y>b+15) return;
    const side=(n,a,b)=>Math.min(Math.abs(n-a),Math.abs(n-b))>15?0:(n<(a+b)/2?-1:1);
    drag={id:e.pointerId,x:e.clientX,y:e.clientY,h:side(x,l,r),v:side(y,t,b),box:session.box.slice()};
    canvas.setPointerCapture(e.pointerId);
    e.preventDefault();
  };
  canvas.onpointermove=e=>{
    if(!drag || drag.id!==e.pointerId || session.saving) return;
    const {x,y,h,v,box:[l,t,r,b]}=drag, {w,h:height}=session;
    let dx=Math.round((e.clientX-x)/view.scale), dy=Math.round((e.clientY-y)/view.scale);
    if(!h && !v) {
      dx=clamp(dx,-l,w-r); dy=clamp(dy,-t,height-b);
      session.box=[l+dx,t+dy,r+dx,b+dy];
    } else session.box=[h<0?clamp(l+dx,0,r-3):l,v<0?clamp(t+dy,0,b-3):t,
      h>0?clamp(r+dx,l+3,w):r,v>0?clamp(b+dy,t+3,height):b];
    update();
  };
  canvas.onlostpointercapture=e=>{
    if(drag?.id===e.pointerId) { drag=null; update(true); }
  };

  save.onclick=async()=>{
    const s=session;
    if(!s || s.saving || save.disabled || drag || busy) return;
    if(!active(s)) return dismiss('The original proposal changed. Reopen it to try again.');
    const box=s.box.slice();
    if(issue(box,current())) return update();
    s.saving=true;
    const controls=dialog.querySelectorAll('input,button');
    controls.forEach(control=>control.disabled=true);
    status.textContent='Checking original proposal…';
    try {
      const fresh=original(await api('state'),s);
      if(!fresh || !active(s) || busy) return dismiss('The review changed. Refresh before refining another crop.');
      const problem=issue(box,fresh);
      if(problem) return dismiss(problem);
      const previous=new Set(fresh.detections.map(d=>d.id));
      if($('decision')) drafts.set(draftKey(),{address:$('address').value,proof:$('proof').value});
      status.textContent='Saving manual mark…';
      const ok=await change('mark',{frame_id:s.frame,run_id:s.run,box,refined_from:s.id},()=>{
        const added=original(state,s)?.detections.find(d=>!previous.has(d.id) && d.model==='Manual' &&
          d.status==='pending' && equal(d.box,box));
        if(!added || detectionId!==s.id || frameId!==s.frame) return;
        detectionId=added.id;
        queueStatus='pending';
        forceEmpty=false;
        edits=true;
        setMark(false);
        showBoxes(true);
      });
      dismiss(ok?'Manual mark saved. Review the original separately and reject it if incorrect.':undefined);
    } catch {
      dismiss('Could not verify the current proposal. Refresh before trying again.');
    } finally {
      controls.forEach(control=>control.disabled=false);
      save.disabled=true;
    }
  };
  // Observe only the application's render signals, never our own DOM writes.
  const observer=new MutationObserver(sync);
  observer.observe($('step'),{childList:true});
  observer.observe($('submit'),{attributes:true,attributeFilter:['disabled']});
  // The base app sets loaded in its own onload handler, which may run after us.
  photo.addEventListener('load',()=>requestAnimationFrame(sync));
  photo.addEventListener('error',()=>requestAnimationFrame(sync));
  sync();
})();
