// Called only after the user chooses Google 3D. The sketch never drives this camera.
(() => {
  'use strict';
  const unavailable = 'Google 3D could not load. Check browser access, WebGL and the connection.';
  const denied = 'Google Maps denied access. Check the browser key restrictions and billing.';
  let loading, authFailed = false;

  function loadMaps(browser) {
    if (authFailed) throw Error(denied);
    if (window.google?.maps?.importLibrary) return;
    if (loading) return loading;
    // The shared live-only loader requires config.point. A demo has its own point.
    loading = new Promise((resolve, reject) => {
      const script = document.createElement('script');
      const timeout = setTimeout(() => fail(unavailable), 12000);
      function fail(message) {
        clearTimeout(timeout);
        script.remove();
        reject(Error(message));
      }
      window.replayMapsReady = () => {
        clearTimeout(timeout);
        resolve();
      };
      window.gm_authFailure = () => {
        authFailed = true;
        fail(denied);
        window.dispatchEvent(new Event('replay-google-denied'));
      };
      script.async = true;
      script.referrerPolicy = 'strict-origin';
      script.onerror = () => {
        loading = null;
        fail(unavailable);
      };
      script.src = 'https://maps.googleapis.com/maps/api/js?' + new URLSearchParams({
        key: browser, v: 'weekly', loading: 'async', callback: 'replayMapsReady',
        auth_referrer_policy: 'origin'
      });
      document.head.append(script);
    });
    return loading;
  }

  if(typeof window==='undefined')return;
  window.createReplayGlobe = async (root, point, isCurrent, onFailure, context) => {
    const {lat, lng} = point || {};
    if (!Number.isFinite(lat) || !Number.isFinite(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180) {
      throw Error('Choose a valid location for Google 3D.');
    }
    function check() {
      if (!isCurrent()) throw Error('The selected view changed.');
      if (authFailed) throw Error(denied);
    }
    check();
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 6000);
    let browser;
    try {
      const response = await fetch('/api/immersive', {
        cache: 'no-store', redirect: 'error', signal: controller.signal
      });
      if (!response.ok) throw Error();
      ({browser} = await response.json());
    } catch {
      throw Error('The local Google Maps configuration is unavailable.');
    } finally {
      clearTimeout(timeout);
    }
    check();
    if (!browser) throw Error('Google 3D needs a separate website-restricted Maps JavaScript API key.');
    await loadMaps(browser);
    check();
    let deadline, map, Marker;
    const home = {center: {lat, lng}, range: 245, heading: 25, tilt: 54};
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    try {
      const { Map3DElement, MapMode } = await Promise.race([
        window.google.maps.importLibrary('maps3d'),
        new Promise((_, reject) => { deadline = setTimeout(reject, 15000); })
      ]);
      check();
      const start = reduced ? home : {center: {lat, lng}, range: 820, heading: 0, tilt: 15};
      Marker = window.google.maps.maps3d?.Marker3DElement;
      map = new Map3DElement({...start, mode: MapMode.HYBRID});
    } catch {
      check();
      throw Error(unavailable);
    } finally {
      clearTimeout(deadline);
    }

    // Reserve a separate row so controls never cover map credits or links.
    const panel = document.createElement('div');
    panel.style.cssText = 'display:flex;flex-direction:column;height:100%;width:100%;min-width:0';
    map.style.cssText = 'display:block;width:100%;min-height:0;flex:1';
    map.setAttribute('aria-label', 'Google 3D location reference');
    const bar = document.createElement('div');
    bar.style.cssText = 'display:flex;gap:4px;flex-wrap:wrap;justify-content:center;padding:5px;background:#fffefa';
    bar.setAttribute('role', 'group');
    bar.setAttribute('aria-label', 'Google 3D controls');
    panel.append(map, bar);
    let removed = false, orbiting = false, flight, notice;
    const options = {signal: controller.signal};
    function done() {
      orbiting = false;
      orbit.textContent = 'Orbit';
      orbit.setAttribute('aria-pressed', 'false');
    }
    function stop() {
      clearTimeout(flight);
      try { map.stopCameraAnimation?.(); } catch { /* The map may already be detached. */ }
      done();
    }
    function remove() {
      notice?.remove();
      if (removed) return;
      removed = true;
      controller.abort();
      stop();
      panel.remove();
    }
    function fail(message) {
      if (removed) return;
      const visible = isCurrent() && root.contains(panel);
      remove();
      if (visible && onFailure) return onFailure();
      if (visible) {
        notice = document.createElement('p');
        notice.setAttribute('role', 'status');
        notice.textContent = message;
        root.append(notice);
      }
    }
    function action(label, title, handle) {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = label;
      button.title = title;
      button.setAttribute('aria-label', title);
      button.style.cssText = 'padding:0 8px;min-width:32px;min-height:34px;font-size:14px';
      button.addEventListener('click', () => {
        if (!isCurrent()) return remove();
        const wasRunning = orbiting;
        stop();
        try { handle(wasRunning); } catch { fail(unavailable); }
      }, options);
      bar.append(button);
      return button;
    }
    function flyHome() {
      if (reduced || !map.flyCameraTo) Object.assign(map, home);
      else map.flyCameraTo({endCamera: home, durationMillis: 3200});
    }
    action('−', 'Zoom out', () => { map.range = Math.min(5000, map.range * 1.5); });
    action('+', 'Zoom in', () => { map.range = Math.max(35, map.range / 1.5); });
    action('↶', 'Rotate left', () => { map.heading = (map.heading + 330) % 360; });
    action('↷', 'Rotate right', () => { map.heading = (map.heading + 30) % 360; });
    action('Reset', 'Reset location view', flyHome);
    const orbit = action('Orbit', 'Toggle 12-second orbit', wasRunning => {
      if (wasRunning) return;
      map.flyCameraAround({
        camera: {...home, heading: map.heading, range: map.range, tilt: map.tilt},
        durationMillis: 12000, repeatCount: 1
      });
      orbiting = true;
      orbit.textContent = 'Stop';
      orbit.setAttribute('aria-pressed', 'true');
    });
    orbit.hidden = !map.flyCameraAround || !map.stopCameraAnimation;
    done();
    window.addEventListener('replay-google-denied', () => fail(denied), options);
    map.addEventListener('gmp-error', () => fail(unavailable), options);
    map.addEventListener('gmp-animationend', done, options);
    for (const event of ['pointerdown', 'wheel', 'keydown']) {
      map.addEventListener(event, stop, {...options, passive: true});
    }
    root.replaceChildren(panel);
    mountLens({map,context,Marker,panel,stop,home,target:{lat,lng},alive:isCurrent,signal:controller.signal,controls:bar});
    if (!reduced) flight = setTimeout(() => {
      if (!isCurrent() || !root.contains(panel)) return remove();
      try { flyHome(); } catch { Object.assign(map, home); }
    }, 500);

    return {remove, draw() {}, show() {}};
  };
})();

// The reference scene is an illustration. Its controls never write to a case.
// The picked surface altitude comes from a click, not from the search's GPS pin.
function lensPose(base, target, {height=4, yaw=0, fov=50, pitch=0}={}) {
  const valid = p => Number.isFinite(p?.lat) && Math.abs(p.lat) <= 90 &&
    Number.isFinite(p.lng) && Math.abs(p.lng) <= 180;
  if (!valid(base) || !valid(target) || !Number.isFinite(base.altitude) ||
      ![height,yaw,fov,pitch].every(Number.isFinite) || height<1 || height>20 ||
      Math.abs(yaw)>180 || fov<5 || fov>80 || Math.abs(pitch)>45) return null;
  const rad = Math.PI/180;
  const a=base.lat*rad, b=target.lat*rad, d=(target.lng-base.lng)*rad;
  const x=Math.sin(d)*Math.cos(b);
  const y=Math.cos(a)*Math.sin(b)-Math.sin(a)*Math.cos(b)*Math.cos(d);
  const distance=6371008.8*Math.atan2(Math.hypot(x,y),Math.sin(a)*Math.sin(b)+Math.cos(a)*Math.cos(b)*Math.cos(d));
  const bearing=(360+Math.atan2(x,y)/rad)%360;
  // The junction is assumed to be at the same grade as the selected surface.
  const down=Math.atan2(height,distance)/rad;
  return {distance,bearing,down,options:{
    cameraPosition:{lat:base.lat,lng:base.lng,altitude:base.altitude+height},
    heading:(bearing+yaw+360)%360, tilt:Math.min(90,Math.max(0,90-down+pitch)),
    range:Math.hypot(distance,height), roll:0, fov
  }};
}

// Project the search point into the requested rectilinear frustum. This
// only describes angular framing. It says nothing about intervening objects.
function inLensFrame(pose, aspect) {
  if (!pose || !Number.isFinite(aspect) || aspect<=0 || pose.distance<3) return null;
  const rad=Math.PI/180;
  const {tilt,heading,fov}=pose.options;
  const delta=(pose.bearing-heading)*rad;
  const down=pose.down*rad, pitch=(90-tilt)*rad;
  const across=Math.sin(delta)*Math.cos(down);
  const along=Math.cos(delta)*Math.cos(down);
  const depth=along*Math.cos(pitch)+Math.sin(down)*Math.sin(pitch);
  const vertical=along*Math.sin(pitch)-Math.sin(down)*Math.cos(pitch);
  const edge=depth*Math.tan(fov*rad/2);
  return depth>0 && Math.abs(across)<=aspect*edge && Math.abs(vertical)<=edge;
}

function offPose(map, pose) {
  const expected=pose.options;
  const actual=map.cameraPosition;
  const offset=lensPose(expected.cameraPosition,actual);
  if (!offset || ![actual.altitude,map.heading,map.tilt,map.fov].every(Number.isFinite)) return true;
  const yaw=Math.abs((map.heading-expected.heading+540)%360-180);
  return Math.hypot(offset.distance,actual.altitude-expected.cameraPosition.altitude)>1.5 ||
    yaw>2 || Math.abs(map.tilt-expected.tilt)>2 || Math.abs(map.fov-expected.fov)>1 ||
    Math.abs(map.roll || 0)>1;
}

function mountLens({map, context, Marker, panel, stop, home, target, alive, signal, controls}) {
  const root = document.querySelector('.workspace');
  if (!root || !('cameraPosition' in map) || !('fov' in map)) return;
  const tools=document.createElement('section');
  tools.className='lens';
  tools.setAttribute('aria-label','Approximate camera views');
  tools.innerHTML=`
    <div class="lens-top"><h2>Camera preview</h2>
      <div class="lens-slots" role="group" aria-label="Saved positions"></div>
    </div>
    <p class="lens-status" role="status">Place a virtual camera near the search point to estimate the angle from that spot.</p>
    <div class="lens-actions">
      <button class="primary" data-do="place">Place camera</button>
      <button data-do="overview" hidden>Overview</button>
      <button data-do="restore" hidden>Reset aim</button>
      <button data-do="street" hidden>Compare Street View</button>
    </div>
    <div class="lens-feedback" role="status" hidden>
      <span></span><button data-do="return" hidden>Return to position</button>
    </div>
    <div class="lens-inputs" hidden></div>
    <p class="lens-note">Estimated view only. Height starts at the selected surface. Aim assumes level ground. Obstacles can block a point inside the frame. Camera operation and recording are unknown.</p>`;
  const $=name=>tools.querySelector('[data-do="'+name+'"]');
  const slots=tools.querySelector('.lens-slots'), status=tools.querySelector('.lens-status');
  const inputs=tools.querySelector('.lens-inputs');
  const feedback=tools.querySelector('.lens-feedback');
  let updateTimer;
  function assess(){
    if(!active() || mode!=='preview')return;
    const pose=lensPose(view.base,target,view);
    const moved=offPose(map,pose);
    const framed=inLensFrame(pose,map.clientWidth/map.clientHeight);
    feedback.hidden=!moved && framed===null;
    feedback.classList.toggle('warning',moved || !framed);
    feedback.querySelector('span').textContent=moved?'View differs from the requested position or angle.':
      framed?'Search point inside estimated frame':'Search point outside estimated frame';
    $('return').hidden=!moved;
  }
  function scheduleCheck(){
    clearTimeout(updateTimer);
    if(mode==='preview')updateTimer=setTimeout(assess,180);
  }
  for(const type of ['gmp-camerapositionchange','gmp-headingchange','gmp-tiltchange','gmp-fovchange','gmp-rollchange','gmp-steadychange']){
    map.addEventListener(type,scheduleCheck,{signal});
  }
  const resize=new ResizeObserver(scheduleCheck);
  resize.observe(map);
  const markers=[];
  function showMarkers(show) {
    for (const marker of markers)marker.remove();
    markers.length=0;
    if(!show || !Marker)return;
    const lib=window.google.maps.maps3d;
    function add(shape){markers.push(shape);map.append(shape)}
    add(new Marker({position:target,label:'Search point',autofitsCamera:false,sizePreserved:true}));
    for(const p of places){
      const Interactive=lib.Marker3DInteractiveElement;
      const marker=new (Interactive || Marker)({position:p.base,label:'Estimate '+p.name,
        autofitsCamera:false,sizePreserved:true,drawsWhenOccluded:true,zIndex:1100});
      marker.addEventListener('gmp-click',e=>{
        e.stopPropagation();
        if(!active()||mode!=='overview')return;
        view=p;display('preview');apply();
      });
      add(marker);
      const pose=lensPose(p.base,target,p);
      if(!pose||mode!=='overview'||!lib.Polygon3DElement||!window.sightlineFan)continue;
      const path=window.sightlineFan({...p,heading:pose.options.heading},
        map.clientWidth/map.clientHeight,pose.distance);
      if(path.length) add(new lib.Polygon3DElement({path,autofitsCamera:false,
        fillColor:'rgba(33,199,255,0.20)',strokeColor:'#70e1ff',strokeWidth:2}));
    }
  }
  const places=[];
  const defaults={height:4,yaw:0,pitch:0,fov:50};
  const fields=[['height','Height',1,20,.5,' m'],['yaw','Turn',-180,180,1,'°'],['pitch','Tilt adjustment',-35,35,1,'°'],['fov','Vertical field',10,80,1,'°']];
  for(const [key,label,min,max,step,unit] of fields){
    const group=document.createElement('label');
    group.innerHTML=label+' <output></output><input type="range">';
    const input=group.querySelector('input');
    Object.assign(input,{name:key,min,max,step,value:defaults[key]});
    input.setAttribute('aria-label',label);
    input.oninput=()=>{
      if(!view || mode!=='preview')return;
      view[key]=Number(input.value);
      apply();
    };
    inputs.append(group);
  }
  const panoHost=document.createElement('div');
  panoHost.className='lens-pano';
  panoHost.hidden=true;
  panel.append(panoHost);
  let view=null, mode='overview', ticket=0, pano, deadline;
  root.append(tools);
  const photoLayer=window.mountCameraLayer?.({map,tools,context,target,signal,active,stop});
  showMarkers(true);
  function active(){return !signal.aborted && alive() && tools.isConnected;}
  function release(){
    ++ticket;
    clearTimeout(deadline);
    clearTimeout(updateTimer);
    pano?.setVisible(false);
    pano?.unbindAll?.();
    pano=null;
    panoHost.replaceChildren();
    panoHost.hidden=true;
    map.hidden=false;
  }
  function display(next){
    release();
    mode=next;
    photoLayer?.setMode(next);
    feedback.hidden=true;
    showMarkers(next==='overview'||next==='pick');
    controls.hidden=next!=='overview';
    inputs.hidden=next!=='preview';
    $('overview').hidden=next==='overview';
    $('overview').textContent=next==='pano'?'Back to 3D':'Overview';
    $('restore').hidden=next!=='preview';
    $('place').hidden=next==='pano';
    $('place').textContent=next==='pick'?'Cancel':places.length===3?'Move camera':places.length?'Add camera':'Place camera';
    $('street').hidden=next!=='preview';
    slots.replaceChildren();
    for(const p of places) {
      const button=document.createElement('button');
      button.textContent=p.name;
      button.setAttribute('aria-label','View camera '+p.name);
      button.setAttribute('aria-pressed',String(view===p && (next==='preview'||next==='pano')));
      button.onclick=()=>{view=p;display('preview');apply()};
      slots.append(button);
    }
  }
  function overview(){
    stop();
    display('overview');
    Object.assign(map,{...home,fov:35,roll:0});
    status.textContent=places.length?'Blue fans show approximate aim only. Select a letter to return to its angle.':'Place a camera on the map to approximate a view.';
  }
  function apply() {
    if(!active() || !view || mode!=='preview')return;
    stop();
    const pose=lensPose(view.base,target,view);
    if(!pose)return;
    Object.assign(map,pose.options);
    feedback.hidden=true;
    scheduleCheck();
    for(const [key,,,,,unit] of fields){
      const input=inputs.querySelector('[name="'+key+'"]');
      input.value=view[key];
      input.previousElementSibling.value=view[key]+unit;
    }
    status.textContent='Camera '+view.name+' · '+Math.round(pose.distance)+' m to search point · requested heading '+Math.round(pose.options.heading)%360+'° · '+(90-pose.options.tilt).toFixed(1)+'° down.';
  }
  $('overview').onclick=()=>{
    if(mode!=='pano')return overview();
    display('preview');apply();
  };
  $('return').onclick=apply;
  $('restore').onclick=()=>{Object.assign(view,defaults);apply()};
  $('place').onclick=()=>{
    if(mode==='pick')return overview();
    stop();display('pick');
    Object.assign(map,{center:target,range:145,heading:0,tilt:0,roll:0,fov:50});
    status.textContent=(places.length===3?'Move '+view.name+'. ':'')+'Click the pavement below a possible camera, 3–100 m from the centre. Avoid roofs and trees.';
  };
  map.addEventListener('gmp-click',event=>{
    if(!active() || mode!=='pick')return;
    event.preventDefault?.();
    const p=event.position;
    const pose=lensPose(p,target);
    if(!pose || pose.distance<3 || pose.distance>100){
      status.textContent='Choose a mapped surface between 3 and 100 m from the search point.';
      return;
    }
    if(places.length<3){
      view={name:'ABC'[places.length],...defaults};
      places.push(view);
    }
    view.base={lat:p.lat,lng:p.lng,altitude:p.altitude};
    display('preview');apply();
  },{signal});
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape' && mode==='pick')overview();
  },{signal});
  $('street').onclick=async()=>{
    if(!view || mode!=='preview' || !active())return;
    display('pano');
    const seq=ticket;
    const current=()=>active() && seq===ticket;
    const fallback=()=>{
      if(!current())return;
      display('preview');apply();
      status.textContent='No usable outdoor panorama within 25 m, or Google Street View is unavailable. Showing the 3D estimate.';
    };
    deadline=setTimeout(fallback,14000);
    status.textContent='Checking for an outdoor panorama within 25 m…';
    try {
      const lib=await window.google.maps.importLibrary('streetView');
      if(!current())return;
      const {data}=await new lib.StreetViewService().getPanorama({
        location:{lat:view.base.lat,lng:view.base.lng}, radius:25,
        preference:lib.StreetViewPreference.NEAREST,sources:[lib.StreetViewSource.OUTDOOR]
      });
      if(!current())return;
      const coords=data?.location?.latLng?.toJSON();
      const delta=lensPose(view.base,coords);
      if(!delta || delta.distance>25 || !data.location.pano)return fallback();
      const aim=lensPose({...coords,altitude:0},target);
      const heading=aim.distance>1?aim.bearing:lensPose(view.base,target).bearing;
      map.hidden=true;
      panoHost.hidden=false;
      pano=new lib.StreetViewPanorama(panoHost,{
        visible:false,pov:{heading,pitch:0},zoom:1,clickToGo:false,linksControl:false,
        imageDateControl:true,panControl:true,motionTracking:false,motionTrackingControl:false,
        addressControl:true,fullscreenControl:true
      });
      pano.addListener('status_changed',()=>{
        if(!current())return;
        if(pano.getStatus()!=='OK')return fallback();
        clearTimeout(deadline);
        status.textContent='Street View · '+delta.distance.toFixed(1)+' m from proposed camera '+view.name+
          ' · '+(data.imageDate || 'Date unavailable')+'. Ground-level panorama. Drag to look around.';
      });
      pano.setPano(data.location.pano);
      pano.setVisible(true);
    }catch{fallback()}
  };
  signal.addEventListener('abort',()=>{resize.disconnect();release();showMarkers(false);tools.remove();panoHost.remove()},{once:true});
}

// Only call window.open on an explicit click. Google can snap to another
// location, so this link never asserts a distance, recording or match.
function nearbyStreetURL(origin,target) {
  const pose=lensPose({...origin,altitude:0},target);
  if(!pose)return null;
  const params=new URLSearchParams({api:'1',map_action:'pano',viewpoint:
    origin.lat.toFixed(6)+','+origin.lng.toFixed(6)});
  if(pose.distance>1)params.set('heading',String(Math.round(pose.bearing)%360));
  return 'https://www.google.com/maps/@?'+params;
}

if(typeof module==='object')module.exports={lensPose,inLensFrame,offPose,nearbyStreetURL};
