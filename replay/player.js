'use strict';

(() => {
  const $ = id => document.getElementById(id);
  const canvas=$('scene'), context=canvas.getContext('2d');
  const directions={N:'North',E:'East',S:'South',W:'West'};
  const views={driver:'Driver A',overhead:'Overhead',other:'Driver B'};
  const fields=['aDir','aMph','bDir','bMph'];
  const start=-5, preview=-.8;
  let model, t=preview, view='driver', playing=false, fromPreview=true;
  let frameId=0, last=0, draft=false, applied='';
  let width=0, height=0;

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
    const info=$(key+'Source');
    info.textContent=kind;
    info.className=kind.toLowerCase();
    $(key).classList.toggle('assumedField',kind==='Assumed');
  }
  function warn(text){
    $('warning').textContent=text;
    $('warning').hidden=!text;
  }
  function syncGate(){
    const valid=$('aMph').validity.valid&&$('bMph').validity.valid;
    const locked=draft||!valid;
    $('reviewed').disabled=locked;
    if(locked)$('reviewed').checked=false;
    const accepted=!locked&&$('reviewed').checked;
    $('play').disabled=!accepted;
    $('play').classList.toggle('playing',playing);
    $('play').querySelector('span').textContent=playing?'Pause':t===0?'Replay':fromPreview?'Play 5 s':'Play';
    $('gate').textContent=draft?'Apply the description before reviewing.':
      !valid?'Enter whole speeds from 1 to 60 mph.':
      accepted?'Playback enabled.':'Review the assumptions to enable Play.';
    $('gate').classList.toggle('ready',accepted);
    $('reviewLink').hidden=accepted;
  }
  function restrictHeading(){
    const vertical=key=>'NS'.includes(key);
    for(const option of $('bDir').options)option.disabled=vertical(option.value)===vertical(model.aDir);
    if(vertical(model.aDir)!==vertical(model.bDir))return;
    const compass='NESW';
    model.bDir=compass[(compass.indexOf(model.aDir)+1)%4];
    $('bDir').value=model.bDir;
    source('bDir','Assumed');
    warn('B’s direction changed to keep the paths perpendicular. Check both headings.');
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
    const extra=model.assumed.length?'Check the highlighted assumptions.':'';
    warn([model.warning,extra].filter(Boolean).join(' '));
    restrictHeading();
    restartPreview();
  }
  function restartPreview(){
    $('reviewed').checked=false;
    fromPreview=true;
    t=preview;
    draw();
    syncGate();
  }
  function adjust(key){
    pause();
    if(key.endsWith('Mph')){
      if($(key).validity.valid)model[key]=$(key).valueAsNumber;
    }else{
      model[key]=$(key).value;
      restrictHeading();
    }
    source(key,'Edited');
    restartPreview();
  }
  function updateDraft(){
    pause();
    $('reviewed').checked=false;
    draft=$('description').value!==applied;
    for(const key of fields)$(key).disabled=draft;
    warn(draft?'The preview still shows the previous settings. Apply your description to update it.':model.warning);
    syncGate();
  }

  function resize(){
    const rect=canvas.getBoundingClientRect();
    width=rect.width;
    height=rect.height;
    if(width<=0||height<=0)return;
    const dpi=Math.min(2,window.devicePixelRatio||1);
    canvas.width=Math.round(width*dpi);
    canvas.height=Math.round(height*dpi);
    context.setTransform(canvas.width/width,0,0,canvas.height/height,0,0);
    draw();
  }
  function draw(){
    if(!model||width<=0||height<=0)return;
    window.drawScene(context,width,height,{...model,view,t});
    const driver=view==='driver'?'a':'b';
    const summary=view==='overhead'?'Overhead · North up':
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
    canvas.setAttribute('aria-label','Illustration. '+summary+'. A travels '+directions[model.aDir]+' at '+model.aMph+' mph. B travels '+directions[model.bDir]+' at '+model.bMph+' mph.');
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

  buildEditor();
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
    button.onclick=()=>{
      view=button.dataset.view;
      for(const choice of document.querySelectorAll('[data-view]'))choice.setAttribute('aria-pressed',choice===button);
      draw();
    };
  }
  $('reviewLink').onclick=()=>{
    const target=draft?$('apply'):!$('aMph').validity.valid?$('aMph'):!$('bMph').validity.valid?$('bMph'):$('reviewed');
    target.focus({preventScroll:true});
    $('editor').scrollIntoView({block:'start'});
  };
  document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()});
  window.addEventListener('pagehide',pause);
  apply();
  new ResizeObserver(resize).observe(canvas);
  resize();
})();
