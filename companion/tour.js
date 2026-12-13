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
  let run=params.get('run'), selected=params.get('frame'), frames=[];
  let mapped=[], sample=false, revision='', timer, polling, radius, busy=false, stale=false;
  const current=()=>frames.find(f=>f.id===selected);
  const photoNum=f=>f.pos?number(mapped.indexOf(f)):'U'+number(frames.indexOf(f)-mapped.length);

  function position(f,origin) {
    if (sample || !coords(f) || !coords(origin)) return null;
    const rad=Math.PI/180, a=origin.lat*rad, b=f.lat*rad;
    const dl=(f.lng-origin.lng)*rad;
    const s=Math.sin((b-a)/2)**2+Math.cos(a)*Math.cos(b)*Math.sin(dl/2)**2;
    const metres=12742018*Math.asin(Math.min(1,Math.sqrt(s)));

    const angle=Math.atan2(Math.sin(dl)*Math.cos(b),
      Math.cos(a)*Math.sin(b)-Math.sin(a)*Math.cos(b)*Math.cos(dl));
    return {angle:(angle+Math.PI*2)%(Math.PI*2),metres};
  }
  function details(f) {
    const angle=bearing(f);
    const place=f.pos ? Math.round(f.pos.metres)+' m from centre' :
      sample?'Sample photo':coords(f)?'Search centre unavailable':'Position unknown';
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
    const root=svg('svg',{viewBox:'0 0 420 420',role:'group','aria-label':'Photographer positions within '+radius+' metres. North is up.'});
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
    for(const [x,y,s] of [[270,150,radius/2+' m'],[335,85,radius+' m']])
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
        draw('circle',{cx:f.pos.x,cy:f.pos.y,r:3.8,fill:'#166348',stroke:'white','pointer-events':'none'});
      }
      const label='Stop '+photoNum(main)+(many?' · '+members.length+' photos nearby. Select to cycle.':'');
      const g=svg('g',{transform:'translate('+x+' '+y+')',tabindex:0,role:'button',
        class:'mark'+(active?' active':''),'aria-label':label+' '+details(main),'aria-pressed':active});
      g.append(svg('title',{},label+' · '+date(main)));
      const color=active?'#ff692f':'#166348';
      if(active) g.append(svg('circle',{r:21,fill:'#ff692f33'}));
      if ((!many || active) && bearing(main)!==null) g.append(svg('path',{d:'M0 -11V-28M-5 -23L0 -29L5 -23',
        transform:'rotate('+bearing(main)+')',fill:'none',stroke:active?'#bd430d':color,
        'stroke-width':3,'stroke-linecap':'round','stroke-linejoin':'round'}));
      g.append(svg('circle',{r:many?17:15,class:'rim',fill:color,stroke:'#fff','stroke-width':2}));
      g.append(svg('text',{x:0,y:0},photoNum(main)+(many?'+':'')));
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
    $('plotHelp').textContent='Clockwise from north. Arrows show reported photo headings.'+
      (groups.some(g=>g.members.length>1)?' Select a + marker to cycle nearby stops.':'')+
      (current().pos?'':' This photo is outside the plotted sequence.');
  }

  function gallery() {
    $('gallery').replaceChildren();
    for(const [title,items] of [['Mapped stops',mapped],
      [sample?'Practice photos': 'Outside the tour · no mapped position',frames.slice(mapped.length)]]) {
      if (!items.length) continue;
      const strip=node('div',null,'strip');
      for(const f of items) {
        const btn=node('button',null,'thumb'), image=node('img');
        btn.dataset.id=f.id;
        image.alt='';
        image.src=f.thumbnail;
        btn.append(image,node('span',photoNum(f),'token'),node('span',date(f),'date'));
        btn.setAttribute('aria-label','Photo '+photoNum(f)+' · '+date(f)+' · '+details(f));
        btn.onclick=()=>select(f.id);
        strip.append(btn);
      }
      $('gallery').append(node('h2',title+' · '+items.length),strip);
    }
  }

  function paint() {
    const f=current(), img=node('img');
    img.alt='Photograph '+photoNum(f)+' from '+f.source;
    img.onerror=()=>img.replaceWith(node('span','Photo unavailable'));
    img.src=f.url;
    $('still').replaceChildren(img,node('span',(f.pos?'Stop ':sample?'Practice ':'Unmapped ')+photoNum(f),'stamp'));
    $('taken').textContent=date(f);
    $('position').textContent=details(f)+' · '+f.width+' × '+f.height+' px';
    $('credit').replaceChildren(link(f.source,f.source_url),' · '+f.credit+' · ',link(f.license,f.license_url));
    if (f.modification) $('credit').append(' · '+f.modification);
    $('inspect').href='/?'+new URLSearchParams({run,frame:f.id});
    $('current').textContent=f.pos?'Stop '+photoNum(f)+' / '+mapped.length:
      (sample?'Practice ':'Unmapped ')+(frames.indexOf(f)-mapped.length+1)+' / '+(frames.length-mapped.length);
    $('prev').disabled=$('next').disabled=frames.length<2;
    $('play').disabled=(mapped.length||frames.length)<2;
    $('play').title=$('play').disabled?'Playback needs two stops':mapped.length?'Play mapped stops':'Play photos in source order';
    for(const btn of $('gallery').querySelectorAll('button')) {
      const active=btn.dataset.id===selected;
      btn.setAttribute('aria-pressed',String(active));
      if(active) {
        const strip=btn.parentElement, box=strip.getBoundingClientRect(), b=btn.getBoundingClientRect();
        if(b.left<box.left || b.right>box.right) strip.scrollLeft+=b.left-box.left+(b.width-box.width)/2;
      }
    }
    if(mapped.length) diagram();
  }

  function pause() {
    clearInterval(timer);
    timer=null;
    $('play').textContent='Play';
  }
  function select(id) {
    pause();
    selected=id;
    paint();
  }
  const step=d=>select(frames[(frames.indexOf(current())+d+frames.length)%frames.length].id);
  $('prev').onclick=()=>step(-1);
  $('next').onclick=()=>step(1);
  $('play').onclick=()=>{
    if(timer) return pause();
    // A mapped tour ends at its final stop. Unmapped photos remain available manually.
    const sequence=mapped.length?mapped:frames;
    let i=sequence.indexOf(current());
    if(i===sequence.length-1 || i<0) {
      i=0;
      selected=sequence[0].id;
      paint();
    }
    $('play').textContent='Pause';
    timer=setInterval(()=>{
      selected=sequence[++i].id;
      paint();
      if(i===sequence.length-1) pause();
    },4000);
  };

  function allowed(f) {
    if(!f || !validID(f.id) || !value(f.credit)) return false;
    const base='/image/'+run+'/'+f.id;
    return f.url===base+'.jpg' && f.thumbnail===base+'-small.jpg' &&
      ((f.source==='KartaView' && /^https:\/\/kartaview\.org\//.test(f.source_url)) ||
       (f.source==='Wikimedia Commons' && /^https:\/\/commons\.wikimedia\.org\//.test(f.source_url))) &&
      /^CC(0| BY(-SA)? (1\.0|2\.0|2\.5|3\.0|4\.0))$/.test(f.license) &&
      /^https:\/\/creativecommons\.org\/(licenses|publicdomain)\//.test(f.license_url);
  }
  async function read() {
    const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),8000);
    try {
      const res=await fetch('/api/state',{signal:controller.signal,cache:'no-store',redirect:'error'});
      if(!res.ok) throw Error();
      const state=await res.json();
      if(!validID(state.id) || !Array.isArray(state.frames) || !['live','sample'].includes(state.mode)) throw Error();
      run??=state.id;
      if(state.id!==run) {stale=true;throw Error();}
      // Retain public photo fields only. Decisions, notes, contacts and addresses stay out.
      const seen=new Set();
      const photos=state.frames.filter(f=>allowed(f) && !seen.has(f.id) && seen.add(f.id)).map(f=>({
        id:f.id,url:f.url,thumbnail:f.thumbnail,width:f.width,height:f.height,
        credit:f.credit,license:f.license,license_url:f.license_url,modification:f.modification,
        source:f.source,source_url:f.source_url,date:f.date,heading:bearing(f),
        lat:f.lat,lng:f.lng
      }));
      return {photos,lat:state.lat,lng:state.lng,mode:state.mode,running:state.running};
    } finally {clearTimeout(timeout);}
  }

  function empty(message) {
    pause();
    frames=[]; mapped=[]; revision='';
    $('privacy').hidden=$('workspace').hidden=true;
    for(const id of ['gallery','still','credit','plot','taken','position','current']) $(id).replaceChildren();
    $('inspect').removeAttribute('href');
    $('empty').hidden=false;
    $('message').textContent=message;
  }
  function show(data) {
    const signature=JSON.stringify(data);
    if(signature===revision) return;
    pause();
    sample=data.mode==='sample';
    $('state').textContent=(sample?'Sample set':'Live search')+' · '+data.photos.length+
      (data.photos.length===1?' licensed photo':' licensed photos')+(data.running?' · Updating':'');
    if(!data.photos.length) return empty(data.running?'Waiting for photos…':'No licensed KartaView or Commons photos available');
    revision=signature;
    for(const f of data.photos) f.pos=position(f,data);
    mapped=data.photos.filter(f=>f.pos).sort((a,b)=>a.pos.angle-b.pos.angle || a.pos.metres-b.pos.metres);
    radius=Math.max(20,...mapped.map(f=>Math.ceil(f.pos.metres/20)*20));
    for(const {pos} of mapped) {
      const r=170*pos.metres/radius;
      pos.x=210+r*Math.sin(pos.angle);
      pos.y=210-r*Math.cos(pos.angle);
    }
    frames=[...mapped,...data.photos.filter(f=>!f.pos)];
    if(!current()) selected=frames[0].id;
    $('empty').hidden=true;
    $('workspace').hidden=false;
    $('workspace').classList.toggle('noplot',!mapped.length);
    $('plot').hidden=$('legend').hidden=$('privacy').hidden=!mapped.length;
    $('count').textContent=mapped.length?mapped.length+' / '+frames.length+' mapped':'';
    $('warning').textContent='Keep private. Includes precise photo coordinates.';
    if(!mapped.length) $('plotHelp').textContent=sample?
      'Practice photos come from different places. Mapping and coordinate export are disabled.':
      'No mappable photo positions. Browse the photos in source order.';
    gallery();
    paint();
  }
  function download() {
    const features=mapped.map((f,i)=>({
      type:'Feature',geometry:{type:'Point',coordinates:[f.lng,f.lat]},
      properties:{inspection_order:i+1,date:f.date||null,heading_degrees:bearing(f),
        source:f.source,source_url:f.source_url,credit:f.credit,license:f.license,
        license_url:f.license_url,modification:f.modification||''}
    }));
    const file=new Blob([JSON.stringify({type:'FeatureCollection',features},null,2)],{type:'application/geo+json'});
    const a=node('a');
    a.href=URL.createObjectURL(file);
    a.download='sightline-photo-positions.geojson';
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  }
  async function refresh(exporting=false) {
    if(stale || busy) return;
    busy=true;
    clearTimeout(polling);
    $('download').disabled=true;
    let delay=4000;
    try {
      const data=await read();
      const unchanged=JSON.stringify(data)===revision;
      show(data);
      if(exporting && mapped.length) {
        if(unchanged) download();
        else $('warning').textContent='Tour updated. Check the new stops before exporting precise positions.';
      }
      if(data.running) delay=1500;
    } catch {
      $('state').textContent=stale?'Search changed':'Unavailable';
      empty(stale?'A different search is open':'Cannot read the current search');
    } finally {
      busy=false;
      $('download').disabled=false;
      if(!stale) polling=setTimeout(refresh,delay);
    }
  }
  $('download').onclick=()=>{
    pause();
    if(confirm('This private GeoJSON contains precise photo positions and source links. Save it to this device?')) refresh(true);
  };
  document.addEventListener('visibilitychange',()=>document.hidden?pause():refresh());
  window.addEventListener('pageshow',e=>{if(e.persisted) refresh();});
  refresh();
})();
