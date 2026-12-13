(() => {
  let promise;
  window.osmFallback = point => {
    const root=document.getElementById('locationMap');
    // The main map may be temporarily hidden behind the 3D buildings view.
    if (!point || !root || root.querySelector('iframe')) return;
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
      window.gm_authFailure=()=>{
        // Authentication can fail after the script callback. The active map
        // owns its location, which can differ from the loader's config.
        window.dispatchEvent(new Event('locationmapauthfailure'));
        reject(Error('Google Maps access denied'));
      };
      const script=document.createElement('script');
      script.src='https://maps.googleapis.com/maps/api/js?'+new URLSearchParams({
        key:config.browser,v:'weekly',loading:'async',callback:'locationMapReady',auth_referrer_policy:'origin'});
      script.async=true;script.onerror=reject;document.head.append(script);
      setTimeout(reject,9000);
    });
  })();
})();

(() => {
  let loading;
  window.loadMapLibre = () => loading ||= (async()=>{
    const base='/replay/maplibre-gl.';
    const css=document.createElement('link');
    css.rel='stylesheet';css.href=base+'css';
    css.integrity='sha384-mnM9NG1099tBMNxdDQNDKIxYcn/fmqQXFJvbT5l1MsrWvzfxBEffceBsw75/cW2R';
    const js=document.createElement('script');
    js.src=base+'js';
    js.integrity='sha384-dt9BP/zK/F+ckxCbTaPJKaoaed3mhffZKtoJRHz+HmNm0Iijpw0LJrEdCfwA/O8A';
    await Promise.all([css,js].map(asset=>new Promise((resolve,reject)=>{
      asset.crossOrigin='anonymous';asset.referrerPolicy='no-referrer';
      asset.onload=resolve;asset.onerror=reject;
      document.head.append(asset);setTimeout(reject,12000);
    })));
    return window.maplibregl;
  })();
})();
