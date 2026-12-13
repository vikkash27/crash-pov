(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const node = (tag,text,cls) => {
    const el=document.createElement(tag);
    if (text != null) el.textContent=text;
    if (cls) el.className=cls;
    return el;
  };
  function svg(tag,attrs,text) {
    const el=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for (const [key,value] of Object.entries(attrs)) el.setAttribute(key,String(value));
    if (text != null) el.textContent=text;
    return el;
  }
  const value = v => typeof v==='string' ? v.trim().slice(0,450) : '';
  const validID = id => typeof id==='string' && /^[a-zA-Z0-9_-]{1,80}$/.test(id);
  const number = n => String(n+1).padStart(2,'0');
  const coords = obj => Number.isFinite(obj.lat) && Math.abs(obj.lat)<=90 &&
    Number.isFinite(obj.lng) && Math.abs(obj.lng)<=180;
  const bearing = frame => Number.isFinite(frame.heading) && frame.heading>=0 && frame.heading<360
    ? frame.heading : null;
  const date = f => value(f.date)||'Date unknown';
  const params=new URLSearchParams(location.search);
  let run=params.get('run') || '', selected=params.get('frame') || '', pinned='', frames=[];
  let mapped=[], sample=false, paused=false, revision='', generation=0, timer;
  let point=null, approvedPoint=null;
  // Approval belongs to this location in this run, never to the browser or URL.
  window.isLocationMapApproved=origin=>!!origin && !paused && origin===point && origin===approvedPoint;
  const current=()=>frames.find(f=>f.id===selected);
  const photoNum=f=>number(frames.indexOf(f));

  function position(f,origin) {
    if (sample || !coords(f) || !coords(origin)) return null;
    const rad=Math.PI/180, a=origin.lat*rad, b=f.lat*rad;
    const dl=(f.lng-origin.lng)*rad;
    const s=Math.sin((b-a)/2)**2+Math.cos(a)*Math.cos(b)*Math.sin(dl/2)**2;
    const metres=12742018*Math.asin(Math.min(1,Math.sqrt(s)));
    if(metres>100) return null;
    const angle=Math.atan2(Math.sin(dl)*Math.cos(b),
      Math.cos(a)*Math.sin(b)-Math.sin(a)*Math.cos(b)*Math.cos(dl));
    return {x:210+metres*1.7*Math.sin(angle),y:210-metres*1.7*Math.cos(angle),metres};
  }
  function details(f) {
    const angle=bearing(f);
    const place=f.pos ? Math.round(f.pos.metres)+' m from crash' :
      sample?'Sample photo':coords(f)?'Off plot':'Position unknown';
    return place+' · '+(angle===null?'Heading unknown':Math.round(angle)%360+'° heading');
  }
  function link(label,url) {
    const a=node('a',label);
    try {
      const u=new URL(url);
      if (!['https:','http:'].includes(u.protocol) || u.username || u.password) throw Error();
      a.href=u.href; a.target='_blank'; a.rel='noopener noreferrer';
      return a;
    } catch {return node('span',label);}
  }

  function diagram() {
    const root=svg('svg',{viewBox:'0 0 420 420',role:'group','aria-label':'Photographer positions within 100 metres. North is up.'});
    const draw=(...args)=>root.append(svg(...args));
    draw('circle',{cx:210,cy:210,r:170,fill:'#eff3eb',stroke:'#aab9aa'});
    for(let i=0;i<48;i++){
      draw('path',{d:'M210 40v'+(i%6?4:9),stroke:'#8ba290',transform:'rotate('+i*7.5+' 210 210)'});
    }
    for (let r=1;r<=3;r++) draw('circle',{cx:210,cy:210,r:r*42.5,fill:'none',
      stroke:'#b7c4b4','stroke-dasharray':r===2?'none':'3 4'});
    draw('path',{d:'M210 40V380 M40 210H380 M90 90L330 330 M330 90L90 330',
      stroke:'#bbc7b9','stroke-dasharray':'3 4'});
    for(const [x,y,s] of [[210,13,'N'],[398,210,'E'],[22,210,'W'],[210,399,'S']])
      draw('text',{x,y,class:s==='N'?'north':''},s);
    draw('path',{d:'M210 22l-5 13 5-3 5 3Z',fill:'#191b19'});
    for(const [x,y,s] of [[270,150,'50 m'],[335,85,'100 m']])
      draw('text',{x,y,stroke:'#fdfcf7','stroke-width':5,'paint-order':'stroke'},s);
    draw('path',{d:'M210 199l11 11-11 11-11-11Z',fill:'#191b19',stroke:'#fff','stroke-width':2});
    // Group points within one marker width. Every selected anchor is its true position.
    const groups=[];
    for (const f of mapped) {
      const hit=groups.find(g=>Math.hypot(f.pos.x-g.x,f.pos.y-g.y)<31);
      if(hit) hit.members.push(f);
      else groups.push({...f.pos,members:[f]});
    }
    // Keep membership stable as the user cycles. Small satellite dots show
    // the actual remaining positions rather than placing them on a fake grid.
    const containsSelection=g=>g.members.some(f=>f.id===selected);
    groups.sort((a,b)=>Number(containsSelection(a))-Number(containsSelection(b)));
    for(const {members} of groups) {
      const main=members.find(f=>f.id===selected)||members[0], active=main.id===selected;
      const {x,y}=main.pos;
      const many=members.length>1;
      if(many) for(const f of members) {
        if(f===main) continue;
        draw('line',{x1:x,y1:y,x2:f.pos.x,y2:f.pos.y,stroke:'#759581','pointer-events':'none'});
        draw('circle',{cx:f.pos.x,cy:f.pos.y,r:3.8,fill:'#166348',stroke:'white','pointer-events':'none'});
      }
      const label=many?members.length+' photos nearby. Click to cycle.':'Photo '+photoNum(main);
      const g=svg('g',{transform:'translate('+x+' '+y+')',tabindex:0,role:'button',
        class:'mark'+(active?' active':''),'aria-label':label+' '+details(main),'aria-pressed':active});
      g.append(svg('title',{},label+' · '+date(main)));
      const color=active?'#ff692f':'#166348';
      if(active) g.append(svg('circle',{r:21,fill:'#ff692f33'}));
      if ((!many || active) && bearing(main)!==null) g.append(svg('path',{d:'M0 -11V-28M-5 -23L0 -29L5 -23',
        transform:'rotate('+bearing(main)+')',fill:'none',stroke:active?'#bd430d':color,
        'stroke-width':3,'stroke-linecap':'round','stroke-linejoin':'round'}));
      g.append(svg('circle',{r:many?14:11,class:'rim',fill:color,stroke:'#fff','stroke-width':2}));
      if(many) g.append(svg('text',{x:0,y:0},members.length));
      else if(main.pos.metres<3) g.append(svg('path',{d:'M0 -7l7 7-7 7-7-7Z',fill:'#191b19',stroke:'#fff'}));
      else g.append(svg('circle',{r:3.5,fill:active?'#202720':'white'}));
      const choose=()=>{
        const i=members.findIndex(f=>f.id===selected);
        select(members[(i+1)%members.length].id);
      };
      g.addEventListener('click',choose);
      g.addEventListener('keydown',e=>{
        if(e.key==='Enter'||e.key===' '){e.preventDefault();choose();$('plot').querySelector('.active')?.focus({preventScroll:true});}
      });
      root.append(g);
    }
    $('plot').replaceChildren(root);
    $('plotHelp').textContent=groups.some(g=>g.members.length>1)?
      'Numbers group nearby photos. Select a numbered point again to cycle through them.':'Select a point to view its photo.';
  }

  function renderPhoto(f,isPinned) {
    const figure=node('figure'),box=node('div',null,'photo');
    const image=node('img');
    image.alt='Photo '+photoNum(f)+' from '+(value(f.source)||'unknown source');
    image.addEventListener('error',()=>image.replaceWith(node('span','Photo unavailable')));
    image.src=f.url;
    box.append(image,node('span',(isPinned?'Pinned · ':'')+photoNum(f),'stamp'));
    const cap=node('figcaption'),row=node('div',null,'row'),meta=node('div');
    meta.append(node('strong',date(f)),node('div',details(f),'pos'));
    const inspect=node('a','Inspect in Review →','inspect');
    inspect.href='/?'+new URLSearchParams({frame:f.id,run});
    row.append(meta,inspect);
    const credit=node('div',null,'credit');
    credit.append(link(value(f.source)||'Source',f.source_url),' · '+(value(f.credit)||'Credit unavailable')+' · ',
      link(value(f.license)||'Licence unavailable',f.license_url));
    if(value(f.modification)) credit.append(' · '+value(f.modification));
    cap.append(row,credit);figure.append(box,cap);
    return figure;
  }

  function gallery() {
    const old=[...$('gallery').querySelectorAll('.strip')].map(el=>el.scrollLeft);
    $('gallery').replaceChildren();
    for(const [title,items] of [['Within 100 m',mapped],
      [sample?'Sample photos':'Off plot · missing position or outside 100 m',frames.filter(f=>!f.pos)]]) {
      if(!items.length) continue;
      const strip=node('div',null,'strip');
      for(const f of items){
        const btn=node('button',null,'thumb'), image=node('img');
        btn.dataset.id=f.id;btn.title=date(f)+' · '+details(f);
        btn.setAttribute('aria-label','Photo '+photoNum(f)+' · '+btn.title);
        image.alt='';image.src=f.thumbnail;
        btn.append(image,node('span',photoNum(f),'token'),node('span',date(f),'date'));
        btn.addEventListener('click',()=>select(f.id));
        strip.append(btn);
      }
      $('gallery').append(node('h2',title+' · '+items.length),strip);
      strip.scrollLeft=old.shift()||0;
    }
  }
  let cityMap, cityRequest=0;
  const mapFrames=()=>mapped.map(f=>({...f,photoNumber:photoNum(f)}));
  function mapControls(){
    const cityOpen=!$('city').hidden;
    const mapOpen=window.isLocationMapApproved(point);
    $('mapOptions').hidden=!point || paused;
    $('loadMap').hidden=cityOpen || mapOpen;
    $('locationMap').hidden=cityOpen || !mapOpen;
    $('openCity').textContent=cityOpen?(mapOpen?'Back to map':'Close 3D buildings'):'Explore 3D buildings';
  }
  function closeCity(){
    cityRequest++;
    if(cityMap)cityMap.remove();
    cityMap=null;
    $('city').hidden=true;
    $('city').replaceChildren();
    mapControls();
  }
  function resetMaps(center){
    const wasApproved=approvedPoint;
    approvedPoint=null;
    point=center;
    closeCity();
    if(wasApproved)window.renderLocationMap?.(null,[], '',null);
    $('localPlot').open=true;
  }
  $('loadMap').onclick=()=>{
    if(!point || paused || !$('city').hidden || approvedPoint)return;
    approvedPoint=point;
    mapControls();
    $('localPlot').open=false;
    renderMap();
  };
  $('openCity').onclick=async()=>{
    if(!point || paused)return;
    if(!$('city').hidden){ closeCity();return; }
    const ticket=++cityRequest;
    const initial=mapped;
    $('city').hidden=false;
    mapControls();
    try{
      const map=await window.showCity($('city'),point,mapFrames(),id=>{
        if(!paused && ticket===cityRequest)select(id);
      });
      if(ticket!==cityRequest) return map.remove();
      cityMap=map;
      if(initial!==mapped)cityMap.setPhotoFrames(mapFrames());
    }catch{
      if(ticket===cityRequest)$('city').textContent='3D building data unavailable. Check your network or WebGL support.';
    }
  };
  function renderMap() {
    if (!window.isLocationMapApproved(point) || typeof window.renderLocationMap!=='function') return;
    const origin=point;
    try {
      window.renderLocationMap(origin,mapFrames(),current()?.id || '',id=>{
        if (!paused && origin===point && id!==selected && mapped.some(f=>f.id===id)) select(id);
      });
    } catch {
      $('localPlot').open=true;
    }
  }
  window.addEventListener('locationmapready',renderMap);
  function paint() {
    renderMap();
    if (!frames.length) return;
    $('workspace').classList.toggle('compare',!!pinned);
    $('compare').setAttribute('aria-pressed',String(!!pinned));
    $('compare').querySelector('span').textContent=pinned?'End comparison':'Compare photos';
    const active=current(),ref=frames.find(f=>f.id===pinned);
    $('prev').disabled=$('next').disabled=frames.length<=(ref?2:1);
    $('photos').replaceChildren(...(ref?[renderPhoto(ref,true)]:[]),renderPhoto(active,false));
    $('current').textContent=(ref?'Pinned '+photoNum(ref)+' · ':'')+'Photo '+photoNum(active)+' / '+frames.length;
    for(const btn of $('gallery').querySelectorAll('button')) {
      const active=btn.dataset.id===selected;
      btn.setAttribute('aria-pressed',String(active));
      btn.classList.toggle('pin',btn.dataset.id===pinned);
      if(active){
        const s=btn.parentElement,a=s.getBoundingClientRect(),b=btn.getBoundingClientRect();
        if(b.left<a.left || b.right>a.right) s.scrollLeft+=b.left-a.left-a.width/2+b.width/2;
      }
    }
    if(mapped.length) diagram();
  }
  function select(id) {
    if(!frames.some(f=>f.id===id)) return;
    if (id===pinned) pinned=selected;
    selected=id;paint();
  }
  function step(direction) {
    const candidates=frames.filter(f=>f.id!==pinned);
    const n=candidates.length;
    if(n>1) select(candidates[(candidates.indexOf(current())+direction+n)%n].id);
  }
  $('prev').onclick=()=>step(-1);
  $('next').onclick=()=>step(1);
  $('compare').onclick=()=>{
    if(pinned) pinned='';
    else if(frames.length>1) {
      const f=current(),other=frames.filter(g=>g!==f);
      const changed=g=>(value(g.date)&&value(f.date)&&g.date!==f.date) ||
        (bearing(g)!==null && bearing(f)!==null && g.heading!==f.heading);
      pinned=f.id;
      selected=(other.find(g=>!!g.pos===!!f.pos && changed(g)) || other.find(changed) || other[0]).id;
    }
    paint();
  };

  function empty(title,body) {
    resetMaps(null);
    $('workspace').hidden=true;
    $('empty').hidden=false;
    $('compare').hidden=true;
    $('fallback').hidden=false;
    $('emptyTitle').textContent=title;
    $('emptyBody').textContent=body;
    for (const id of ['gallery','photos','plot']) $(id).replaceChildren();
    frames=[];mapped=[];revision='';pinned='';
  }
  function safeFrame(f) {
    if(!f || !validID(f.id)) return false;
    const base='/image/'+run+'/'+f.id;
    return f.url===base+'.jpg' && f.thumbnail===base+'-small.jpg';
  }
  function show(data) {
    sample=data.mode==='sample';
    const live=data.mode==='live';
    const seen=new Set();
    const next=data.frames.filter(f=>safeFrame(f) && !seen.has(f.id) && seen.add(f.id))
      .map(f=>({...f,pos:position(f,data)}));
    $('state').textContent=(live?'Live search':'Sample set')+' · '+next.length+
      (next.length===1?' photo':' photos')+(data.running?' · Updating':'');
    const center=live && coords(data)?{lat:data.lat,lng:data.lng}:null;
    if(!next.length && !center){
      empty(data.running?'Waiting for photos…':'No photos in this search',
        data.running?'New photos will appear here as they arrive.':'Explore Coverage for manual options or add a licensed public photo in Review.');
      return;
    }
    const signature=JSON.stringify([sample,center,!next.length && data.running,next.map(f=>[f.id,f.pos,f.heading,f.date])]);
    if(signature===revision) return;
    revision=signature;
    if(!center || center.lat!==point?.lat || center.lng!==point?.lng) {
      resetMaps(center);
    }
    frames=next;mapped=frames.filter(f=>f.pos);
    if(!current() && frames.length) selected=(mapped[0]||frames[0]).id;
    if(!frames.some(f=>f.id===pinned)||selected===pinned) pinned='';
    $('empty').hidden=true;$('workspace').hidden=false;
    $('compare').hidden=frames.length<2;
    $('workspace').classList.toggle('noplot',!point || !frames.length);
    mapControls();
    $('localPlot').hidden=!mapped.length;
    $('viewer').hidden=$('gallery').hidden=!frames.length;
    if(cityMap){
      cityMap.setPhotoFrames(mapFrames());
      cityMap.resize();
    }
    if(!frames.length) {
      $('plotHeading').textContent='Search location';
      $('count').textContent=data.running?'Waiting for photos…':'No photos found';
      $('note').hidden=true;
      $('plotHelp').textContent=data.running?'Photos will appear as they arrive. ':'Add a licensed photo in Review or ';
      const a=node('a',data.running?'Explore Coverage →':'explore Coverage →');
      a.href='/zones';$('plotHelp').append(a);
      $('photos').replaceChildren();
      $('gallery').replaceChildren();
      renderMap();
      return;
    }
    $('plot').hidden=$('legend').hidden=$('note').hidden=!mapped.length;
    $('plotHeading').textContent=sample?'Sample collection':mapped.length?'Photo positions':'No mapped viewpoints';
    $('count').textContent=mapped.length?mapped.length+' / '+frames.length+' plotted':'';
    if(!mapped.length){
      $('plotHelp').textContent=sample?'These photos come from different places. Review them individually.':
        'No photographer positions are available within 100 m. ';
      if(!sample){const a=node('a','Explore Coverage →');a.href='/zones';$('plotHelp').append(a);}
    }
    gallery();paint();
  }
  async function refresh() {
    if(paused) return;
    clearTimeout(timer);
    const token=++generation;
    $('refresh').disabled=true;
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),9000);
    let delay=6000;
    try{
      const res=await fetch('/api/state',{cache:'no-store',signal:controller.signal,redirect:'error'});
      if(!res.ok) throw Error();
      const data=await res.json();
      if(token!==generation) return;
      if(!validID(data?.id)||!Array.isArray(data.frames)||!['live','sample'].includes(data.mode)) throw Error();
      if(run && run!==data.id) {
        paused=true;
        $('state').textContent='Search changed';
        empty('A different search is open','Load the current search to see its photos.');
        $('refresh').textContent='Load current search';
        return;
      }
      run=data.id;show(data);
      if(data.running) delay=1600;
    }catch{
      if(token!==generation) return;
      $('state').textContent='No active view';
      empty('No search available','Start a search in Review, then return here to see the photo positions.');
    }finally{
      clearTimeout(timeout);
      if(token===generation){
        $('refresh').disabled=false;
        if(!paused) timer=setTimeout(refresh,delay);
      }
    }
  }
  $('refresh').onclick=()=>paused?location.assign('/views'):refresh();
  document.addEventListener('visibilitychange',()=>{if(!document.hidden) refresh();});
  window.addEventListener('pageshow',e=>{if(e.persisted) refresh();});
  refresh();
})();
