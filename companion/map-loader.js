(() => {
  let promise;
  window.osmFallback = point => {
    const root=document.getElementById('locationMap');
    if (!point || !root || root.hidden || root.querySelector('iframe')) return;
    const {lat,lng}=point;
    const dx=.0018/Math.max(.05, Math.cos(lat*Math.PI/180));
    const url=new URL('https://www.openstreetmap.org/export/embed.html');
    url.searchParams.set('bbox',[lng-dx,lat-.0018,lng+dx,lat+.0018].join(','));
    url.searchParams.set('layer','mapnik');
    url.searchParams.set('marker',lat+','+lng);
    const frame=document.createElement('iframe');
    frame.src=url;frame.title='Zoomable OpenStreetMap of the search point';
    frame.referrerPolicy='no-referrer';
    const label=document.createElement('a');
    label.href='https://www.openstreetmap.org/?mlat='+lat+'&mlon='+lng+'#map=19/'+lat+'/'+lng;
    label.target='_blank';label.rel='noopener noreferrer';label.textContent='© OpenStreetMap contributors · Open full map ↗';
    root.replaceChildren(frame,label);
  };
  window.loadGoogleViewer=()=>promise ||= (async()=>{
    const response=await fetch('/api/immersive',{cache:'no-store'});
    const config=await response.json();
    if(!config.browser||!config.point)throw Error('Google Maps unavailable');
    await new Promise((resolve,reject)=>{
      window.locationMapReady=resolve;
      window.gm_authFailure=()=>{window.osmFallback(config.point);reject(Error('Google Maps access denied'));};
      const script=document.createElement('script');
      script.src='https://maps.googleapis.com/maps/api/js?'+new URLSearchParams({
        key:config.browser,v:'weekly',loading:'async',callback:'locationMapReady',auth_referrer_policy:'origin'});
      script.async=true;script.onerror=reject;document.head.append(script);
      setTimeout(reject,9000);
    });
  })();
})();
