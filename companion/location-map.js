// An interactive orientation layer. All evidence stays in the separate photo viewer.
(() => {
  'use strict';
  let active;
  const valid=p=>p&&Number.isFinite(p.lat)&&Number.isFinite(p.lng)&&Math.abs(p.lat)<=90&&Math.abs(p.lng)<=180;
  const node=(tag,cls,text='')=>{
    const el=document.createElement(tag);
    el.className=cls;el.textContent=text;return el;
  };
  const style=node('style','',`
    #locationMap{width:100%;min-width:0;margin:10px auto}
    #locationMap .lm-surface{width:100%;height:clamp(320px,43vh,480px);background:#e4e5df}
    #locationMap .lm-tools{display:flex;flex-wrap:wrap;gap:5px;margin-bottom:8px}
    #locationMap .lm-tools button{font-size:13px;padding:0 10px;min-height:34px}
    #locationMap .lm-tools [aria-pressed=true]{background:#191b19;color:white}
    #locationMap .lm-pin{display:grid;place-items:center;border-radius:50%;background:#166348;color:white;font:600 12px monospace;width:29px;height:29px;border:2px solid white;box-shadow:0 1px 5px #0008}
    #locationMap .lm-selected{background:#ff692f;color:#191b19}
    #locationMap .lm-origin{background:#191b19;border-radius:4px;width:19px;height:19px;transform:rotate(45deg)}
    #locationMap .lm-note{font-size:13px;color:#555b53;margin:6px 0}
    @media print{#locationMap{display:none!important}}
  `);
  document.head.append(style);

  function pins(s){
    const key=JSON.stringify([s.selected,s.frames.map(f=>[f.id,f.lat,f.lng])]);
    if(!s.map||s.key===key)return;
    s.key=key;
    s.note.textContent=s.frames.length?'Numbers mark photo positions. Select one to inspect the photo.':'The dark diamond marks the search point.';
    for(const pin of s.pins)pin.map=null;
    s.pins=[];
    function add(position,title,label,chosen,onClick){
      const marker=new s.Marker({map:s.map,position,title,gmpClickable:!!onClick,
        zIndex:chosen?1000:label?1:999,anchorLeft:'-50%',anchorTop:'-50%'});
      marker.append(node('span','lm-pin'+(!label?' lm-origin':chosen?' lm-selected':''),label));
      if(onClick)marker.addEventListener('gmp-click',onClick);
      s.pins.push(marker);
    }
    add(s.point,'Crash location','',false);
    s.frames.forEach((f,i)=>{
      if(!valid(f))return;
      const number=String(i+1).padStart(2,'0');
      add({lat:f.lat,lng:f.lng},'Select photo '+number,number,f.id===s.selected,()=>{
        if(active===s)s.select(f.id);
      });
    });
  }
  function fallback(s){
    if(active!==s||!s.root.contains(s.surface))return;
    s.failed=true;if(s.plot && s.frames.length)s.plot.hidden=false;
    if(typeof window.osmFallback==='function')window.osmFallback(s.point);
    else {
      s.root.hidden=true;
      if(s.plot)s.plot.open=true;
    }
  }
  async function open(s){
    try{
      await window.loadGoogleViewer();
      if(active!==s||!s.root.contains(s.surface))return;
      const [{Map:GoogleMap},{AdvancedMarkerElement}]=await Promise.all([
        window.google.maps.importLibrary('maps'),window.google.maps.importLibrary('marker')
      ]);
      if(active!==s||!s.root.contains(s.surface))return;
      s.Marker=AdvancedMarkerElement;
      s.map=new GoogleMap(s.surface,{center:s.point,zoom:19,mapTypeId:'hybrid',
        mapId:'DEMO_MAP_ID',mapTypeControl:false,streetViewControl:false,zoomControl:true,
        fullscreenControl:true,clickableIcons:false,gestureHandling:'cooperative'});
      pins(s);
      s.buttons.forEach(b=>b.disabled=false);
      s.display('Satellite');
    }catch{fallback(s)}
  }

  window.renderLocationMap=function(point,frames,selectedId,selectCallback){
    const root=document.getElementById('locationMap');
    if(!root)return;
    const plot=document.getElementById('localPlot');
    const id=valid(point)?point.lat+','+point.lng:'';
    if(active&&active.id===id&&active.root===root){
      if(active.failed||!root.contains(active.surface))return;
      Object.assign(active,{frames,selected:selectedId,select:selectCallback});
      pins(active);
      return active.pending;
    }
    if(active)for(const marker of active.pins)marker.map=null;
    active=null;
    if(!id){root.replaceChildren();root.hidden=true;return}
    const s=active={root,id,plot,point:{lat:point.lat,lng:point.lng},frames,selected:selectedId,select:selectCallback,pins:[],buttons:[]};
    const bar=node('div','lm-tools');
    s.surface=node('div','lm-surface');
    s.earth=node('div','');s.earth.id='earth3d';s.earth.hidden=true;
    s.note=node('p','lm-note','Loading Google Maps…');s.note.setAttribute('role','status');
    s.display=async label=>{
      if(s!==active)return;
      s.mode=label;
      const three=label==='3D',diagram=label==='Diagram';
      if(plot){plot.hidden=!diagram;plot.open=diagram;}
      s.surface.hidden=three;
      s.earth.hidden=!three;
      s.note.hidden=three;
      s.buttons.forEach(b=>b.setAttribute('aria-pressed',String(b.textContent===label)));
      if(three){
        try{if(!s.earth.childElementCount)await window.showEarth(s.point,s.earth)}
        catch{if(s===active)s.earth.textContent='3D view unavailable. Try Satellite.'}
      }else{
        s.map.setMapTypeId(label==='Street'?'roadmap':'hybrid');
      }
    };
    for(const label of ['Satellite','Street','3D']){
      const button=node('button','',label);
      button.type='button';button.disabled=true;
      button.onclick=()=>s.display(label);
      bar.append(button);s.buttons.push(button);
    }
    root.hidden=false;
    root.replaceChildren(bar,s.surface,s.earth,s.note);
    s.pending=open(s);
    return s.pending;
  };
  window.dispatchEvent(new Event('locationmapready'));
})();
