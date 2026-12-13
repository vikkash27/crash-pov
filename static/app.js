'use strict';

const $ = id => document.getElementById(id);
const paths = {
  eye:'M2 12Q12-3 22 12 12 27 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z',
  hidden:'M2 12q2-3 5-5m3-2q6-1 12 7-2 3-5 5m-3 2q-6 1-12-7M3 3l18 18',
  locate:'M3 12H1m22 0h-2M12 3V1m0 22v-2M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z',
  down:'m6 9 6 6 6-6', left:'m15 6-6 6 6 6',right:'m9 6 6 6-6 6',
  search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0ZM16 16l5 5',
  help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM9 9a3 3 0 1 1 5 2.2c-1.5 1.2-2 1.4-2 2.8m0 3h.01',
  file:'M5 2h9l5 5v15H5ZM14 2v6h5M8 12h8m-8 4h6',
  camera:'M2 5.5 4 3l17 5-2 6.5L2 9.5ZM17 14l-.7 2-4-1.2m-3-3-2 5.7H3m0-3V21',
  shop:'M3 10v11h18V10M2 8l2-5h16l2 5M2 8a3.3 3.3 0 0 0 6.66 0 3.3 3.3 0 0 0 6.67 0A3.3 3.3 0 0 0 22 8M9 21v-6h6v6',
  square:'M4 7V4h3m10 0h3v3m0 10v3h-3M7 20H4v-3M10 4h4m6 6v4m-10 6h4M4 10v4M9 12h6m-3-3v6',
  expand:'M15 3h6v6M3 9V3h6m6 18h6v-6M3 15v6h6',
  contract:'M21 9h-6V3M9 3v6H3m18 6h-6v6M9 21v-6H3',
  fit:'M9 3H4v18h5m6 0h5V3h-5M8 8h8v8H8Z',
  focus:'M9 3H3v6M3 15v6h6m6 0h6v-6m0-6V3h-6M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0Z',
  plus:'M5 12h14M12 5v14',minus:'M5 12h14',x:'M6 6l12 12M6 18 18 6',
  upload:'M12 16V3M6 9l6-6 6 6M3 15v6h18v-6',
  refresh:'M3 4v6h6m-6 0a9 9 0 1 1 1.8 8',
  link:'M6 18 18 6M8 6h10v10', check:'M4 12l5 5L20 6',
  zoom:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0ZM16 16l5 5M7 10.5h7m-3.5-3.5v7'
};
const icon = name => '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[name]+'"/></svg>';
document.querySelectorAll('[data-icon]').forEach(node => {node.outerHTML = icon(node.dataset.icon)});
const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const link = (url,label) => /^https?:\/\//i.test(url) ?
  '<a class="link" target="_blank" rel="noopener noreferrer" href="'+escapeHtml(url)+'">'+escapeHtml(label)+icon('link')+'</a>' : escapeHtml(label);
const pad = n => String(n).padStart(2,'0');
const clamp = (n,min,max) => Math.max(min,Math.min(max,n));
const shortDate = date => {
  const parsed = new Date(String(date).slice(0,10)+'T00:00:00Z');
  return isNaN(+parsed) ? 'Undated' : parsed.toLocaleDateString('en-GB',{day:'2-digit',month:'short',year:'numeric',timeZone:'UTC'});
};
const split = (a,b) => '<div class="split">'+a+b+'</div>';
const tag = (status,text) => '<span class="tag"><i class="dot '+status+'"></i>'+escapeHtml(text)+'</span>';
const empty = (symbol,title,description) => icon(symbol)+'<h2>'+escapeHtml(title)+'</h2><p>'+escapeHtml(description)+'</p>';
let timer;
function notify(message) {
  $('notice').textContent=message;
  $('notice').hidden=false;
  clearTimeout(timer);
  timer=setTimeout(()=>{$('notice').hidden=true},5500);
}

let state=null, frameId=null, detectionId=null, edits=false;
let busy=false, request=0, pollTimer, retrying=false;
let queueStatus='pending', forceEmpty=false;
let lastPhoto, lastReview, lastStrip, lastBusiness, lastBoxes, lastAddress;
const current = () => state?.frames.find(f=>f.id===frameId);
const chosen = () => current()?.detections.find(d=>d.id===detectionId);
const queue = status => state.frames.flatMap(frame => frame.detections.filter(d=>d.status===status).map(d=>({frame,d})));
const isSample = () => state.mode==='sample';
const isLive = () => state.mode==='live';
async function api(route,body) {
  const response = await fetch('/api/'+route, body===undefined ? {cache:'no-store'} : {
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)
  });
  const data=await response.json();
  if(!response.ok || data.error) throw new Error(data.error || 'Unable to complete request.');
  return data;
}
function schedule(delay=1000){
  clearTimeout(pollTimer);
  pollTimer=setTimeout(poll,delay);
}
async function poll(){
  if(busy)return;
  const ticket=++request;
  try{
    const data=await api('state');
    if(ticket!==request)return;
    retrying=false;
    apply(data);
    if(data.running)schedule();
  }catch(error){
    if(ticket!==request)return;
    console.error(error);
    if(!retrying)notify('Server unavailable. Retrying…');
    retrying=true;
    schedule(2500);
  }
}
async function change(route,body,select){
  if(busy)return;
  clearTimeout(pollTimer);
  ++request;
  busy=true;
  $('submit').disabled=true;
  const submit=$('uploadForm').querySelector('button');
  submit.disabled=true;
  try{
    const data=await api(route,body);
    apply(data,select);
    return true;
  }catch(error){
    if($('upload').open)$('upload').querySelector('.issue').textContent=error.message;
    else notify(error.message);
    schedule();
    return false;
  }finally{
    busy=false;
    $('submit').disabled=submit.disabled=false;
    if(state?.running)schedule();
    syncConfirm();
  }
}
function apply(data,selection){
  const fresh=state?.id!==data.id || state?.mode!==data.mode;
  state=data;
  if(fresh){
    frameId=detectionId=null;
    queueStatus='pending';
    forceEmpty=edits=false;
    drafts.clear();
    lastPhoto=lastReview=lastBusiness=lastStrip=lastAddress=lastBoxes=null;
    $('coordinates').value=isLive()?state.lat+', '+state.lng:'';
    $('stages').hidden=true;
    $('progress').setAttribute('aria-expanded','false');
    setMark(false);
    expand(false);
    tab('evidence');
  }
  if(selection)selection();
  if(!current()){
    frameId=(queue('pending')[0]?.frame || state.frames[0])?.id;
    detectionId=null;
  }
  if(!chosen()&&!forceEmpty) detectionId=current()?.detections.find(d=>d.status===queueStatus)?.id;
  render();
}
function locationLinks(s){
  if(s?.mode!=='live'||!Number.isFinite(s.lat)||!Number.isFinite(s.lng)||Math.abs(s.lat)>90||Math.abs(s.lng)>180)return null;
  const point=[s.lat,s.lng].join(',');
  const maps=options=>'https://www.google.com/maps/@?'+new URLSearchParams({api:'1',...options});
  return {
    point,
    street:maps({map_action:'pano',viewpoint:point}),
    satellite:maps({map_action:'map',center:point,zoom:'18',basemap:'satellite'}),
    earth:'https://earth.google.com/web/'
  };
}
let lastViews;
function views(){
  const links=locationLinks(state);
  const key=links?state.id+'|'+links.point:'';
  if(key===lastViews)return;
  lastViews=key;
  closeViews();
  $('viewsButton').hidden=!links;
  if(!links){$('viewsPanel').innerHTML='';return}
  $('viewsPanel').innerHTML='<div class="eyebrow">Orientation only</div>'+
    '<p class="note">Maps links share the crash coordinates with Google. For orientation only. Google imagery is never saved, analyzed or added to the report.</p>'+
    link(links.street,'Street View')+link(links.satellite,'Satellite')+
    '<div class="divider"><p>For 3D context, copy the coordinates, open Google Earth, paste into Search and press Enter.</p>'+
    '<code id="point">'+escapeHtml(links.point)+'</code>'+
    '<button type="button" id="copyPoint" class="plain">Copy coordinates</button>'+link(links.earth,'Google Earth')+'</div>';
  $('copyPoint').onclick=async()=>{
    try{
      await navigator.clipboard.writeText(links.point);
      notify('Coordinates copied.');
    }catch{
      getSelection().selectAllChildren($('point'));
      notify('Copy the selected coordinates.');
    }
  };
}
function render(){
  progress();
  views();
  renderPhoto();
  renderStrip();
  renderReview();
  businesses();
}
function tab(id){
  for(const button of document.querySelectorAll('[role=tab]')){
    const panel=button.getAttribute('aria-controls'), show=panel===id;
    $(panel).hidden=!show;
    button.setAttribute('aria-selected',show);
    button.tabIndex=show?0:-1;
  }
}
document.querySelectorAll('[role=tab]').forEach(button=>{
  button.onclick=()=>tab(button.getAttribute('aria-controls'));
  button.onkeydown=e=>{
    if(['ArrowLeft','ArrowRight'].includes(e.key)){
      const target=button.id==='camtab'?$('biztab'):$('camtab');
      target.click();
      target.focus();
    }
  };
});
function popover(button,id){
  $(button).onclick=()=>{
    $(id).hidden=!$(id).hidden;
    $(button).setAttribute('aria-expanded',!$(id).hidden);
  };
  function close(){
    $(id).hidden=true;
    $(button).setAttribute('aria-expanded','false');
  }
  document.addEventListener('click',e=>{
    if(!$(button).contains(e.target) && !$(id).contains(e.target))close();
  });
  document.addEventListener('keydown',e=>{if(e.key==='Escape')close()});
  return close;
}
const closeLocations=popover('presets','locations');
popover('progress','stages');
const closeViews=popover('viewsButton','viewsPanel');
for(const button of document.querySelectorAll('[data-coord]')){
  button.onclick=()=>{
    $('coordinates').value=button.dataset.coord;
    $('coordinates').setCustomValidity('');
    $('coordinates').focus();
    closeLocations();
  };
}
$('help').onclick=()=>$('guide').showModal();
document.querySelectorAll('[data-close]').forEach(button=>{button.onclick=()=>button.closest('dialog').close()});
function start(route,body){
  const go=()=>change(route,body);
  if(!state||(!edits && !queue('confirmed').length))return go();
  const dialog=$('replace');
  dialog.returnValue='no';
  dialog.onclose=()=>{if(dialog.returnValue==='yes')go()};
  dialog.showModal();
}
$('sample').onclick=()=>{$('guide').close();start('sample',{})};
$('coordinates').oninput=e=>e.target.setCustomValidity('');
$('search').onsubmit=e=>{
  e.preventDefault();
  const field=$('coordinates');
  const parts=field.value.trim().replace(/−/g,'-').split(/\s*[,;]\s*|\s+/);
  const [lat,lng]=parts.map(Number);
  if(parts.length!==2||!parts.every(s=>/^[+-]?(?:\d+\.?\d*|\.\d+)$/.test(s))||Math.abs(lat)>90||Math.abs(lng)>180){
    field.setCustomValidity('Enter latitude, longitude in decimal degrees, e.g. 40.758, -73.9855.');
    field.reportValidity();
    return;
  }
  closeLocations();
  if(state) start('run',{lat,lng});
  else change('run',{lat,lng});
};
function progress(){
  const {stages,running,messages,elapsed}=state;
  const confirmed=queue('confirmed').length;
  $('confirmed').textContent=confirmed||'';
  $('totalBiz').textContent=state.businesses.length||'';
  $('mode').innerHTML=isSample()?icon('focus')+' Sample images':isLive()?escapeHtml(state.lat+', '+state.lng):'';
  const labels={imagery:'Street imagery',detection:'Camera detection',addresses:'Postal addresses',businesses:'Business contacts'};
  const active=Object.keys(labels).filter(k=>stages[k]==='running');
  const failed=Object.values(stages).includes('failed');
  const time=Number(elapsed||0).toFixed(1)+'s';
  let caption=running?'Searching · '+time:failed?'Partial results':isLive()?'Finished · '+time:'Run details';
  if(running&&active.length===1)caption=labels[active[0]]+' · '+time;
  $('progress').innerHTML=tag(running?'running':failed?'failed':isLive()?'done':'',caption)+icon('down');
  $('stages').innerHTML='<div class="eyebrow">'+(isSample()?'Sample review':'Search progress')+'</div>'+
    Object.entries(labels).filter(([k])=>stages[k]&&(!isSample()||['imagery','detection'].includes(k))).map(([k,name])=>split(name,tag(stages[k],stages[k]))).join('')+
    '<p>'+state.frames.length+' photos · '+(state.counts?.analysed||0)+' analyzed · '+(state.counts?.automatic||0)+' automatic · '+(state.counts?.manual||0)+' manual</p><p>'+queue('pending').length+' pending · '+confirmed+' confirmed · '+queue('rejected').length+' rejected</p>'+
    '<p>'+escapeHtml(state.detector?.ready?'Detector: '+state.detector.model:'Automatic detection unavailable. Review photos manually.')+'</p>'+
    (messages||[]).map(m=>'<p>'+escapeHtml(m)+'</p>').join('')+
    (isLive()?'<p><a class="link" target="_blank" rel="noopener" href="/public-sources">Official traffic camera services'+icon('link')+'</a><br>Kept separate from case evidence.</p>':'');
  $('announcer').textContent=caption+' · '+state.frames.length+' photos · '+state.businesses.length+' businesses';
  $('report').setAttribute('aria-disabled',!isLive());
  if(isLive())$('report').href='/api/report?run_id='+encodeURIComponent(state.id);
  else $('report').removeAttribute('href');
  $('report').title=isLive()?'Open printable evidence report':'Reports are available for live searches';
  $('add').hidden=!isLive();
}

const viewport=$('viewport'), photo=$('photo');
let scale=1, x=0, y=0, drawing=false, gesture, loaded=false, fitMode=true;
const stageSize=()=>[viewport.clientWidth,viewport.clientHeight];
function fitScale(){
  const frame=current();
  const [w,h]=stageSize();
  return Math.min(w/frame.width,h/frame.height);
}
function position(){
  const f=current();
  if(!f)return;
  const [w,h]=stageSize();
  const width=f.width*scale, height=f.height*scale;
  x=width<w?(w-width)/2:clamp(x,w-width,0);
  y=height<h?(h-height)/2:clamp(y,h-height,0);
  Object.assign($('plane').style,{width:width+'px',height:height+'px',transform:'translate('+x+'px,'+y+'px)'});
  $('scale').textContent=Math.round(scale*100)+'%';
  $('out').disabled=scale<=fitScale()+.0001;
  $('in').disabled=scale>=maxZoom();
}
function maxZoom(){return Math.max(8,fitScale()*4)}
function fit(){
  if(!current()||!viewport.clientWidth)return;
  fitMode=true;
  scale=fitScale();
  position();
}
function zoom(next,cx=viewport.clientWidth/2,cy=viewport.clientHeight/2){
  if(!current()||!viewport.clientWidth)return;
  const s=clamp(next,fitScale(),maxZoom());
  x=cx-(cx-x)*s/scale;
  y=cy-(cy-y)*s/scale;
  fitMode=s===fitScale();
  scale=s;
  position();
}
function inspect(){
  if(!chosen())return;
  const [a,b,c,d]=chosen().box;
  const [w,h]=stageSize();
  scale=clamp(Math.min(w/(c-a),h/(d-b))*.32,fitScale(),maxZoom());
  fitMode=false;
  x=w/2-(a+c)*scale/2;
  y=h/2-(b+d)*scale/2;
  position();
  if(matchMedia('(max-width:850px)').matches)$('stage').scrollIntoView({block:'nearest'});
}
function expand(show){
  $('stage').classList.toggle('expanded',show);
  $('expand').innerHTML=icon(show?'contract':'expand');
  $('expand').title=show?'Exit expanded view':'Expand image';
  $('expand').setAttribute('aria-label',$('expand').title);
  document.body.style.overflow=show?'hidden':'';
}
$('expand').onclick=()=>expand(!$('stage').classList.contains('expanded'));
$('fit').onclick=fit;
$('in').onclick=()=>zoom(scale*1.5);
$('out').onclick=()=>zoom(scale/1.5);
$('scale').onclick=()=>zoom(1);
new ResizeObserver(()=>{
  if(!current()||!viewport.clientWidth)return;
  if(fitMode||scale<=fitScale())fit();else position();
  drawCrop();
}).observe(viewport);
function showBoxes(show){
  $('boxes').hidden=!show;
  $('toggleBoxes').setAttribute('aria-pressed',show);
  $('toggleBoxes').title=show?'Hide outlines':'Show outlines';
  $('toggleBoxes').setAttribute('aria-label',$('toggleBoxes').title);
  $('toggleBoxes').innerHTML=icon(show?'eye':'hidden');
}
$('toggleBoxes').onclick=()=>showBoxes($('boxes').hidden);
function setMark(enable){
  drawing=enable;
  gesture=null;
  $('mark').setAttribute('aria-pressed',enable);
  $('mark').querySelector('span').textContent=enable?'Cancel':'Mark camera';
  $('outline').hidden=true;
  $('hint').hidden=!enable;
  viewport.classList.toggle('drawing',enable);
}
$('mark').onclick=()=>setMark(!drawing);
document.addEventListener('keydown',e=>{
  if(e.key!=='Escape')return;
  if(drawing)setMark(false);else expand(false);
});
viewport.onkeydown=e=>{
  if(!current())return;
  if(e.key==='='||e.key==='+')zoom(scale*1.5);
  else if(e.key==='-')zoom(scale/1.5);
  else if(e.key==='0')fit();
  else if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){
    x+=e.key==='ArrowLeft'?50:e.key==='ArrowRight'?-50:0;
    y+=e.key==='ArrowUp'?50:e.key==='ArrowDown'?-50:0;
    position();
  }else return;
  e.preventDefault();
};
function pointer(e){
  const r=viewport.getBoundingClientRect();
  return [e.clientX-r.left,e.clientY-r.top];
}
function pixel(e){
  const [u,v]=pointer(e);
  const {width,height}=current();
  return [clamp(Math.round((u-x)/scale),0,width),clamp(Math.round((v-y)/scale),0,height)];
}
viewport.addEventListener('wheel',e=>{
  if(!current()||gesture||!loaded)return;
  if(e.ctrlKey||e.metaKey)return;
  e.preventDefault();
  zoom(scale*Math.exp(-clamp(e.deltaY,-160,160)*.003),...pointer(e));
},{passive:false});
viewport.ondblclick=e=>{
  if(drawing||e.target.closest('button'))return;
  if(fitMode)zoom(scale*2.6,...pointer(e));else fit();
};
function boxStyle([a,b,c,d]){
  const f=current();
  return 'left:'+a*100/f.width+'%;top:'+b*100/f.height+'%;width:'+(c-a)*100/f.width+'%;height:'+(d-b)*100/f.height+'%;';
}
viewport.onpointerdown=e=>{
  if(!loaded||e.button!==0||gesture||(!drawing&&e.target.closest('button')))return;
  e.preventDefault();
  viewport.setPointerCapture(e.pointerId);
  gesture={id:e.pointerId,x,y,u:e.clientX,v:e.clientY,start:pixel(e)};
};
function dragBox(e){
  const [a,b]=gesture.start,[c,d]=pixel(e);
  return [Math.min(a,c),Math.min(b,d),Math.max(a,c),Math.max(b,d)];
}
viewport.onpointermove=e=>{
  if(gesture?.id!==e.pointerId)return;
  if(!drawing){
    x=gesture.x+e.clientX-gesture.u;
    y=gesture.y+e.clientY-gesture.v;
    position();
  }else{
    $('outline').hidden=false;
    $('outline').style.cssText=boxStyle(dragBox(e));
  }
};
viewport.onpointercancel=()=>{gesture=null;$('outline').hidden=true};
viewport.onpointerup=async e=>{
  if(gesture?.id!==e.pointerId)return;
  if(!drawing){gesture=null;return}
  const box=dragBox(e);
  gesture=null;
  $('outline').hidden=true;
  if(box[2]-box[0]<4||box[3]-box[1]<4){
    notify('Drag a larger box around the camera.');
    return;
  }
  setMark(false);
  const id=frameId;
  const prev=current().detections.map(d=>d.id);
  const ok=await change('mark',{frame_id:id,run_id:state.id,box},()=>{
    frameId=id;
    showBoxes(true);
    detectionId=current()?.detections.find(d=>!prev.includes(d.id))?.id;
    queueStatus='pending';
    forceEmpty=false;
    edits=true;
  });
  if(ok){expand(false);notify('Manual selection added for review.')}
};
function renderPhoto(){
  const f=current();
  $('plane').hidden=$('overlay').hidden=!f;
  $('emptyPhoto').hidden=!!f;
  if(!f){
    $('meta').textContent='';
    const searching=state.running && ['pending','running'].includes(state.stages.imagery);
    $('emptyPhoto').innerHTML=!isLive()?empty('locate','Find the footage','Enter US coordinates above or choose a test location to search within 100 m.'):
      searching?empty('focus','Looking for street imagery','Business contacts appear separately as they arrive.'):
      empty('camera','Insufficient imagery','No usable public views were returned. Add a permitted photo to review this location.');
    return;
  }
  const key=state.id+'|'+f.id+'|'+f.url;
  if(key!==lastPhoto){
    lastPhoto=key;
    showBoxes(true);
    loaded=false;
    setMark(false);
    $('mark').disabled=true;
    photo.alt=f.description||'Public street-level photograph';
    photo.onload=()=>{
      if(lastPhoto!==key)return;
      loaded=true;
      $('mark').disabled=false;
      drawCrop();
      syncConfirm();
    };
    photo.onerror=()=>{
      if(lastPhoto!==key)return;
      loaded=false;
      $('emptyPhoto').hidden=false;
      $('emptyPhoto').innerHTML=empty('camera','Image unavailable','Choose another frame or run a new search.');
      syncConfirm();
    };
    photo.src=f.url;
    fit();
  }
  $('meta').innerHTML=[
      link(f.source_url,f.source||'Photo source'),escapeHtml(f.credit),link(f.license_url,f.license),
      escapeHtml(f.modification),escapeHtml(shortDate(f.date)),
      '<b>'+f.width+' × '+f.height+'</b>',f.analysed?'Analyzed':state.running?'Analysis pending':'Manual review'
    ].filter(Boolean).join('<span aria-hidden="true">·</span>');
  $('toggleBoxes').disabled=!f.detections.length;
  $('position').textContent='FRAME '+pad(state.frames.indexOf(f)+1)+' / '+pad(state.frames.length);
  const signature=JSON.stringify([f.id,f.detections,detectionId]);
  if(signature===lastBoxes)return;
  lastBoxes=signature;
  $('boxes').innerHTML=f.detections.map((d,i)=>{
    if(d.status==='rejected'&&d.id!==detectionId)return '';
    const active=d.id===detectionId;
    return '<button class="box '+(d.box[1]*fitScale()<33?'below':'')+'" data-status="'+d.status+'" data-index="'+i+'" aria-label="Review camera '+(i+1)+'" aria-pressed="'+active+'" style="'+boxStyle(d.box)+'"><span>'+pad(i+1)+'</span></button>';
  }).join('');
}
$('boxes').onclick=e=>{
  const button=e.target.closest('button');
  if(!button)return;
  const d=current().detections[Number(button.dataset.index)];
  select(current(),d);
};
function renderStrip(){
  const signature=JSON.stringify([frameId,state.frames.map(f=>[f.id,f.detections.map(d=>d.status)])]);
  if(lastStrip===signature)return;
  lastStrip=signature;
  $('strip').innerHTML=state.frames.map((f,i)=>{
    const pending=f.detections.some(d=>d.status==='pending'), confirmed=f.detections.some(d=>d.status==='confirmed');
    return '<button class="frame" aria-pressed="'+(f.id===frameId)+'" data-index="'+i+'" aria-label="Frame '+(i+1)+', '+shortDate(f.date)+'" title="'+escapeHtml(f.description||shortDate(f.date))+'"><img src="'+escapeHtml(f.thumbnail||f.url)+'" alt=""><b>'+pad(i+1)+'</b>'+
      (pending||confirmed?'<i class="dot '+(pending?'pending':'confirmed')+'"></i>':'')+'<small>'+shortDate(f.date)+'</small></button>';
  }).join('');
  const active=$('strip').querySelector('[aria-pressed=true]');
  if(active){
    const strip=$('strip').getBoundingClientRect(),rect=active.getBoundingClientRect();
    if(rect.right>strip.right)$('strip').scrollLeft+=rect.right-strip.right+3;
    if(rect.left<strip.left)$('strip').scrollLeft+=rect.left-strip.left-3;
  }
}
$('strip').onclick=e=>{
  const button=e.target.closest('.frame');
  if(!button)return;
  const f=state.frames[Number(button.dataset.index)];
  select(f,f.detections.find(d=>d.status==='pending')||f.detections.find(d=>d.status===queueStatus)||f.detections[0]);
};
function drawCrop(){
  if(!loaded||!chosen()||!$('crop'))return;
  const canvas=$('crop'),rect=canvas.getBoundingClientRect();
  if(!rect.width||!rect.height)return;
  const [a,b,c,d]=chosen().box;
  const factor=Math.max((c-a)*1.6/rect.width,(d-b)*1.6/rect.height);
  const f=current();
  const w=Math.min(f.width,rect.width*factor),h=Math.min(f.height,rect.height*factor);
  const left=clamp((a+c-w)/2,0,f.width-w),top=clamp((b+d-h)/2,0,f.height-h);
  canvas.width=Math.round(rect.width*devicePixelRatio);
  canvas.height=Math.round(rect.height*devicePixelRatio);
  const ctx=canvas.getContext('2d');
  const ratio=Math.min(canvas.width/w,canvas.height/h);
  ctx.drawImage(photo,left,top,w,h,(canvas.width-w*ratio)/2,(canvas.height-h*ratio)/2,w*ratio,h*ratio);
}

const drafts=new Map();
const draftKey=()=>JSON.stringify([state.id,frameId,detectionId]);
function select(f,d){
  setMark(false);
  if(d)queueStatus=d.status;
  frameId=f?.id;
  detectionId=d?.id;
  forceEmpty=false;
  render();
}
function goTo(row){
  if(row)select(row.frame,row.d);
  else{
    forceEmpty=true;
    detectionId=null;
    render();
  }
}
function step(offset){
  const list=queue(queueStatus);
  const i=list.findIndex(row=>row.frame===current()&&row.d===chosen());
  goTo(list[i<0?(offset>0?0:list.length-1):(i+offset+list.length)%list.length]);
}
$('prev').onclick=()=>step(-1);
$('next').onclick=()=>step(1);
$('filter').onchange=e=>{
  queueStatus=e.target.value;
  goTo(queue(queueStatus)[0]);
};
function reviewPlaceholder(){
  const f=current();
  const active=state.running && ['running','pending'].includes(state.stages.detection);
  const rows=queue(queueStatus);
  let title='No '+queueStatus+' candidates', message='Use the status menu to review other decisions.';
  if(!f){
    title=isLive()?'Waiting for a photo':'Start a search';
    message=isLive()?'Camera suggestions appear here. You can also mark a camera on a public photo.':'Enter the crash coordinates or load sample images to practice review.';
  }else if(rows.length){
    title='No selection in this frame';
    message=f.description||'Select another frame to continue reviewing.';
  }else if(queueStatus==='pending'){
    title=active?'Checking for cameras':'No pending candidates';
    message=f.description||'Inspect each photo and mark any visible camera the detector missed.';
  }
  $('review').innerHTML='<div class="standby">'+empty(active?'focus':'camera',title,message)+
    (rows.length?'<button id="resume" class="plain">Review '+queueStatus+icon('right')+'</button>':'')+
    (queueStatus!=='pending'?'<button id="back" class="plain">Back to pending</button>':'')+
    (f&&queueStatus==='pending'&&!rows.length?'<p>Missing detections do not rule out cameras.</p>':'')+
    (!isLive()&&!f?'<button id="try" class="dark">View sample images</button>':'')+'</div>';
  if($('resume'))$('resume').onclick=()=>goTo(rows[0]);
  if($('try'))$('try').onclick=()=>start('sample',{});
  if($('back'))$('back').onclick=()=>{queueStatus='pending';goTo(queue('pending')[0])};
}
function syncConfirm(){
  if($('confirm'))$('confirm').disabled=!loaded||!$('seen').checked||busy;
}
function addressOptions(rows){
  if(!$('addresses'))return;
  const valid=rows.filter(row=>row.complete);
  $('addresses').replaceChildren(...valid.map(row=>{
    const option=document.createElement('option');
    option.value=row.address;
    option.label=row.source||'Public record';
    return option;
  }));
  const top=valid.slice(0,5);
  const brief=source=>String(source||'Public record').replace('US DOT National Address Database','US DOT NAD');
  $('candidates').innerHTML=top.map((row,i)=>'<button type="button" class="cand" data-i="'+i+'" aria-pressed="false" title="'+escapeHtml(row.address+' · '+(row.source||'Public record'))+'"><span>'+escapeHtml(row.address)+'</span><small>'+
    (Number.isFinite(row.distance)?Math.round(row.distance)+' m · ':'')+escapeHtml(brief(row.source))+'</small></button>').join('')+
    (top.length?'<p>Distances are from the crash site.'+(valid.length>top.length?' '+(valid.length-top.length)+' more records: type in the field to search them.':'')+'</p>':'');
  $('candidates').onclick=e=>{
    const button=e.target.closest('.cand');
    if(!button)return;
    $('address').value=top[Number(button.dataset.i)].address;
    $('address').dispatchEvent(new Event('input',{bubbles:true}));
    $('proof').focus();
  };
  const osm=valid.some(row=>/OpenStreetMap/i.test(row.source))?'<br>'+link('https://www.openstreetmap.org/copyright','© OpenStreetMap contributors · ODbL'):'';
  const update=()=>{
    const value=$('address').value.trim().toLowerCase();
    const row=valid.find(item=>item.address.toLowerCase()===value);
    let hint='Enter a verified US postal address including city, state and ZIP.';
    if(valid.length) hint=valid.length+' nearby records. Verify the building before selecting.';
    else if(state.running && ['pending','running'].includes(state.stages.addresses))hint='Searching public address records…';
    $('sources').innerHTML=(row?link(row.source_url,row.source||'Address record')+(
      Number.isFinite(row.distance)?' · '+Math.round(row.distance)+' m from crash':''):hint)+osm;
    for(const button of $('candidates').querySelectorAll('.cand'))
      button.setAttribute('aria-pressed',top[Number(button.dataset.i)].address.toLowerCase()===value);
  };
  $('address').oninput=update;
  update();
}
function loadAddresses(){
  if(!$('address'))return;
  const key=JSON.stringify([draftKey(),state.addresses.length,state.stages.addresses]);
  if(key===lastAddress)return;
  lastAddress=key;
  addressOptions(state.addresses);
  if(!state.addresses.length&&state.stages.addresses!=='done')return;
  api('addresses?frame_id='+encodeURIComponent(frameId)).then(data=>{
    if(key!==lastAddress||!$('address')||!data.addresses?.length)return;
    const used=new Set(data.addresses.map(row=>row.address));
    addressOptions([...data.addresses,...state.addresses.filter(row=>!used.has(row.address))]);
  }).catch(()=>{}); // Unranked public records are already available.
}
function renderReview(){
  const d=chosen(),f=current(),rows=queue(queueStatus);
  const index=rows.findIndex(row=>row.frame===f&&row.d===d);
  for(const option of $('filter').options){
    const status=option.value;
    option.textContent=status[0].toUpperCase()+status.slice(1)+' ('+queue(status).length+')';
  }
  $('filter').value=queueStatus;
  $('step').textContent=(index>=0?index+1:'–')+' / '+rows.length;
  $('next').disabled=$('prev').disabled=rows.length<1||rows.length===1&&index>=0;
  const key=JSON.stringify([state.id,frameId,d,queueStatus,!d&&[state.running,rows.length,state.stages.detection]]);
  if(key===lastReview){loadAddresses();return}
  lastReview=key;
  lastAddress=null;
  $('review').scrollTop=0;
  if(!d){reviewPlaceholder();return}
  const title=d.label||'Camera candidate';
  const manual=/manual|reviewer/i.test([d.model,d.label].join(' '));
  const label=manual?'Manual selection':title[0].toUpperCase()+title.slice(1);
  const score=!manual&&Number.isFinite(d.score)?Math.round(d.score*100)+'% score':'';
  const item=pad(f.detections.indexOf(d)+1);
  const [a,b,c,h]=d.box;
  let body=split('<h3><span class="index">'+item+'</span>'+escapeHtml(label)+'</h3>','<span class="micro">'+score+'</span>')+
    '<button class="detail" id="detail" title="Zoom to selection"><canvas id="crop" aria-label="Crop of selected camera candidate"></canvas><span>'+icon('zoom')+'Inspect</span></button>'+
    split('<p class="small">'+escapeHtml(manual?'Manually marked':d.model||'Camera suggestion')+'</p>','<span class="micro">'+(c-a)+' × '+(h-b)+' PX</span>');
  if(isSample()){
    const parts=(f.description||'').match(/^(.+?)\.\s(.+)$/);
    body+='<div class="divider"><p class="lead">'+escapeHtml(parts?parts[1]:'Sample photo')+'</p><p>'+escapeHtml(parts?parts[2]:f.description)+'</p></div>'+
      '<p class="note"><strong>Practice review</strong>Sample images cannot enter a report. Search a crash location to verify a premises.</p>';
  }
  if(d.status!=='pending'){
    if(d.status==='confirmed'){
      body+='<div class="divider">'+tag('confirmed','Confirmed by reviewer')+
        '<p class="lead">'+escapeHtml(d.address)+'</p><p>'+escapeHtml(d.proof)+'</p><p>'+link(d.address_url,d.address_source||'Reviewer')+
        (/OpenStreetMap/i.test(d.address_source)?' · '+link('https://www.openstreetmap.org/copyright','ODbL'):'')+'</p></div>';
    }else body+='<div class="divider">'+tag('rejected','Rejected by reviewer')+'</div>';
    body+='<div class="decisions"><button class="plain" id="reopen">'+icon('refresh')+'Reopen for review</button></div>';
  }else if(isSample()){
    body+='<div class="decisions"><button id="reject" class="plain">'+icon('x')+'Reject</button><button id="skip" class="dark">Next candidate'+icon('right')+'</button></div>';
  }else{
    const draft=drafts.get(draftKey())||d;
    body+='<form id="decision" class="divider"><h3>Verify the premises</h3>'+
      '<label>Postal address<input id="address" maxlength="220" autocomplete="off" list="addresses" required placeholder="Number, street, city, state ZIP" value="'+escapeHtml(draft.address)+'"></label>'+
      '<datalist id="addresses"></datalist><p id="sources"></p><div id="candidates" role="group" aria-label="Nearby address records, nearest to this photo first"></div>'+
      '<label>How does the building match?<textarea id="proof" required minlength="5" maxlength="500" rows="2" placeholder="Describe the visible number, sign or other matching feature.">'+escapeHtml(draft.proof)+'</textarea></label>'+
      '<label class="check"><input type="checkbox" id="seen" required>I can see the camera and verify this address.</label>'+
      '<div class="decisions"><button type="button" id="reject" class="plain" title="Reject (R)">'+icon('x')+'Reject</button><button class="primary" id="confirm" disabled>'+icon('check')+'Confirm</button></div></form>';
  }
  $('review').innerHTML=body;
  $('detail').onclick=inspect;
  drawCrop();
  if($('decision')){
    loadAddresses();
    $('decision').oninput=()=>{
      drafts.set(draftKey(),{address:$('address').value,proof:$('proof').value});
      edits=true;
      syncConfirm();
    };
    $('decision').onsubmit=e=>{e.preventDefault();if(loaded&&$('seen').checked)decide('confirmed')};
  }
  if($('reject'))$('reject').onclick=()=>decide('rejected');
  if($('reopen'))$('reopen').onclick=()=>decide('pending');
  if($('skip')){
    $('skip').disabled=rows.length<2;
    $('skip').onclick=()=>step(1);
  }
}
async function decide(status){
  if(busy||!chosen())return;
  const f=current(), d=chosen(), key=draftKey();
  const index=queue(queueStatus).findIndex(row=>row.frame===f&&row.d===d);
  const address=status==='confirmed'?$('address').value.trim():'';
  const proof=status==='confirmed'?$('proof').value.trim():'';
  if(status==='confirmed'&&(!address||!proof)){notify('Enter a postal address and a building match.');return}
  const ok=await change('review',{run_id:state.id,frame_id:f.id,detection_id:d.id,status,address,proof},()=>{
    edits=true;
    if(status==='pending'||status==='confirmed')drafts.set(key,{address:address||d.address,proof:proof||d.proof});
    queueStatus='pending';
    forceEmpty=false;
    if(status==='pending'){frameId=f.id;detectionId=d.id;return}
    const rows=queue('pending');
    const next=rows[Math.max(0,index)]||rows[0];
    frameId=next?.frame.id||f.id;
    detectionId=next?.d.id;
    if(next?.frame.id===f.id)fit();
  });
  if(ok)notify(status==='pending'?'Candidate reopened.':status==='confirmed'?'Evidence confirmed. Open Report to review it.':'Candidate rejected. Reopen it under Rejected.');
}
function businessRow(row){
  let contact=row.website?link(row.website,'Website'):escapeHtml(row.email||'');
  if(row.email&&row.website)contact+='<br>'+escapeHtml(row.email);
  const credits=(row.attributions||[]).map(a=>link(a.providerUri,a.provider||'Provider')).join(' · ');
  return '<article class="business"><div><b>'+escapeHtml(row.name)+'</b>'+
    (row.status==='CLOSED_TEMPORARILY'?'<p class="issue">Temporarily closed</p>':'')+
    (credits?'<p>'+credits+'</p>':'')+'</div>'+
    '<div>'+(escapeHtml(row.address)||'<p>Address unavailable</p>')+'</div>'+
    '<div>'+(escapeHtml(row.phone)||'<p>Phone unavailable</p>')+'</div>'+
    '<div>'+(contact||'<p>No website or email</p>')+'</div>'+
    (row.source_url?link(row.source_url,'Source'):'')+'</article>';
}
function businesses(){
  const rows=state.businesses;
  const key=JSON.stringify([state.id,rows,state.stages.businesses]);
  if(lastBusiness===key)return;
  lastBusiness=key;
  $('attribution').hidden=!isLive();
  const complete=rows.filter(r=>r.complete), incomplete=rows.filter(r=>!r.complete);
  $('bizSummary').textContent=isLive()?complete.length+' of '+rows.length+' have all contact fields. Verify the branch before using these details.':'Search a US crash site to load business contacts within 100 m.';
  if(!rows.length){
    const active=state.running&&['pending','running'].includes(state.stages.businesses);
    const failed=state.stages.businesses==='failed';
    const title=!isLive()?'Run a location search':active?'Searching nearby businesses':failed?'Business search unavailable':'No businesses returned';
    const message=!isLive()?'Use the arrow in the search box to choose a test location.':active?'Review photos while contacts load.':failed?'See run details for the source error.':'The search returned no eligible businesses in this area.';
    $('rows').innerHTML='<div class="standby">'+empty('shop',title,message)+'</div>';
    return;
  }
  const group=(title,list)=>list.length?'<h3 class="bizGroup">'+title+' · '+list.length+'</h3>'+list.map(businessRow).join(''):'';
  $('rows').innerHTML=group('All contact fields present',complete)+group('Missing or incomplete fields',incomplete);
}
document.addEventListener('keydown',e=>{
  if(!state||e.defaultPrevented||e.metaKey||e.ctrlKey||e.altKey||$('evidence').hidden)return;
  if(document.querySelector('dialog[open]')||e.target.closest?.('input,textarea,select'))return;
  const key=e.key.toLowerCase();
  if((key==='n'||key==='j')&&queue(queueStatus).length)step(1);
  else if((key==='p'||key==='k')&&queue(queueStatus).length)step(-1);
  else if(key==='i'&&chosen())inspect();
  else if(key==='f'&&current())fit();
  else if(key==='m'&&loaded)setMark(!drawing);
  else if(key==='a'&&$('address'))$('address').focus();
  else if(key==='r'&&chosen()?.status==='pending'&&$('reject'))decide('rejected');
  else return;
  e.preventDefault();
});
$('add').onclick=()=>{
  $('uploadForm').reset();
  $('upload').querySelector('.issue').textContent='';
  $('upload').showModal();
};
$('uploadForm').onsubmit=async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const {image,source_url,credit,license,date}=Object.fromEntries(new FormData(form));
  const run_id=state.id;
  const issue=$('upload').querySelector('.issue');
  if(!['image/jpeg','image/png'].includes(image.type)||!image.size||image.size>10*1024*1024){
    issue.textContent='Choose a JPEG or PNG up to 10 MB.';return;
  }
  if(!/^https?:\/\//i.test(source_url)||!credit.trim()||!license.trim()){
    issue.textContent='Provide a public web page, contributor and license.';return;
  }
  issue.textContent='Reading photo…';
  const reader=new FileReader();
  reader.onerror=()=>{issue.textContent='Unable to read this file.'};
  reader.onload=async()=>{
    if(!$('upload').open||run_id!==state.id)return;
    issue.textContent='Adding photo…';
    const ids=new Set(state.frames.map(f=>f.id));
    const success=await change('upload',{run_id,image:reader.result,source_url,credit,license,date},()=>{
      frameId=state.frames.find(f=>!ids.has(f.id))?.id;
      detectionId=null;
      queueStatus='pending';
      forceEmpty=false;
      edits=true;
    });
    if(success){$('upload').close();notify('Photo added for review.')}
  };
  reader.readAsDataURL(image);
};
poll();
