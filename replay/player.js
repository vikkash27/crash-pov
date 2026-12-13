'use strict';

(() => {
  const $ = id => document.getElementById(id);
  const canvas=$('scene');
  const directions={N:'North',E:'East',S:'South',W:'West'};
  const views={orbit:'3D map',driver:'Chase A',overhead:'Overhead',other:'Chase B'};
  const fields=['aDir','aMph','bDir','bMph'];
  const start=-5, preview=-2.2;
  let model, t=preview, view='orbit', playing=false, fromPreview=true;
  let frameId=0, last=0, draft=false, applied='';
  let replay,edited=false;
  const warnings=new Set();
  const provenance={};
  let relativeTurn=0;

  function buildEditor(){
    const options=Object.keys(directions).map(key=>'<option value="'+key+'">'+directions[key]+'</option>').join('');
    $('drivers').innerHTML=['a','b'].map(id=>{
      const title='Driver '+id.toUpperCase();
      return '<section class="driver" aria-label="'+title+'">'+
        '<div class="driverHead"><i class="key '+id+'"></i><h3>'+title+'</h3></div>'+
        '<div class="fields"><label>Heading<select id="'+id+'Dir" aria-label="'+title+' heading" aria-describedby="'+id+'DirSource">'+options+'</select>'+
        '<small id="'+id+'DirSource"></small></label>'+
        '<label>Speed (mph)<input type="number" min="1" max="60" step="1" required autocomplete="off" inputmode="numeric" id="'+id+'Mph" aria-label="'+title+' speed in mph" aria-describedby="'+id+'MphSource">'+
        '<small id="'+id+'MphSource"></small></label></div></section>';
    }).join('');
    for(const key of fields)$(key).addEventListener('input',()=>adjust(key));
  }

  function source(key,kind){
    provenance[key]=kind;
    const info=$(key+'Source');
    info.textContent=kind;
    info.className=kind.toLowerCase();
    $(key).classList.toggle('assumedField',kind==='Assumed');
  }
  function showWarnings(){
    const messages=[...warnings];
    if(fields.some(key=>provenance[key]==='Assumed'))messages.push('Check the highlighted assumptions.');
    if(draft)messages.unshift('The preview still shows the previous settings. Apply your description to update it.');
    $('warning').textContent=messages.join(' ');
    $('warning').hidden=!messages.length;
  }
  function readWarnings(){
    warnings.clear();
    if(model.warning)warnings.add(model.warning.replace('The sketch','The direction editor'));
    const text=applied.toLowerCase().replace(/[–—−‑]/g,'-').replace(/[’‘]/g,"'").replace(/\s+/g,' ');
    const noContact=/\b(?:near[ -]?miss\w*|close call|missed|avoided|(?:almost|nearly|narrowly) (?:an? )?(?:hit|struck|colli\w*|crash\w*|impact|touch\w*|clip\w*|rear[ -]?end\w*)|no (?:actual )?(?:contact|impact|collision|crash)|(?:never|not|didn't|didnt) (?:actually )?(?:touch(?:ed)?|hit|collide[d]?|crash(?:ed)?|ma(?:ke|de) contact)|without (?:touching|hitting|colliding|contact|making contact))\b/.test(text);
    const unsupported=/perpendicular|unsupported|straight paths|stationary/i.test(model.warning) ||
      /\b(?:rear[ -]?end\w*|from behind|head[ -]?on|side[ -]?swip\w*|turn\w*|roundabout|merg\w*|parked|brak\w*|stopped|overtak\w*|revers\w*)\b/.test(text);
    if(noContact||unsupported){
      const reason=noContact?'This replay cannot show a near miss.':'This replay cannot represent the described maneuver.';
      warnings.add(reason+' The paths meet at 0 s by design.');
    }
    // Preserve the relative turn only when the parser resolved both headings.
    const compass='NESW';
    relativeTurn=!model.assumed.includes('bDir')&&/\b(?:(?:from|out of) (?:my |our |the )?(?:left|right)|(?:left|right)[ -]to[ -](?:left|right))\b/.test(text)
      ?(compass.indexOf(model.bDir)-compass.indexOf(model.aDir)+4)%4:0;
  }
  function syncGate(){
    const valid=$('aMph').validity.valid&&$('bMph').validity.valid;
    const locked=draft||!valid||!replay?.ready;
    $('reviewed').disabled=locked;
    if(locked)$('reviewed').checked=false;
    const accepted=!locked&&$('reviewed').checked;
    $('play').disabled=!accepted;
    $('play').classList.toggle('playing',playing);
    $('play').querySelector('span').textContent=playing?'Pause':t===0?'Replay':fromPreview?'Play 5 s':'Play';
    $('gate').textContent=draft?'Apply the description before reviewing.':
      !valid?'Enter whole speeds from 1 to 60 mph.':
      !replay?.ready?(replay?.reason||'Checking the current search…'):
      accepted?'Playback enabled.':'Review the assumptions to enable Play.';
    $('gate').classList.toggle('ready',accepted);
    $('reviewLink').hidden=accepted||!replay?.ready;
  }
  function restrictHeading(changed){
    const vertical=key=>'NS'.includes(key);
    for(const option of $('bDir').options)option.disabled=vertical(option.value)===vertical(model.aDir);
    const compass='NESW';
    const relative=changed==='aDir'&&provenance.bDir!=='Edited'&&/\b(?:left|right|side)\b/i.test(applied);
    if(relative){
      if(relativeTurn)model.bDir=compass[(compass.indexOf(model.aDir)+relativeTurn)%4];
      warnings.add('A’s heading changed. Review B’s direction relative to A.');
    }
    if(vertical(model.aDir)===vertical(model.bDir)){
      model.bDir=compass[(compass.indexOf(model.aDir)+1)%4];
      warnings.add('B’s direction changed to keep the paths perpendicular. Check both headings.');
    }else if(!relative)return;
    $('bDir').value=model.bDir;
    source('bDir','Assumed');
  }
  function apply(){
    pause();
    applied=$('description').value;
    draft=false;
    model=window.parseCrossing(applied);
    for(const key of fields){
      $(key).disabled=false;
      $(key).value=model[key];
      source(key,model.assumed.includes(key)?'Assumed':'Inferred');
    }
    readWarnings();
    restrictHeading();
    restartPreview();
  }
  function restartPreview(){
    $('reviewed').checked=false;
    showWarnings();
    fromPreview=true;
    t=preview;
    replay.setModel(model);
    draw();
    syncGate();
  }
  function adjust(key){
    edited=true;
    pause();
    if(key.endsWith('Mph')){
      if($(key).validity.valid)model[key]=$(key).valueAsNumber;
    }else{
      model[key]=$(key).value;
      if(key==='bDir')relativeTurn=0;
      restrictHeading(key);
    }
    source(key,'Edited');
    restartPreview();
  }
  function updateDraft(){
    edited=true;
    pause();
    $('reviewed').checked=false;
    draft=$('description').value!==applied;
    for(const key of fields)$(key).disabled=draft;
    showWarnings();
    syncGate();
  }

  function draw(){
    if(!model)return;
    replay.draw(t,view);
    const driver=view==='driver'?'a':'b';
    const summary=view==='overhead'||view==='orbit'?views[view]+' · A '+model.aMph+' / B '+model.bMph+' mph':
      views[view]+' · '+directions[model[driver+'Dir']]+'bound · '+model[driver+'Mph']+' mph';
    if($('frameInfo').textContent!==summary){
      $('frameInfo').textContent=summary;
    }
    const seconds=Math.abs(t).toFixed(2);
    $('time').value=String(t);
    $('track').value=t-start;
    $('readout').textContent=(t<-.005?'−':'')+seconds+' s';
    document.querySelector('.contact').textContent=t===0?'assumed contact':'to assumed contact';
    $('time').setAttribute('aria-valuetext',t===0?'Assumed contact':seconds+' seconds before assumed contact');
    if(replay.ready)canvas.setAttribute('aria-label','Simulated approach. '+summary+'. A travels '+directions[model.aDir]+' at '+model.aMph+' mph. B travels '+directions[model.bDir]+' at '+model.bMph+' mph.');
    else canvas.removeAttribute('aria-label');
  }
  function pause(){
    if(frameId)cancelAnimationFrame(frameId);
    frameId=0;
    playing=false;
    syncGate();
  }
  function advance(now){
    if(!playing)return;
    t=Math.min(0,t+Math.max(0,now-last)/1000*Number($('rate').value));
    last=now;
    draw();
    if(t>=0)pause();
    else frameId=requestAnimationFrame(advance);
  }
  function togglePlayback(){
    if(playing){pause();return}
    syncGate();
    if($('play').disabled)return;
    if(t===0||fromPreview)t=start;
    fromPreview=false;
    playing=true;
    last=performance.now();
    draw();
    syncGate();
    frameId=requestAnimationFrame(advance);
  }

  function selectView(next){
    view=next;
    for(const choice of document.querySelectorAll('[data-view]'))choice.setAttribute('aria-pressed',choice.dataset.view===view);
    draw();
  }
  buildEditor();
  replay=window.createReplayLocation({
    changed(){
      $('reviewed').checked=false;
      pause();
      if(!replay.ready && (view==='driver'||view==='other'))selectView('orbit');
      else draw();
    },
    pick(){pause();selectView('overhead')},
    demo(mission){
      if(edited)return;
      $('description').value=mission?'Driver A traveled north at 22 mph. Driver B traveled east at 18 mph.':'Driver A traveled south at 25 mph. Driver B traveled east at 18 mph.';
      apply();
    },
    reset(){
      $('description').value='';
      apply();
    }
  });
  $('description').addEventListener('input',updateDraft);
  $('apply').onclick=apply;
  $('reviewed').onchange=()=>{
    if(!$('reviewed').checked)pause();
    syncGate();
    if($('reviewed').checked&&window.matchMedia('(max-width:850px)').matches){
      $('play').focus({preventScroll:true});
      $('scene').closest('.viewer').scrollIntoView({block:'start'});
    }
  };
  $('play').onclick=togglePlayback;
  $('reset').onclick=()=>{
    pause();
    fromPreview=false;
    t=start;
    draw();
    syncGate();
  };
  $('time').oninput=()=>{
    pause();
    fromPreview=false;
    t=Number($('time').value);
    draw();
    syncGate();
  };
  for(const button of document.querySelectorAll('[data-view]')){
    button.onclick=()=>selectView(button.dataset.view);
  }
  $('reviewLink').onclick=()=>{
    const target=draft?$('apply'):!$('aMph').validity.valid?$('aMph'):!$('bMph').validity.valid?$('bMph'):$('reviewed');
    target.focus({preventScroll:true});
    $('editor').scrollIntoView({block:'start'});
  };
  document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()});
  window.addEventListener('pagehide',pause);
  apply();

})();
