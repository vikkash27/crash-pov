(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const canvas = document.querySelector('canvas');
  const ctx = canvas.getContext('2d', {alpha:false});
  const ink='#191b19', paper='#faf9f3', orange='#ff844f', muted='#c3c9bf';
  const clock = t => '0:'+String(Math.floor(t)).padStart(2,'0');
  const isID = id => /^[a-f0-9]{16}$/.test(id);
  const format = window.MediaRecorder?.isTypeSupported && canvas.captureStream &&
    ['video/webm;codecs=vp8','video/webm','video/mp4'].find(t=>MediaRecorder.isTypeSupported(t));
  let run=new URLSearchParams(location.search).get('run'), revision, poll, closed=false;
  let scenes=[], duration=0, at=0, selected, playing=false, started, raf, recorder;

  // Never carry business rows, case coordinates, decisions' free text or addresses into the film.
  async function snapshot() {
    const res=await fetch('/api/state',{cache:'no-store',redirect:'error'});
    if (!res.ok) throw Error();
    const s=await res.json();
    if (!isID(s.id) || !['live','sample'].includes(s.mode)) throw Error();
    run ??= s.id;
    if (run!==s.id) throw Error();
    const sample=s.mode==='sample';
    const frames=s.frames.map(f=>({
      id:f.id, url:f.url, width:f.width, height:f.height, analysed:f.analysed,
      source:f.source, credit:f.credit, source_url:f.source_url, license:f.license,
      license_url:f.license_url, date:f.date, modification:f.modification,
      marks:f.detections.map(d=>({id:d.id, box:d.box, manual:d.model==='Manual',
        status:sample && d.status==='confirmed'?'pending':d.status}))
    }));
    const contacts=s.businesses || [];
    const disabled=s.messages?.some(m=>m.startsWith('Contact lookup is disabled'));
    const business=sample?'Business search omitted in practice mode.':
      disabled?'Business search disabled.':s.stages.businesses==='failed'?'Business search unavailable.':
      'Google Maps  ·  '+contacts.filter(b=>b.complete).length+' of '+contacts.length+
      ' business listings have all contact fields.'+(s.businesses_partial?' Partial results.':'');
    const running=s.running || ['waiting','running'].includes(s.auto_review?.state);
    return {sample,frames,business,running,stages:s.stages};
  }

  function eligible(f) {
    return isID(f.id) && f.url==='/image/'+run+'/'+f.id+'.jpg' && f.credit &&
      ((f.source==='KartaView' && /^https:\/\/kartaview\.org\//.test(f.source_url)) ||
       (f.source==='Wikimedia Commons' && /^https:\/\/commons\.wikimedia\.org\//.test(f.source_url))) &&
      /^CC(0| BY(-SA)? (1\.0|2\.0|2\.5|3\.0|4\.0))$/.test(f.license) &&
      /^https:\/\/creativecommons\.org\/(licenses|publicdomain)\//.test(f.license_url);
  }

  function validMark(f,m) {
    if (!['confirmed','pending'].includes(m.status) || !Array.isArray(m.box)) return false;
    const [x,y,r,b]=m.box;
    return m.box.length===4 && m.box.every(Number.isFinite) &&
      x>=0 && y>=0 && r>x && b>y && r<=f.width && b<=f.height;
  }

  // Prioritise confirmations, then unseen viewpoints, then additional pending marks.
  async function compose({frames,sample,business}) {
    const marks=frames.flatMap(f=>f.marks);
    const count=status=>marks.filter(m=>m.status===status).length;
    const confirmed=[], pending=[], context=[];
    frames.forEach((f,i)=>{
      if (!eligible(f)) return;
      const photo='Photo '+(i+1);
      if (!f.marks.length) context.push({f,photo});
      f.marks.forEach((mark,j)=>{
        if (!validMark(f,mark)) return;
        const list=mark.status==='confirmed'?confirmed:pending;
        list.push({f,photo,mark,number:j+1});
      });
    });
    const represented=new Set(confirmed.map(p=>p.f.id));
    const first=[], extra=[];
    for (const p of pending) {
      (represented.has(p.f.id)?extra:first).push(p);
      represented.add(p.f.id);
    }

    const examples=[], decoded=new Map();
    for(const p of [...confirmed,...first,...extra,...context]) {
      if (examples.length===3 || (examples.length && !p.mark)) break;
      const {f,photo,mark,number}=p;
      if (!decoded.has(f.id)) {
        const img=new Image();
        img.src=f.url;
        try {
          await img.decode();
          decoded.set(f.id,img.naturalWidth===f.width && img.naturalHeight===f.height?img:null);
        } catch {decoded.set(f.id,null);}
      }
      const img=decoded.get(f.id);
      if (!img) continue;
      const title=!mark?'Context photo':mark.status==='confirmed'?'Reviewer confirmed':'Unverified candidate';
      const origin=!mark?'No mark shown':mark.manual?'Manual selection':'Model proposal';
      const label=photo+(mark?' · Mark '+number:'');
      examples.push({...p,img,title,origin,label,seconds:6,
        detail:origin+' · '+(f.date||'Date unknown')+' · '+f.width+' × '+f.height+' px'});
    }
    if (!examples.length) return false;
    const distinct=new Set(examples.map(p=>p.f.id)).size;
    const analysed=frames.filter(f=>f.analysed).length;
    const manual=marks.filter(m=>m.manual).length;
    scenes=[
      {title:'Photo coverage',seconds:5,detail:analysed+' of '+frames.length+' photos analysed by the detector. '+business,
        stats:[[frames.length,'Photos returned'],[analysed,'Model analysed'],[distinct,'Photos shown']],
        lines:[business,'Contact fields refer to address, phone and website.']},
      ...examples,
      {title:sample?'Practice review':'Review status',seconds:6,
        stats:[[count('confirmed'),'Confirmed marks'],[count('pending'),'To review'],[count('rejected'),'Rejected']],
        detail:(marks.length-manual)+' model proposals · '+manual+' manual marks. Counts refer to marks, which can overlap.',
        lines:['Several marks may show the same object.','Photos cannot establish whether footage exists.']}
    ];
    for(const scene of scenes) {
      scene.start=duration;
      duration+=scene.seconds;
      const btn=document.createElement('button'), stamp=document.createElement('span');
      stamp.textContent=clock(scene.start);
      stamp.className='stamp';
      const name=document.createElement('span');
      name.textContent=scene.title;
      if(scene.label) {
        const sub=document.createElement('small');
        sub.textContent=scene.label;
        name.append(sub);
      }
      btn.append(stamp,name);
      btn.onclick=()=>seek(scene.start);
      $('chapters').append(btn);
      scene.button=btn;
    }
    return true;
  }

  function rectangle(x,y,w,h,color) {
    ctx.fillStyle=color;
    ctx.fillRect(x,y,w,h);
  }
  function type(str,x,y,size,color=paper,width=1180,weight=500) {
    ctx.fillStyle=color;
    ctx.font=weight+' '+size+'px "Helvetica Neue", Arial, sans-serif';
    ctx.fillText(str,x,y,width);
  }
  function stats(scene) {
    type(scene.title,50,180,68);
    scene.stats.forEach(([num,label],i)=>{
      const x=50+i*400;
      rectangle(x,240,370,2,'#555d52');
      type(num,x,369,114,i===0?orange:paper,350);
      type(label,x,427,34,muted);
    });
    type(scene.lines[0],50,546,32);
    type(scene.lines[1],50,603,29,muted);
    type(scene===scenes[0]?'Photo positions do not establish camera coverage.':scene.detail,50,665,23,muted);
  }

  function evidence({f,mark,img,detail,title,label}) {
    const color=mark?.status==='confirmed'?'#89e7b7':orange;
    type(title,50,116,42,color,670);
    type(detail,730,114,23,paper,500);
    const w=mark?754:1180, h=394, top=144;
    const scale=Math.min(w/f.width,h/f.height);
    const x=50+(w-scale*f.width)/2, y=top+(h-scale*f.height)/2;
    rectangle(50,top,w,h,'#10120f');
    ctx.drawImage(img,x,y,f.width*scale,f.height*scale);
    if(mark) {
      const [l,t,r,b]=mark.box;
      const sw=r-l, sh=b-t;
      const span=Math.min(Math.max(sw,sh)*2.6,f.width,f.height);
      // Preserve the full box even for extremely wide or tall marks.
      const cw=Math.max(sw,span), ch=Math.max(sh,span);
      const cropX=Math.max(0,Math.min((l+r-cw)/2,f.width-cw));
      const cropY=Math.max(0,Math.min((t+b-ch)/2,f.height-ch));
      const z=h/Math.max(cw,ch), dx=836+(h-cw*z)/2, dy=top+(h-ch*z)/2;
      ctx.drawImage(img,cropX,cropY,cw,ch,dx,dy,cw*z,ch*z);
      for(const [left,up,s] of [[x,y,scale],[dx-cropX*z,dy-cropY*z,z]]) {
        for(const [line,stroke] of [[7,'#171916'],[4,color]]) {
          ctx.lineWidth=line;
          ctx.strokeStyle=stroke;
          ctx.strokeRect(left+l*s,up+t*s,sw*s,sh*s);
        }
      }
    }
    type(f.source+'  ·  '+f.credit,50,576,23,paper,1180);
    type(f.license+'  ·  '+f.license_url+'  ·  '+(mark?'Annotated crop':'Scaled')+
      (f.modification?'  ·  '+f.modification:''),50,613,21,muted);
    type(f.source_url,50,648,20,muted);
    type(label+'  /  Still photograph only. Recording availability unknown.',50,689,22,paper);
  }

  function link(text,url) {
    const a=document.createElement('a');
    a.textContent=text;
    a.href=url;
    a.target='_blank';
    a.rel='noopener noreferrer';
    return a;
  }
  function render() {
    const scene=scenes.filter(s=>at>=s.start).pop();
    rectangle(0,0,1280,720,ink);
    rectangle(50,39,12,12,orange);
    type('Sightline   /   '+$('mode').textContent,78,54,25);
    type('0'+(scenes.indexOf(scene)+1)+'   /   0'+scenes.length,1134,54,23,muted,96);
    if(scene.f) evidence(scene);
    else stats(scene);
    rectangle(0,714,1280*at/duration,6,orange);
    $('seek').value=at;
    $('time').textContent=clock(at)+' / '+clock(duration);
    if(scene===selected) return;
    selected?.button.removeAttribute('aria-current');
    selected=scene;
    scene.button.setAttribute('aria-current','step');
    const {f}=scene;
    $('caption').replaceChildren(scene.detail);
    if (f) $('caption').append(document.createElement('br'),link(f.source,f.source_url),
      ' · '+f.credit+' · ',link(f.license,f.license_url),f.modification?' · '+f.modification:'');
    else $('caption').append(' '+scene.stats.map(([n,l])=>l+' '+n).join(' · '));
    if (f) $('caption').append(document.createElement('br'),
      link('Inspect original in Review →','/?'+new URLSearchParams({run,frame:f.id})));
    canvas.setAttribute('aria-label',[scene.title,scene.label].filter(Boolean).join(', '));
  }

  function play(on) {
    cancelAnimationFrame(raf);
    playing=on;
    $('play').textContent=on?'Pause':at>=duration?'Replay':'Play';
    if(on) {
      if(at>=duration) at=0;
      started=performance.now()-at*1000;
      tick();
    }
  }
  function tick() {
    at=Math.min(duration,Math.max(0,(performance.now()-started)/1000));
    render();
    if(at<duration) raf=requestAnimationFrame(tick);
    else {
      play(false);
      if(recorder?.state==='recording') recorder.stop();
    }
  }
  function seek(t) {
    at=t;
    render();
    play(playing);
  }
  $('play').onclick=()=>play(!playing);
  $('restart').onclick=()=>{at=0;play(true);};
  $('seek').oninput=e=>seek(+e.target.value);

  function close(message) {
    closed=true;
    clearInterval(poll);
    play(false);
    if(recorder?.state==='recording') recorder.stop();
    $('player').hidden=$('limit').hidden=$('save').hidden=true;
    $('fallback').hidden=false;
    $('notice').textContent=message;
    rectangle(0,0,1280,720,ink);
    $('caption').replaceChildren();
    $('chapters').replaceChildren();
    scenes=[];
    selected=null;
  }
  async function current() {
    try {
      if(!closed && JSON.stringify(await snapshot())===revision) return !closed;
    } catch {}
    close('The search changed or is unavailable. Load the current briefing to continue.');
    return false;
  }
  function lock(on,message) {
    for(const button of document.querySelectorAll('button,input')) button.disabled=on;
    $('notice').textContent=message;
  }
  function failed() {
    recorder?.stream.getTracks().forEach(t=>t.stop());
    recorder=null;
    if(!closed) lock(false,'Video export interrupted. Keep this tab visible and try again.');
  }
  $('save').onclick=async()=>{
    lock(true,'Checking the search…');
    play(false);
    if(!await current()) return;
    let stream;
    try {
      if(document.hidden) return failed();
      stream=canvas.captureStream(24);
      const job=new MediaRecorder(stream,{mimeType:format,videoBitsPerSecond:4500000});
      recorder=job;
      const chunks=[];
      job.ondataavailable=e=>{ if(e.data.size) chunks.push(e.data); };
      job.onerror=failed;
      job.onstop=async()=>{
        stream.getTracks().forEach(t=>t.stop());
        if(closed || job!==recorder) return;
        if(!chunks.length || at<duration) return failed();
        if(!await current() || recorder!==job) return;
        const file=new Blob(chunks,{type:job.mimeType});
        const a=document.createElement('a');
        a.href=URL.createObjectURL(file);
        a.download='sightline-'+(runMode==='sample'?'practice':'briefing')+(format.includes('mp4')?'.mp4':'.webm');
        document.body.append(a);
        a.click();
        a.remove();
        setTimeout(()=>URL.revokeObjectURL(a.href),60000);
        recorder=null;
        lock(false,'Video ready. Check your browser downloads.');
      };
      lock(true,'Recording in this tab for '+duration+' seconds. Keep the tab visible.');
      at=0;
      render();
      job.start();
      play(true);
    } catch {
      stream?.getTracks().forEach(t=>t.stop());
      failed();
    }
  };
  document.addEventListener('visibilitychange',()=>{
    if(document.hidden && recorder) {
      play(false);
      failed();
    } else if(!document.hidden && revision) current();
  });

  let runMode;
  async function init() {
    try {
      const state=await snapshot();
      runMode=state.sample?'sample':'live';
      $('mode').textContent=state.sample?'Practice photos · sample only':'Case review · public stills';
      if(state.running) {
        $('notice').textContent='Waiting for this search to finish…';
        setTimeout(init,1500);
        return;
      }
      revision=JSON.stringify(state);
      $('notice').textContent='Preparing the photographs…';
      const ready=await compose(state);
      if(!await current()) return;
      if(!ready) return close('No eligible public photographs available. This does not rule out cameras. '+state.business);
      $('notice').textContent='';
      $('player').hidden=$('limit').hidden=false;
      $('save').hidden=!format;
      $('support').textContent=format?'Silent video · 720p · '+(format.includes('mp4')?'MP4':'WebM')+' · Recorded locally':
        'Video download is unavailable in this browser. Playback still works.';
      $('seek').max=duration;
      render();
      play(!matchMedia('(prefers-reduced-motion: reduce)').matches);
      poll=setInterval(current,3000);
    } catch {
      close('This search is unavailable. Load the current briefing to continue.');
    }
  }
  init();
})();
