// Pin Replay to one run. Only deliberate button clicks can start a map provider.
(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const demoPoint={lat:40.74847,lng:-73.98455};
  const validID=id=>typeof id==='string' && /^[a-f0-9]{16}$/.test(id);
  const validPoint=p=>p && Number.isFinite(p.lat) && Number.isFinite(p.lng) &&
    Math.abs(p.lat)<=85.0511 && Math.abs(p.lng)<=180;

  window.createReplayLocation=hooks=>{
    const runs=new URLSearchParams(location.search).getAll('run');
    const mission=!runs.length && new URLSearchParams(location.search).get('example')==='mission';
    const samplePoint=mission?{lat:37.765062,lng:-122.419694}:demoPoint;
    const label=mission?'16th & Mission, San Francisco':'Manhattan demo';
    const scene=$('scene');
    const external=document.createElement('button');
    external.type='button';
    external.hidden=true;
    external.textContent='Nearby Street View ↗';
    external.title='Open the search point in Google Maps. The panorama location may differ.';
    external.className='external-pano';
    $('providerNotice').after(external);
    let googleUnavailable=false;
    let run=runs[0], point, demo=false, configured=false, stale=false, timer, checking;
    let sequence=0, loading=false, surface, mode='', observer, match, model, reason='';
    let offline=false, suspended=false;
    const linked=()=>!!point && !stale && !suspended;
    external.onclick=()=>{
      if(!linked() || loading || (surface && mode!=='globe'))return;
      const url=nearbyStreetURL(point,point);
      if(url)window.open(url,'_blank','noopener,noreferrer');
    };
    const ready=()=>!!match && !!surface && mode==='city';
    function renderUI(){
      const loaded=!!surface;
      const mapped=mode==='city' && loaded;
      const matched=ready();
      $('mapPrompt').hidden=loaded;
      $('mapBar').hidden=!loaded;
      document.querySelector('.titlebar h1').textContent=mode==='globe'?'Explore camera angles':'Junction replay';
      $('mapKind').textContent=demo?label:'Case location';
      $('loadOffline').hidden=mission || !demo || stale || loading;
      $('loadOffline').disabled=mission || !linked() || !demo || loading;
      $('loadMap').classList.toggle('primary',mission||!demo);
      $('loadMap').disabled=!linked() || loading;
      $('loadGoogle').disabled=!linked() || loading || !configured;
      $('loadGoogle').title=configured?'':'A Google Maps browser key is required.';
      $('loadMap').hidden=stale || loading;
      $('loadGoogle').hidden=!configured || googleUnavailable || stale || loading;
      // Some Maps versions draw a referrer error without dispatching gmp-error.
      // Always offer the independent link without relying on provider events.
      if(mode==='globe')$('changeMap').before(external);
      else $('providerNotice').after(external);
      external.hidden=!linked() || loading || mapped;
      $('cancelMap').hidden=!loading;
      $('providerNotice').hidden=stale;
      $('returnReview').hidden=!stale;
      $('contextLinks').hidden=!linked() || demo;
      document.querySelector('.stamp').hidden=!mapped;
      $('stampText').textContent=(offline?'Offline demo · ':demo?'Demo · ':'')+(matched?'Illustrative replay':'Map only');
      $('frameInfo').hidden=!matched;
      document.querySelector('.views').hidden=!mapped;
      for(const button of document.querySelectorAll('[data-view]')){
        button.disabled=!matched && ['driver','other'].includes(button.dataset.view);
      }
      document.querySelector('.controls').hidden=!matched;
      $('mapStatus').classList.toggle('unmatched',mapped && !matched);
      if(loaded) $('mapStatus').textContent=mapped
        ? matched?'Mapped junction · '+Math.round(match.offset)+' m from '+(demo?'demo':'search')+' point. Drag to pan. Right-drag to rotate.':
          'No matching junction within 35 m for these headings and speeds. Check the approaches or inspect the map without paths.'
        :(demo?label+' · ':'')+'Google location reference · Estimated viewpoints only.';
      reason=loading?'Loading the selected map…':stale?'Open the current search to continue.':
        mapped && !matched?'A matching road junction is required for playback.':
        mode==='globe'?'The reference view has no simulated paths.':'Load the 3D map to review the paths.';
      hooks.changed();
    }
    function clear(){
      sequence++;
      loading=false;
      offline=false;
      observer?.remove();
      observer=null;
      surface?.remove();
      surface=match=null;
      mode='';
      scene.replaceChildren();
      scene.hidden=true;
    }
    function stop(message,changed=true){
      clearTimeout(timer);
      const first=!stale;
      stale=true;
      clear();
      demo=false;
      point=null;
      $('mapTitle').textContent=message;
      $('mapMessage').textContent='Open Replay again from Review to use the current location.';
      $('contextStatus').textContent=message;
      for(const id of ['contextCity','contextStreet'])$(id).removeAttribute('href');
      if(first && changed)hooks.reset();
      renderUI();
    }
    function prompt(message){
      $('mapTitle').textContent=mission?label:demo?'Fifth Avenue & West 34th Street':'Replay this location in 3D';
      $('mapMessage').textContent=message || (demo?'Explore a sample crossing on mapped streets.':'Check both approaches against roads near the search point.');
      $('loadMap').textContent=demo?'Online map':'Load 3D map';
      $('providerNotice').textContent=(demo && !mission?'The offline demo stays local. ':'')+
        'The online map shares this area with OpenFreeMap. Google views share the location with Google.';
      $('loadGoogle').textContent='Google 3D · Camera preview';
      $('contextStatus').textContent=mission?'Public example at 16th and Mission. Your current search is unchanged.':demo?'Public demonstration in Manhattan, New York. Start a live search in Review to use your own junction.':
        'Inspect street photos and mapped viewpoints for this search.';
      renderUI();
    }
    async function getConfig(){
      const controller=new AbortController();
      const timeout=setTimeout(()=>controller.abort(),6000);
      try{
        const res=await fetch('/api/immersive',{cache:'no-store',redirect:'error',signal:controller.signal});
        if(!res.ok)throw Error();
        const data=await res.json();
        if(suspended||stale)return false;
        if(!validID(data.id) || (!mission && run!==undefined && run!==data.id)){
          stop('The search changed');
          return false;
        }
        const sample=mission || data.point===null;
        if(!sample && !validPoint(data.point))throw Error();
        const next=sample?samplePoint:data.point;
        if(point && (sample!==demo || point.lat!==next.lat || point.lng!==next.lng)){
          stop('The search location changed');
          return false;
        }
        const first=!point;
        run=data.id;
        configured=!!data.browser;
        point=next;
        demo=sample;
        if(first){
          if(demo)hooks.demo(mission);
          else{
            $('contextCity').href='/views?run='+run+'#openCity';
            $('contextStreet').href='/immersive?run='+run;
          }
          prompt();
        }
        return true;
      }catch{
        if(!suspended && !stale)stop('Cannot verify the active search',false);
        return false;
      }finally{clearTimeout(timeout);}
    }
    function check(){
      if(stale || suspended)return Promise.resolve(false);
      if(!checking)checking=getConfig().finally(()=>{checking=null});
      return checking;
    }
    async function poll(){
      clearTimeout(timer);
      if(await check() && !document.hidden && !suspended && !stale){
        clearTimeout(timer);
        timer=setTimeout(poll,4000);
      }
    }
    function align(){
      if(!surface || mode!=='city')return;
      observer?.remove();
      observer=null;
      match=model && window.matchRoads(point,surface.features,model);
      surface.show(match);
      if(match){
        observer=window.mountObserver($('observerPanel'),surface,match,()=>{
          hooks.pick();
          // A manually rotated overhead view may no longer be straight down.
          surface.map.jumpTo({pitch:0,bearing:0});
        });
      }
      renderUI();
    }
    function fitOnResize(city){
      const container=city.map.getContainer();
      let width=container.clientWidth, height=container.clientHeight;
      city.map.on('resize',()=>{
        if(surface!==city || !container.clientWidth || !container.clientHeight)return;
        // Preserve manual zoom on small resizes. Refit if screen rotation or
        // a layout breakpoint puts part of the five-second route off screen.
        if(Math.abs(width-container.clientWidth)<80 && Math.abs(height-container.clientHeight)<80)return;
        width=container.clientWidth;
        height=container.clientHeight;
        if(match)city.show(match);
      });
    }
    function googleFailed(){
      googleUnavailable=true;
      clear();
      prompt('Google 3D is unavailable here. Try the map or open nearby Street View in a new tab.');
    }
    async function load(kind){
      if(!linked() || loading || surface || (kind==='globe'&&!configured) || (kind==='offline'&&(!demo||mission)))return;
      const ticket=++sequence;
      const active=()=>linked() && ticket===sequence;
      loading=true;
      $('mapMessage').textContent='Checking this search before loading the map…';
      renderUI();
      if(!await check() || !active())return;
      const host=document.createElement('div');
      host.className='providerHost';
      scene.replaceChildren(host);
      scene.hidden=false;
      offline=kind==='offline';
      $('mapMessage').textContent=kind==='globe'?'Loading Google 3D…':offline?'Loading the bundled map…':'Loading roads and buildings…';
      try{
        const result=kind==='globe'?await window.createReplayGlobe(host,point,active,googleFailed,mission?{example:'mission'}:demo?null:{run}):
          await window.createReplayCity(host,point,{offline});
        if(!active() || !await check() || !active()){
          result.remove();
          return;
        }
        loading=false;
        mode=kind==='globe'?'globe':'city';
        surface=result;
        if(mode==='city'){
          fitOnResize(result);
          align();
        }else renderUI();
      }catch(error){
        if(!active())return;
        if(kind==='globe')return googleFailed();
        clear();
        prompt(kind==='offline'?'The bundled map could not load. Check the local files and WebGL support.':
          'Map unavailable. Check your connection and WebGL support, then try again.');
      }
    }
    $('loadMap').onclick=()=>load('city');
    $('loadOffline').onclick=()=>load('offline');
    $('loadGoogle').onclick=()=>load('globe');
    $('changeMap').onclick=$('cancelMap').onclick=()=>{ clear();prompt(); };
    document.addEventListener('visibilitychange',()=>{
      if(document.hidden)clearTimeout(timer);else poll();
    });
    window.addEventListener('pagehide',()=>{
      suspended=true;
      clearTimeout(timer);
      clear();
    });
    window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
    // Defer initial callbacks until the controller and fields are ready.
    queueMicrotask(()=>{
      if(runs.length>1 || (runs.length && !validID(run)))stop('Invalid search link');
      else poll();
    });
    return {
      get ready(){return ready()},
      get reason(){return reason||'Checking the current search…'},
      setModel(next){model=next;align()},
      draw(t,nextView){
        if(mode!=='city' || !surface)return;
        surface.draw(t,nextView);
        observer?.draw(t);
      }
    };
  };
})();
