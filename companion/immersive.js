(() => {
  const el=id=>document.getElementById(id);
  const message=text=>{el('message').textContent=text;};
  const id=new URLSearchParams(location.search).get('run');
  let current, resource, promise, serial=0;
  const config=async()=>{
    const response=await fetch('/api/immersive',{cache:'no-store'});
    if(!response.ok)throw Error();
    return response.json();
  };
  function clear(){
    serial++;
    window.clearPano?.(el('pano'));
    el('pano').replaceChildren();
    el('earth3d').replaceChildren();
    if(resource)URL.revokeObjectURL(resource);
    resource=null;el('still').removeAttribute('src');el('still').hidden=true;
  }
  function stop(){
    clear();current=null;el('controls').hidden=true;el('pair').value='';
    message('Start a live search, then open Street & 3D from Review.');
  }
  async function active(){
    if(!current)return false;
    try{if((await config()).id===current.id)return true;}catch{}
    stop();return false;
  }
  function maps(){
    if(promise)return promise;
    return promise=new Promise((resolve,reject)=>{
      const api=document.createElement('script');
      window.viewerReady=resolve;
      window.gm_authFailure=()=>{
        clear();message('Google denied access. Check the website restriction, billing and Maps JavaScript API.');reject();
      };
      api.src='https://maps.googleapis.com/maps/api/js?'+new URLSearchParams({
        key:current.browser,v:'weekly',loading:'async',callback:'viewerReady',auth_referrer_policy:'origin'});
      api.async=true;api.onerror=reject;document.head.append(api);
      setTimeout(reject,14000);
    });
  }
  async function open(earth){
    if(!await active()||!current.browser)return;
    clear();const request=serial;
    message('Loading Google Maps…');
    try{
      await maps();
      if(request!==serial)return;
      message('Google Maps · Reference only');
      if(earth)await window.showEarth(current.point,el('earth3d'));
      else await window.showPano(current.point,el('pano'));
    }catch{if(request===serial)message('Interactive imagery unavailable. Try Google Maps or the individual view.');}
  }
  el('panorama').onclick=()=>open(false);
  el('aerial').onclick=()=>open(true);
  ['N','NE','E','SE','S','SW','W','NW'].forEach((n,i)=>el('heading').add(new Option(n+' · '+45*i+'°',String(45*i))));
  el('stillForm').onsubmit=async event=>{
    event.preventDefault();
    if(!await active()||el('look').disabled)return;
    clear();const request=serial;
    el('look').disabled=true;el('feedback').textContent='Requesting one image…';
    try{
      const res=await fetch('/api/street-frame',{method:'POST',headers:{'Content-Type':'application/json'},
        cache:'no-store',body:JSON.stringify({run_id:current.id,code:el('pair').value,
          heading:Number(el('heading').value),pitch:Number(el('pitch').value)})});
      if(!res.ok)throw Error((await res.json()).error);
      if(res.headers.get('content-type')!=='image/jpeg')throw Error();
      const blob=await res.blob();
      if(request!==serial||!await active())return;
      resource=URL.createObjectURL(blob);el('still').src=resource;el('still').hidden=false;
      el('feedback').textContent='Google Street View · Orientation only. Capture date unknown.';
    }catch(e){if(request===serial)el('feedback').textContent=e.message||'Image unavailable.';}
    finally{el('look').disabled=false;}
  };
  config().then(s=>{
    if(!s.point || id&&id!==s.id)return stop();
    current=s;
    const center=encodeURIComponent(s.point.lat+','+s.point.lng);
    const base='https://www.google.com/maps/@?api=1&map_action=';
    el('maps').href=base+'pano&viewpoint='+center;
    el('sat').href=base+'map&basemap=satellite&zoom=19&center='+center;
    el('controls').hidden=false;
    el('panorama').disabled=el('aerial').disabled=!s.browser;
    el('setup').hidden=!!s.browser;el('single').open=!s.browser;
    message('Choose a view for the active case.');
    setInterval(active,3500);
  }).catch(stop);
  addEventListener('pagehide',stop);
  addEventListener('pageshow',e=>{if(e.persisted)location.reload();});
})();
