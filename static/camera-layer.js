// Keep source-photo locations distinct from hypothetical mounts and from the report.
(() => {
  'use strict';
  const validId=id=>typeof id==='string' && /^[a-f0-9]{16}$/.test(id);
  const validPoint=p=>p && Number.isFinite(p.lat) && Number.isFinite(p.lng) &&
    Math.abs(p.lat)<=85.0511 && Math.abs(p.lng)<=180;
  const metres=6371008.8*Math.PI/180;
  function offset(origin,east,north) {
    return {lat:origin.lat+north/metres,
      lng:(origin.lng+east/(metres*Math.cos(origin.lat*Math.PI/180))+540)%360-180};
  }

  // A direction sketch, not a line-of-sight or an estimate of sensor range.
  function sightFan(view,aspect,range) {
    if(!validPoint(view?.base) || ![aspect,range,view.heading,view.fov].every(Number.isFinite) ||
       aspect<=0 || range<=0 || view.fov<5 || view.fov>80)return [];
    const r=Math.PI/180;
    const half=Math.atan(Math.tan(view.fov*r/2)*aspect);
    const path=[{lat:view.base.lat,lng:view.base.lng}];
    for(let i=-12;i<=12;i++){
      const angle=view.heading*r+half*i/12;
      path.push(offset(view.base,range*Math.sin(angle),range*Math.cos(angle)));
    }
    return [...path,path[0]];
  }

  function photoRows(data,context,target) {
    if(!validPoint(target))return [];
    const sample=context.example==='mission';
    if(!sample && (!validId(context.run) || data?.id!==context.run || data?.mode!=='live' ||
        data.lat!==target.lat || data.lng!==target.lng))return [];
    const frames=sample?data:data.frames;
    if(!Array.isArray(frames))return [];
    const rows=[];
    for(const [i,f] of frames.entries()){
      if(!f || !Array.isArray(f.detections) || ![f.width,f.height].every(n=>Number.isFinite(n) && n>0))continue;
      if(sample && ![f.east,f.north].every(Number.isFinite))continue;
      if(!sample && !validId(f.id))continue;
      const position=sample?offset(target,f.east,f.north):{lat:f.lat,lng:f.lng};
      if(!validPoint(position))continue;
      const dx=((position.lng-target.lng+540)%360-180)*metres*Math.cos(target.lat*Math.PI/180);
      if(Math.hypot(dx,(position.lat-target.lat)*metres)>105)continue;
      const marks=f.detections.filter(d=>d && ['confirmed','pending'].includes(d.status) &&
        Array.isArray(d.box) && d.box.length===4 && d.box.every(Number.isFinite) &&
        d.box[0]>=0 && d.box[1]>=0 && d.box[0]<d.box[2] && d.box[1]<d.box[3] &&
        d.box[2]<=f.width && d.box[3]<=f.height);
      if(!marks.length)continue;
      const n=sample?f.number:i+1;
      if(!Number.isSafeInteger(n)||n<1||n>999)continue;
      const thumb=sample?'/static/mission-photos/'+String(n).padStart(2,'0')+'.jpg':
        '/image/'+context.run+'/'+f.id+'-small.jpg';
      rows.push({n,position,marks,thumb,width:f.width,height:f.height,date:f.date,
        credit:f.credit,source:f.source,license:f.license,modification:f.modification,
        sourceURL:f.source_url,licenseURL:f.license_url,confirmed:marks.some(d=>d.status==='confirmed')});
    }
    return rows;
  }

  if(typeof module==='object')module.exports={photoRows,sightFan};
  if(typeof window==='undefined')return;

  window.sightlineFan=sightFan;
  window.mountCameraLayer=({map,tools,context,target,signal,active,stop})=>{
    if(!context || (!context.run && !context.example))return;
    const sample=context.example==='mission';
    const layer=document.createElement('section');
    layer.className='photo-layer';
    layer.setAttribute('aria-label','Source photos with camera proposals');
    layer.innerHTML=`
      <div class="cl-head">
        <h3>Camera leads</h3>
        <button type="button" class="cl-labels" aria-pressed="false">Map labels</button>
      </div>
      <p class="cl-summary" role="status">Checking source photos…</p>
      <div class="cl-body" hidden>
        <div class="cl-switches">
          <label><input type="checkbox" class="cl-show" checked> Show pins</label>
          <label><input type="checkbox" class="cl-only"> Confirmed only</label>
        </div>
        <p class="cl-key">Numbers show photo positions. A–C show estimated camera angles.</p>
        <div class="cl-rail" aria-label="Select a source photo" role="group"></div>
        <p class="cl-empty" hidden>No confirmed photos here. Turn off the filter to see pending leads.</p>
        <div class="cl-card">
          <div class="cl-meta"><b></b><span></span></div>
          <div class="cl-photo"><img alt="Street photo with camera proposals outlined"></div>
          <div class="cl-sources"></div>
          <div class="cl-picks"></div>
          <details><summary>Photo credit</summary><p></p></details>
        </div>
      </div>`;
    tools.querySelector('.lens-note').before(layer);
    const $=s=>layer.querySelector(s);
    const show=$('.cl-show'), only=$('.cl-only');
    const lib=window.google.maps.maps3d;
    const pins=[];
    let mode='overview',rows=[],selected=null,Pin,signature,refresh,showLabels=false,initialized=false;
    const current=()=>active() && layer.isConnected;
    const filtered=()=>rows.filter(row=>!only.checked || row.confirmed);
    function clear(){
      for(const marker of pins)marker.remove();
      pins.length=0;
    }
    function labels(){
      map.mode=showLabels?lib.MapMode.HYBRID:lib.MapMode.SATELLITE;
      $('.cl-labels').setAttribute('aria-pressed',String(showLabels));
    }
    $('.cl-labels').onclick=()=>{showLabels=!showLabels;labels()};
    function choose(n) {
      const row=filtered().find(r=>r.n===n);
      if(!row)return;
      selected=n;
      stop();
      render();
      const button=$('.cl-rail [aria-pressed=true]');
      if(button)button.focus({preventScroll:true});
    }
    function draw(){
      clear();
      if(!current() || mode!=='overview' || !show.checked)return;
      for(const r of filtered()){
        const selectedPin=selected===r.n;
        const count=r.marks.filter(d=>!only.checked || d.status==='confirmed').length;
        const title='Photo '+r.n+', '+count+' camera suggestion'+(count===1?'':'s');
        const Interactive=lib.Marker3DInteractiveElement;
        const Marker=Interactive||lib.Marker3DElement;
        if(!Marker)break;
        const marker=new Marker({position:r.position,drawsWhenOccluded:true,sizePreserved:true,
          autofitsCamera:false,zIndex:selectedPin?1000:100+r.n,...(Interactive?{title}:{})});
        if(Pin){
          marker.append(new Pin({glyphText:String(r.n),glyphColor:'#141618',scale:selectedPin?1.5:1.15,
            background:selectedPin?'#ffffff':r.confirmed?'#65e6bb':'#ffb643',
            borderColor:selectedPin?'#ff8c19':'#2b2520'}));
        }else marker.label='Photo '+r.n;
        marker.addEventListener('gmp-click',e=>{e.stopPropagation();if(current() && mode==='overview')choose(r.n)});
        pins.push(marker);
        map.append(marker);
      }
    }
    function link(parent,label,url,local=false){
      try{
        const targetURL=new URL(url,location.href);
        if(!url || (local?targetURL.origin!==location.origin:targetURL.protocol!=='https:'))return;
        const a=document.createElement('a');
        a.textContent=label;
        a.href=targetURL.href;
        a.target='_blank';
        a.rel='noopener noreferrer';
        parent.append(a);
      }catch{ /* A missing source URL should not block review. */ }
    }
    function detail(row){
      $('.cl-meta b').textContent='Photo '+row.n+' · '+(row.source||'Public photo');
      $('.cl-meta span').textContent=row.date||'Undated';
      const photo=$('.cl-photo');
      const img=photo.querySelector('img');
      img.src=row.thumb;
      img.alt='Photo '+row.n+' with '+row.marks.length+' proposed fixtures highlighted';
      photo.replaceChildren(img);
      const picks=$('.cl-picks');
      picks.replaceChildren();
      row.marks.forEach((d,i)=>{
        const [x,y,x2,y2]=d.box;
        const box=document.createElement('span');
        box.className='cl-box'+(d.status==='confirmed'?' checked':'');
        box.style.left=(x+x2)*50/row.width+'%';
        box.style.top=(y+y2)*50/row.height+'%';
        box.style.width=(x2-x)*100/row.width+'%';
        box.style.height=(y2-y)*100/row.height+'%';
        box.setAttribute('aria-hidden','true');
        photo.append(box);
        const label='Proposal '+(i+1)+' · '+(d.status==='confirmed'?'Confirmed':'Pending');
        if(!sample && validId(d.id))link(picks,label+' ↗','/static/next/index.html#evidence/'+d.id,true);
        else {
          const item=document.createElement('span');
          item.textContent=label;
          picks.append(item);
        }
      });
      const source=$('.cl-sources');
      source.replaceChildren();
      link(source,'Source photo ↗',row.sourceURL);
      link(source,row.license||'Licence',row.licenseURL);
      $('.cl-card details p').textContent=[row.credit,row.modification,'Reduced preview with proposal outlines.'].filter(Boolean).join(' · ');
    }
    function render(){
      const visible=filtered();
      const count=visible.reduce((n,r)=>n+r.marks.filter(d=>!only.checked||d.status==='confirmed').length,0);
      $('.cl-summary').textContent=rows.length?
        count+' '+(only.checked?'confirmed':'proposal'+(count===1?'':'s'))+' in '+visible.length+' photo'+(visible.length===1?'':'s')+(sample?' · SF example':''):
        'No pending or confirmed camera proposals with a nearby photo location.';
      $('.cl-body').hidden=!rows.length;
      const rail=$('.cl-rail');
      rail.replaceChildren();
      $('.cl-card').hidden=!visible.length;
      $('.cl-empty').hidden=!!visible.length;
      if(visible.length){
        const picked=visible.find(r=>r.n===selected) || visible.find(r=>r.confirmed) ||
          (sample && visible.find(r=>r.n===12)) || visible[0];
        selected=picked.n;
        for(const r of visible){
          const button=document.createElement('button');
          button.type='button';
          button.textContent=String(r.n);
          button.setAttribute('aria-label','Photo '+r.n+' · '+(r.confirmed?'confirmed':'pending'));
          button.setAttribute('aria-pressed',String(r===picked));
          button.classList.toggle('confirmed',r.confirmed);
          button.onclick=()=>choose(r.n);
          rail.append(button);
        }
        detail(only.checked?{...picked,marks:picked.marks.filter(d=>d.status==='confirmed')}:picked);
      }
      draw();
    }
    show.onchange=draw;
    only.onchange=render;
    function setMode(next){
      mode=next;
      layer.hidden=next!=='overview';
      if(initialized)labels();
      draw();
    }
    async function sync(){
      if(!current())return;
      try {
        const res=await fetch(sample?'/static/mission-photos/index.json':'/api/state',
          {cache:'no-store',signal,redirect:'error'});
        if(!res.ok)throw Error();
        const data=await res.json();
        if(!current())return;
        const next=photoRows(data,context,target);
        const key=JSON.stringify(next);
        if(signature!==key){
          rows=next;
          if(!initialized && rows.length){initialized=true;labels()}
          $('.cl-labels').hidden=!initialized;
          render();
          signature=key;
        }
      }catch{
        if(!current())return;
        clear();rows=[];signature=undefined;
        $('.cl-body').hidden=true;
        $('.cl-summary').textContent='Photo positions unavailable. You can still place a virtual camera.';
      }
      if(current() && !sample)refresh=setTimeout(sync,5000);
    }
    signal.addEventListener('abort',()=>{clearTimeout(refresh);clear();layer.remove()},{once:true});
    window.google.maps.importLibrary('marker').then(m=>{Pin=m.PinElement;if(current())draw()}).catch(()=>{});
    sync();
    return {setMode};
  };
})();
