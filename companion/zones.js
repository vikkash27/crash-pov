'use strict';

const $ = id => document.getElementById(id);
const directions = ['N','NE','E','SE','S','SW','W','NW'];
const labels = {photos:'Photos',addresses:'Addresses',shops:'Shops'};
const statusText = {ready:'Ready', loading:'Loading', empty:'No results', partial:'Partial', unavailable:'Unavailable', unknown:'Unknown'};
const ATTRIBUTION_URL='https://www.openstreetmap.org/copyright';
const LICENSE_URL='https://opendatacommons.org/licenses/odbl/1-0/';
$('attribution').href=ATTRIBUTION_URL;
$('license').href=LICENSE_URL;
const EARTH='https://earth.google.com/web/';
const unavailable = status => status==='unknown'||status==='unavailable';
let data, layer='photos', selected=-1, serial=0, timer, messageTimer, activeRequest;
function notice(text) {
  clearTimeout(messageTimer);
  $('notice').textContent=text;
  $('notice').hidden=false;
  messageTimer=setTimeout(()=>{$('notice').hidden=true},4500);
}
function element(tag,text) {
  const node=document.createElement(tag);
  node.textContent=text;
  return node;
}
function external(title,url,hint) {
  if(typeof url!=='string'||!url.startsWith('https://'))return element('span',title);
  const a=element('a',title+' ↗');
  a.href=url;
  a.rel='noopener noreferrer';
  a.target='_blank';
  if(hint)a.title=hint;
  return a;
}
function statusLabel(key){
  if(data.status[key]==='unknown'&&key==='shops')return data.example?'No data':'Not searched';
  return statusText[data.status[key]]||'Unknown';
}
function known(key){
  return !unavailable(data.status[key==='analysed'?'photos':key]);
}
function total(key){
  return data.sectors.reduce((sum,row)=>sum+row[key],0);
}
function dateLabel(value){
  if(!value)return '—';
  const day=new Date(value+'T00:00:00Z');
  if(!Number.isFinite(day.valueOf()))return '—';
  return day.toLocaleDateString('en-GB',{month:'short',year:'numeric',day:'2-digit',timeZone:'UTC'});
}
function point(r,angle){
  const a=angle*Math.PI/180;
  return [(210+r*Math.sin(a)).toFixed(2),(210-r*Math.cos(a)).toFixed(2)].join(' ');
}
function sector(i){
  const a=i*45-21.45, b=i*45+21.45;
  return 'M'+point(169,a)+' A169 169 0 0 1 '+point(169,b)+' L'+point(91,b)+' A91 91 0 0 0 '+point(91,a)+'Z';
}
function textAt(location,text,style=''){
  const [x,y]=location.split(' ');
  return '<text x="'+x+'" y="'+y+'" class="'+style+'">'+text+'</text>';
}
function diagram(preview=false){
  const ok=!preview&&known(layer);
  const peak=ok?Math.max(...data.sectors.map(s=>s[layer])):0;
  const found=ok?data.sectors.filter(s=>s[layer]>0).length:0;
  const title=preview?'100 m radius':labels[layer]+' by sector. '+(ok?found+' of 8 sectors contain records.':statusLabel(layer))+ ' Counts are listed in the table.';
  let svg='<svg role="img" viewBox="0 0 420 420" xmlns="http://www.w3.org/2000/svg"><title>'+title+'</title>'+
    '<defs><pattern id="hatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(38)"><rect width="7" height="7" fill="#fff0e5"/><path d="M0 0V7" stroke="#f3986c" stroke-width="1.6"/></pattern></defs>'+
    '<circle cx="210" cy="210" r="176" fill="none" stroke="#d3d7ce" stroke-dasharray="1 3"/>'+
    '<circle cx="210" cy="210" r="83" fill="none" stroke="#d3d7ce"/>';
  for(let i=0;i<8;i++){
    const value=ok?data.sectors[i][layer]:0;
    const scale=value?Math.ceil(Math.sqrt(value/peak)*4):0;
    const shade=['url(#hatch)','#c9e5d6','#8ec6ae','#307c5f','#14583f'][scale];
    const fill=preview?'#e5e6dc':!ok?'#e3e6df':shade;
    svg+='<path class="'+(preview?'ghost':'wedge')+'" data-index="'+i+'" d="'+sector(i)+'" fill="'+fill+'"/>';
    svg+=textAt(point(196,i*45),directions[i]);
    if(!preview)svg+=textAt(point(130,i*45),ok?value:'–','count'+(scale>=3?' light':''));
  }
  if(preview){
    svg+='<path d="M210 210L340 94" stroke="#db511b" stroke-width="2" stroke-dasharray="5,5"/><circle cx="210" cy="210" r="16" fill="none" stroke="#ff692f"/><circle cx="210" cy="210" r="6" fill="#ff692f"/>'+textAt('210 253','100 m radius','caption');
  }else{
    svg+='<circle cx="210" cy="156" r="4" fill="#ff692f"/>'+
      textAt('210 196',ok?found+' / 8':'—','sum')+
      textAt('210 233',ok?'sectors with':labels[layer],'caption')+
      textAt('210 252',ok?labels[layer].toLowerCase():statusLabel(layer),'caption');
  }
  return svg+'</svg>';
}
function cell(row,key){
  const value=row[key], ok=known(key);
  const style=!ok?'blank':value===0&&layer===key?'zero':layer===key?'selected':'';
  return '<td class="'+style+'">'+(ok?value:'—')+'</td>';
}
function cells(row){
  return cell(row,'photos')+cell(row,'analysed')+'<td>'+dateLabel(row.newest)+'</td>'+cell(row,'addresses')+cell(row,'shops');
}
function table(){
  $('sectors').innerHTML=data.sectors.map((row,i)=>
    '<tr data-index="'+i+'"><th scope="row"><button type="button" aria-label="Inspect sector '+directions[i]+'">'+directions[i]+'</button></th>'+cells(row)+'</tr>'
  ).join('');
  const newest=data.sectors.map(s=>s.newest||'').sort().pop();
  $('totals').innerHTML='<tr><th scope="row">Total</th>'+cells({
    photos:total('photos'),analysed:total('analysed'),addresses:total('addresses'),shops:total('shops'),newest
  })+'</tr>';
  $('statuses').replaceChildren(...Object.keys(labels).map(key=>{
    const text=element('span',labels[key]+' · '+statusLabel(key));
    const dot=document.createElement('i');
    dot.className=data.status[key];
    text.prepend(dot);
    return text;
  }));
}
function insight(){
  const empty=directions.filter((d,i)=>data.sectors[i][layer]===0);
  const noun={photos:'photo points',addresses:'complete addresses',shops:'shop points'}[layer];
  let line;
  if(!known(layer)){
    line=labels[layer]+' · '+statusLabel(layer);
  }else if(selected>=0){
    const r=data.sectors[selected];
    line=directions[selected]+' · '+r[layer]+' '+(r[layer]===1?(layer==='addresses'?'complete address':noun.slice(0,-1)):noun);
    if(layer==='photos'&&r.photos)line+=' · '+r.analysed+' analyzed';
  }else{
    line=empty.length===0?'All eight sectors have '+noun+'.':
      empty.length===8?'No '+noun+' placed in any sector.':'No '+noun+' in '+empty.join(', ')+'.';
  }
  $('gap').replaceChildren(element('b',line));
  const notes=[];
  if(data.status[layer]==='loading')notes.push('More records may arrive.');
  if(layer==='shops'&&!known(layer))notes.push(data.example?'This snapshot has no shop results.':'Use the independent search below to request points.');
  if(layer==='addresses')notes.push('Only records with complete postal fields count.');
  const missing=Object.keys(labels).filter(key=>data.unplaced[key]>0);
  if(missing.length)notes.push('Excluded from totals · '+missing.map(k=>labels[k]+' '+data.unplaced[k]).join(', ')+'. Points may be missing, at the center or outside the radius.');
  else if(data.status[layer]==='partial')notes.push('Some sources may be unavailable.');
  else if(layer==='photos'&&known(layer))notes.push('Dates refer to photo capture. Analyzed counts detector runs on photos.');
  if(notes.length)$('gap').append(element('p',notes.join(' ')));
}
function highlight(index){
  for(const node of document.querySelectorAll('#dashboard [data-index]')){
    node.classList.toggle('active',Number(node.dataset.index)===index);
    const b=node.querySelector('button');
    if(b)b.setAttribute('aria-pressed',Number(node.dataset.index)===selected);
  }
}
function draw(){
  const focus=document.activeElement.closest('#sectors [data-index]')?.dataset.index;
  for(const btn of $('layers').querySelectorAll('button'))btn.setAttribute('aria-pressed',btn.dataset.layer===layer);
  $('chart').innerHTML=diagram();
  $('legend').innerHTML=known(layer)?
    '<span><i class="swatch found"></i>Darker = more records</span><span><i class="swatch missing"></i>Zero placed</span>':
    '<span><i class="swatch"></i>'+labels[layer]+' · '+statusLabel(layer)+'</span>';
  table();
  highlight(selected);
  insight();
  if(focus!==undefined)$('sectors').querySelectorAll('button')[Number(focus)]?.focus({preventScroll:true});
}
for(const node of [$('chart'),$('sectors')]){
  node.addEventListener('click',e=>{
    const hit=e.target.closest('[data-index]');
    if(!hit)return;
    const index=Number(hit.dataset.index);
    selected=selected===index?-1:index;
    highlight(selected);
    insight();
  });
  node.addEventListener('pointerover',e=>{
    const hit=e.target.closest('[data-index]');
    if(hit)highlight(Number(hit.dataset.index));
  });
  node.addEventListener('pointerleave',()=>highlight(selected));
}
$('layers').addEventListener('click',e=>{
  const key=e.target.dataset.layer;
  if(!key||!data)return;
  selected=-1;
  layer=key;
  draw();
});
function renderContext(){
  const live=!data.example;
  $('context').textContent=live?(data.running?'Live case · Updating':'Live case'):'Practice · Los Angeles';
  $('point').textContent=live?data.point:'';
  $('copy').hidden=!live||!data.point;
  $('refresh').querySelector('span').textContent=live?'Refresh':'Return to live case';
  $('tools').hidden=$('sources').hidden=!live;
  $('radius').textContent=data.radius_m+' m radius';
  $('links').replaceChildren();
  $('shopList').replaceChildren();
  $('results').hidden=true;
  if(!live)return;
  for(const item of data.links||[])$('links').append(external(item.title,item.url,item.description));
  $('links').append(external('Google Earth',EARTH,'Paste the coordinates into Search.'));
  const rows=Array.isArray(data.shops)?data.shops:[];
  if(!rows.length)return;
  $('results').hidden=false;
  $('results').querySelector('summary').textContent='View '+rows.length+' independent business records';
  for(const row of rows){
    const li=document.createElement('li');
    const dist=Number.isFinite(row.distance)?Math.round(row.distance)+' m':'—';
    li.append(external(row.name,row.source_url),element('p',row.address||'Address unavailable'),element('span',dist));
    if(row.searchable) addProviderCheck(li,row);
    $('shopList').append(li);
  }
}
function blank(text,busy=false){
  window.renderOrientation('',null,'');
  data=null;
  $('dashboard').hidden=true;
  $('intro').hidden=false;
  $('start').hidden=busy;
  $('introText').textContent=text;
  $('preview').innerHTML=diagram(true);
  $('point').textContent='';
  for(const key of ['chart','links','sectors','totals','shopList','gap','statuses'])$(key).replaceChildren();
}
function render(next){
  if(!next.available){
    blank('Start a search in Review, then check the live case here. Or explore a Los Angeles practice search to see which directions have public photos, addresses and shops.');
    return;
  }
  if(!Array.isArray(next.sectors)||next.sectors.length!==8||!next.status||!next.unplaced)throw Error('Invalid response.');
  const changed=!data||next.id!==data.id||Boolean(next.example)!==Boolean(data.example);
  if(changed){
    window.renderOrientation('',null,'');
    loadAgencies(next);
    $('streetresult').replaceChildren();
    $('mapillaryresult').replaceChildren();
    $('mapillarycheck').hidden = !next.mapillary_enabled;
    selected=-1;
    layer='photos';
    $('results').open=false;
  }
  data=next;
  $('preview').replaceChildren();
  $('intro').hidden=true;
  $('dashboard').hidden=false;
  renderContext();
  draw();
}
function setBusy(route){
  $('shops').disabled=route==='shops';
  $('shops').textContent=route==='shops'?'Searching via Esri…':knownShopResults()?'Refresh shops via Esri':'Search shops via Esri';
  $('retry').disabled=$('example').disabled=route==='example';
}
function knownShopResults(){
  return data&&['ready','partial','empty'].includes(data.status.shops);
}
async function load(route='zones'){
  if(route==='shops'&&(!data?.available||data.example||!data.id||$('shops').disabled))return;
  clearTimeout(timer);
  const ticket=++serial;
  const id=data?.id;
  activeRequest?.abort();
  const controller=activeRequest=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),route==='shops'?19000:9000);
  setBusy(route);
  try{
    const options={signal:controller.signal,cache:'no-store'};
    if(route==='shops')Object.assign(options,{
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({run_id:id})
    });
    const response=await fetch('/api/'+route,options);
    const result=await response.json();
    if(ticket!==serial)return;
    if(!response.ok||result.error)throw Error('Request failed.');
    if(route==='example')result.example=true;
    if(route==='shops'&&result.id!==id)throw Error('Case changed.');
    if(route==='shops'){
      layer='shops';
      selected=-1;
    }
    render(result);
    if(route==='shops'&&data?.status.shops==='unavailable')notice('Shop search unavailable. Try again later.');
    if(result.running&&!result.example)timer=setTimeout(()=>load(),1600);
  }catch(error){
    if(ticket!==serial)return;
    if(route==='shops'){
      notice('Shop lookup failed or the case changed. Refreshing the live case.');
      load();
      return;
    }
    blank(route==='example'?'The Los Angeles example is unavailable. Retry when the companion is running.':
      'The live case is unavailable. Check that Review is running or try the Los Angeles practice example.');
  }finally{
    clearTimeout(timeout);
    if(ticket===serial){
      activeRequest=null;
      setBusy(null);
    }
  }
}
$('refresh').onclick=$('retry').onclick=()=>load();
$('example').onclick=()=>load('example');
$('shops').onclick=()=>load('shops');
$('copy').onclick=async()=>{
  if(!data?.point||data.example)return;
  try{
    await navigator.clipboard.writeText(data.point);
    notice('Crash coordinates copied.');
  }catch{
    const range=document.createRange();
    range.selectNodeContents($('point'));
    const selection=window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    notice('Copy the selected coordinates manually.');
  }
};
window.addEventListener('focus',()=>{
  if(!activeRequest&&!data?.example)load();
});
blank('Checking for a live case…',true);
load();

async function requestTool(path, extra={}) {
  const id = data.id;
  const response = await fetch('/api/'+path, {method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({run_id:id,...extra}),cache:'no-store'});
  const result=await response.json();
  if (!response.ok || result.id!==id || data?.id!==id) throw Error('Check unavailable or search changed. Refresh this case.');
  return result;
}
async function orientation(service) {
  const isGoogle=service==='street';
  const btn=$(service+'check'), out=$(service+'result'), id=data?.id;
  if (!id || data.example || btn.disabled) return;
  btn.disabled=true;
  if(isGoogle)window.renderOrientation('',null,'');
  out.textContent='Checking…';
  try {
    const res=await requestTool(isGoogle?'street-view':'mapillary');
    if(isGoogle){
      const messages={disabled:'No server key configured.',denied:'Google denied access. Check Street View Static API.',
        unavailable:'Google Street View is unavailable.',empty:'No outdoor panorama returned within 50 m.'};
      if(res.status==='available'){out.replaceChildren();window.renderOrientation(data.point,res,id);}
      else out.textContent=messages[res.status]||'Unable to check coverage.';
    } else {
      out.replaceChildren();
      for(const photo of res.links||[])out.append(external((photo.date||'Mapillary')+' · '+photo.distance_m+' m',photo.source_url),' ');
      if(!out.childNodes.length)out.textContent='No viewer links available. Check manually.';
    }
  } catch(e) { if(data?.id===id)out.textContent=e.message; }
  finally { btn.disabled=false; }
}
$('streetcheck').onclick=()=>orientation('street');
$('mapillarycheck').onclick=()=>orientation('mapillary');

function addProviderCheck(li,row) {
  const tools=element('div','');
  tools.className='branchTools';
  const feedback=element('div','');
  feedback.setAttribute('role','status');
  for(const provider of ['Linkup','Parallel','Tavily']){
    const btn=element('button','Check with '+provider);
    btn.onclick=async()=>{
      if(!confirm('Have you checked the linked public business record? Send '+row.name+' at '+row.address+' to '+provider+' for one potentially billable check? Proceed only for an independent public business.')) return;
      tools.querySelectorAll('button').forEach(b=>b.disabled=true);
      feedback.textContent='Checking official sources…';
      try{
        const res=await requestTool('branch-check',{source_url:row.source_url,name:row.name,address:row.address,
          independent:true,provider:provider.toLowerCase()});
        feedback.replaceChildren();
        for(const match of res.results)feedback.append(external('Review branch · '+match.excerpt,match.url),' ');
        if(!res.results.length) feedback.textContent='No exact branch evidence returned.';
      }catch(e){feedback.textContent=e.message;}
      finally{tools.querySelectorAll('button').forEach(b=>b.disabled=false);}
    };
    tools.append(btn);
  }
  tools.append(feedback);
  li.append(tools);
}

async function loadAgencies(snapshot) {
  const panel=$('agency'), select=$('agencyState'), list=$('policyList');
  panel.hidden=true;
  if (snapshot.example || !snapshot.available) return;
  try {
    const response=await fetch('/api/agencies',{cache:'no-store'});
    if(!response.ok)return;
    const res=await response.json();
    if (!data || data.id!==snapshot.id || data.id!==res.id) return;
    const states=Object.entries(res.states).sort(([,a],[,b])=>a.name.localeCompare(b.name));
    select.replaceChildren(new Option('Choose a state or district',''));
    for (const [code,item] of states)select.add(new Option(item.name,code));
    $('stateNote').textContent=res.suggestion ?
      'Approximate state · '+res.states[res.suggestion].name+' · U.S. Census Bureau, 2025 cartographic boundaries. Confirm your selection.' :
      'No unambiguous state suggestion. Check both sides of a border.';
    select.value=res.suggestion;
    function show() {
      const row=res.states[select.value];
      list.replaceChildren();
      if(!row) {
        list.append(element('p','Choose a state to look up the transportation agency.'));
        return;
      }
      list.append(external(row.name+' · Transportation agency',row.url));
      if(!row.policies.length)list.append(element('p','No agency-specific recording policy verified here. Check the operator and look for a published retention schedule.'));
      for (const entry of row.policies) {
        const block=element('div','');
        block.append(external(entry.agency,entry.url),element('p',entry.text));
        list.append(block);
      }
      if(row.policies.length)list.append(element('small','Reference review · '+res.reviewed));
    }
    select.onchange=show;
    show();
    panel.hidden=false;
  } catch { panel.hidden=true; }
}
