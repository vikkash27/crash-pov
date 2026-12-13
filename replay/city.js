// Street geometry comes from OpenFreeMap. The projected vehicles illustrate a scenario.
(() => {
  'use strict';
  const colours=['#43d6ff','#ff8950'];
  const rad=Math.PI/180;
  const limit=(x,a,b)=>Math.max(a,Math.min(x,b));
  const valid=p=>p && Number.isFinite(p[0]) && Math.abs(p[0])<=180 &&
    Number.isFinite(p[1]) && Math.abs(p[1])<=85.0511;
  const zoom=(lat,ppm)=>limit(Math.log2(40075017*Math.cos(lat*rad)*ppm/512),14,21);
  function shift([lng,lat],east,north){
    return [lng+east/(111319.49*Math.cos(lat*rad)),lat+north/111319.49];
  }

  async function bundledSource(origin){
    const res=await fetch('/api/demo-map',{cache:'no-store',redirect:'error',signal:AbortSignal.timeout(6000)});
    if(!res.ok)throw Error('Demo map unavailable.');
    const {ready,source}=await res.json();
    const bounds=source?.bounds;
    if(!ready || source?.type!=='vector' || !Array.isArray(source.tiles) || source.tiles.length!==1 ||
       source.tiles[0]!=='/demo-map/{z}-{x}-{y}.pbf' || !source.attribution ||
       !Array.isArray(bounds) || bounds.length!==4 || !bounds.every(Number.isFinite) ||
       origin[0]<bounds[0] || origin[0]>bounds[2] || origin[1]<bounds[1] || origin[1]>bounds[3]){
      throw Error('Demo map unavailable.');
    }
    return {type:'vector',tiles:[location.origin+source.tiles[0]],bounds,
      minzoom:source.minzoom,maxzoom:source.maxzoom,attribution:source.attribution};
  }

  function style(local){
    const layers=[{id:'night',type:'background',paint:{'background-color':'#1e2835'}}];
    function layer(id,type,sourceLayer,paint,filter,layout){
      const layer={id,type,source:'city','source-layer':sourceLayer,paint};
      if(filter)layer.filter=filter;
      if(layout)layer.layout=layout;
      layers.push(layer);
    }
    const cls=(...values)=>['match',['get','class'],values,true,false];
    const stops=(...s)=>['interpolate',['exponential',2],['zoom'],...s];
    layer('blocks','fill','landuse',{'fill-color':['match',['get','class'],
      ['park','cemetery','grass','recreation_ground'],'#203f3c',
      ['industrial','railway'],'#28303e',['commercial','retail'],'#283443','#24303d']});
    layer('green','fill','landcover',{'fill-color':'#20433f','fill-opacity':.83},cls('wood','grass','scrub'));
    layer('parks','fill','park',{'fill-color':'#20443d','fill-opacity':.6});
    layer('water','fill','water',{'fill-color':'#0e2c46'});
    layer('quays','line','water',{'line-color':'#41708a','line-width':1});
    layer('rail','line','transportation',{'line-color':'#596675','line-width':1.6,'line-dasharray':[4,2]},cls('rail','transit'));
    const major=cls('motorway','trunk','primary','secondary');
    const road=['all',['==',['geometry-type'],'LineString'],['!',cls('rail','transit','aerialway','ferry','path','track','pier')]];
    const width=k=>['case',major,k*1.42,cls('service'),k*.52,k];
    const round={'line-join':'round','line-cap':'round'};
    for(const [id,add,color] of [
      ['curb',4,'#18222d'],['edge',2,'#768392'],
      ['road',0,['case',major,'#536171','#404e60']]
    ])layer(id,'line','transportation',{
      'line-color':color,'line-width':stops(12,1+add*.25,16,['+',width(8),add],20,['+',width(128),add])
    },road,round);
    layer('footways','line','transportation',{'line-color':'#7c8993','line-opacity':.42,
      'line-width':stops(14,.5,19,2.5),'line-dasharray':[2,2]},cls('path','track'));
    layer('centres','line','transportation',{'line-color':'#cad1ce','line-opacity':.44,
      'line-width':stops(14,.35,19,1.6),'line-dasharray':[5,6]},['all',road,['!',cls('service')]]);
    const height=['max',3,['to-number',['get','render_height'],6]];
    const base=['to-number',['get','render_min_height'],0];
    // Compress tall towers so the schematic intersection stays in view.
    const raised=h=>['interpolate',['linear'],h,0,0,12,12,45,22,175,37,450,52];
    const visible=['!=',['get','hide_3d'],true];
    layer('footprints','fill','building',{'fill-color':'#101b27','fill-outline-color':'#465568'},visible);
    layer('blocks-3d','fill-extrusion','building',{
      'fill-extrusion-color':['interpolate',['linear'],height,3,'#415365',18,'#566d81',65,'#71869d',180,'#8e9fb2'],
      'fill-extrusion-height':raised(height),'fill-extrusion-base':raised(['min',base,height]),
      'fill-extrusion-opacity':.87,'fill-extrusion-vertical-gradient':true
    },visible);
    if(!local)layer('street-names','symbol','transportation_name',{
      'text-color':'#f3f7fc','text-halo-color':'#141f2d','text-halo-width':1.8
    },['all',road,['!',cls('service')]],{
      'symbol-placement':'line','symbol-spacing':420,'text-rotation-alignment':'map','text-offset':[0,-1.32],
      'text-pitch-alignment':'viewport','text-keep-upright':true,'text-font':['Noto Sans Regular'],
      'text-field':['coalesce',['get','name_en'],['get','name'],['get','ref'],''],
      'text-letter-spacing':.04,'text-padding':8,'text-max-angle':25,
      'text-size':['interpolate',['linear'],['zoom'],13,11,17,14,20,16]
    });
    return {version:8,...(local?{}:{glyphs:'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf'}),
      sources:{city:local||{type:'vector',url:'https://tiles.openfreemap.org/planet'}},
      light:{anchor:'viewport',position:[1.1,220,38],color:'#e8f4ff',intensity:.55},layers};
  }

  function waitReady(map){
    return new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>done(false),19000);
      function done(ok){
        clearTimeout(timer);
        for(const [name,fn] of Object.entries(events))map.off(name,fn);
        if(ok)resolve();else reject(Error('The 3D street map could not load.'));
      }
      const events={load:()=>done(true),remove:()=>done(false),webglcontextlost:()=>done(false),
        error:e=>{if(!e.tile && e.sourceId==='city')done(false);}};
      for(const [name,fn] of Object.entries(events))map.on(name,fn);
    });
  }

  // Draw in screen space from projected road positions. The minimum size keeps
  // direction legible at city scale. Vehicle icons aren't measured footprints.
  function overlay(canvas,map,origin){
    const ctx=canvas.getContext('2d');
    const project=p=>map.project(p);
    function path(points,fill,stroke,width=1){
      ctx.beginPath();
      for(const [x,y] of points)ctx.lineTo(x,y);
      if(fill){ctx.closePath();ctx.fillStyle=fill;ctx.fill();}
      if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=width;ctx.stroke();}
    }
    function route(line,color){
      const pts=line.map(p=>{const v=project(p);return [v.x,v.y]});
      ctx.save();
      ctx.globalAlpha=.75;
      path(pts,null,'#07121d',6);
      ctx.shadowColor=color;ctx.shadowBlur=8;
      path(pts,null,color,3);
      ctx.restore();
    }
    function body(pos,heading){
      const p=project(pos), angle=heading*rad;
      const q=project(shift(pos,Math.sin(angle)*4.6,Math.cos(angle)*4.6));
      const side=project(shift(pos,Math.cos(angle)*1.95,-Math.sin(angle)*1.95));
      const h=limit(Math.hypot(q.x-p.x,q.y-p.y),29,88);
      const w=limit(Math.hypot(side.x-p.x,side.y-p.y),15,h*.72);
      const direction=Math.atan2(q.y-p.y,q.x-p.x);
      return {p,h,w,direction};
    }
    function car({p,h,w,direction},i,back){
      p={x:p.x-back*Math.cos(direction),y:p.y-back*Math.sin(direction)};
      const color=colours[i];
      ctx.save();
      ctx.translate(p.x,p.y);
      ctx.rotate(direction+Math.PI/2);
      ctx.scale(w/18,h/38);
      ctx.shadowColor='#000b';ctx.shadowBlur=7;ctx.shadowOffsetY=3;
      path([[-6,-19],[6,-19],[9,-15],[9,15],[7,19],[-7,19],[-9,15],[-9,-15]],color,'#071422',1.8);
      ctx.shadowBlur=ctx.shadowOffsetY=0;
      path([[-7,-10],[7,-10],[6,-3],[-6,-3]],'#132c41');
      path([[-6,8],[6,8],[7,13],[-7,13]],'#132c41');
      for(const side of [-1,1]){
        ctx.fillStyle='#153046';ctx.fillRect(side*7.3-1,-5,2,15);
        ctx.fillStyle='#ecffff';ctx.fillRect(side*5-2,-18,4,2.5);
        ctx.fillStyle='#df4530';ctx.fillRect(side*5-2,15,4,2.5);
        ctx.fillStyle=color;ctx.fillRect(side*9-1.6,-6,3.2,2.3);
      }
      path([[-5,-1],[5,-1],[5,6],[-5,6]],'#ffffff45');
      path([[-6,29],[0,24],[6,29]],null,'#0a1320',5);
      path([[-6,29],[0,24],[6,29]],null,color,3);
      ctx.restore();
      return p;
    }
    function tag(p,i,side){
      const x=p.x+side*32,y=p.y-23;
      path([[p.x+side*10,p.y-8],[x,y]],null,colours[i],1.5);
      ctx.beginPath();ctx.arc(x,y,11,0,Math.PI*2);
      ctx.fillStyle=colours[i];ctx.fill();ctx.strokeStyle='#0e1823';ctx.lineWidth=2;ctx.stroke();
      ctx.font='bold 13px system-ui';ctx.textAlign='center';ctx.textBaseline='middle';
      ctx.fillStyle='#071422';ctx.fillText(i?'B':'A',x,y+.5);
    }
    function vehicleCentre(pos,heading,back){
      // Keep the illustrated route beneath the WebGL vehicle. Its ground
      // position is offset from the shared contact reference in metres.
      const angle=heading*rad, dx=Math.sin(angle), dy=Math.cos(angle);
      const ll=shift(pos,-back*dx,-back*dy);
      const p=project(ll), bearing=map.getBearing()*rad;
      const step=project(shift(ll,Math.cos(bearing),-Math.sin(bearing)));
      const lift=Math.sin(map.getPitch()*rad)*Math.hypot(step.x-p.x,step.y-p.y)*1.55;
      const corners=[[-1,-2.35],[1,-2.35],[1,2.35],[-1,2.35]].map(([x,y])=>
        project(shift(ll,x*dy+y*dx,y*dy-x*dx)));
      const xs=corners.map(c=>c.x),ys=corners.map(c=>c.y);
      const x=Math.min(...xs)-1,y=Math.min(...ys)-1-lift;
      ctx.clearRect(x,y,Math.max(...xs)-x+1,Math.max(...ys)-y+1);
      return {x:p.x,y:p.y-lift*.65};
    }
    return (match,positions,three)=>{
      const {clientWidth:w,clientHeight:h}=canvas;
      if(!w||!h)return;
      const ratio=Math.min(devicePixelRatio||1,2);
      if(canvas.width!==Math.round(w*ratio)||canvas.height!==Math.round(h*ratio)){
        canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio);
      }
      ctx.setTransform(ratio,0,0,ratio,0,0);
      ctx.clearRect(0,0,w,h);
      ctx.lineCap=ctx.lineJoin='round';
      const pin=project(origin);
      ctx.beginPath();ctx.arc(pin.x,pin.y,14,0,2*Math.PI);
      ctx.fillStyle='#ffffff1a';ctx.fill();ctx.strokeStyle='#ffffffb0';ctx.lineWidth=1;ctx.stroke();
      path([[pin.x,pin.y-8],[pin.x+8,pin.y],[pin.x,pin.y+8],[pin.x-8,pin.y]],'#fbfdff','#0c1928',2);
      if(!match || !positions)return;
      route(match.a,colours[0]);route(match.b,colours[1]);
      if(three){
        const d=(positions.aHeading-positions.bHeading)*rad;
        const back=2.25+.925*(1+Math.abs(Math.cos(d)))/Math.max(.55,Math.abs(Math.sin(d)));
        const a=vehicleCentre(positions.a,positions.aHeading,back);
        const b=vehicleCentre(positions.b,positions.bHeading,1.05);
        const side=a.x<=b.x?-1:1;
        tag(a,0,side);tag(b,1,-side);
        return;
      }
      // Paths meet at the same reference point. Offset each icon so A's
      // front meets B's side, even at zooms where icons are enlarged.
      const first=body(positions.a,positions.aHeading), second=body(positions.b,positions.bHeading);
      const diff=first.direction-second.direction;
      const gap=(second.w+first.w*Math.abs(Math.cos(diff)))/(2*Math.max(.55,Math.abs(Math.sin(diff))));
      const a=car(first,0,first.h/2+gap);
      const b=car(second,1,second.h/5);
      const side=a.x<=b.x?-1:1;
      tag(a,0,side);tag(b,1,-side);
    };
  }

  window.createReplayCity=async function(root,point,{offline=false}={}){
    const origin=[point?.lng,point?.lat];
    if(!valid(origin))throw Error('This location is outside the map.');
    const pane=document.createElement('div');
    pane.className='replay-city';
    root.replaceChildren(pane);
    const current=()=>root.isConnected && root.contains(pane);
    let map,vehicles,removed=false;
    function remove(){
      if(removed)return;
      removed=true;
      vehicles?.remove();
      map?.remove();
      pane.remove();
    }
    try{
      const local=offline?await bundledSource(origin):null;
      if(!current())throw Error();
      const lib=await window.loadMapLibre();
      if(!current())throw Error();
      const start={center:origin,zoom:zoom(origin[1],2.2),pitch:49,bearing:-25};
      map=new lib.Map({container:pane,style:style(local),...start,maxPitch:72,
        canvasContextAttributes:{antialias:true},
        ...(local?{minZoom:16,maxBounds:local.bounds}:{minZoom:13}),
        maxZoom:21,attributionControl:false,renderWorldCopies:false,fadeDuration:0});
      map.addControl(new lib.AttributionControl({compact:false}),'bottom-right');
      map.addControl(new lib.NavigationControl({visualizePitch:true}),'top-right');
      await waitReady(map);
      if(!current())throw Error();
      const features=map.querySourceFeatures('city',{sourceLayer:'transportation'})
        .filter(f=>['LineString','MultiLineString'].includes(f.geometry.type))
        .map(f=>f.toJSON());
      if(local&&!features.length)throw Error('Missing demo map streets.');
      try{vehicles=await window.createVehicleLayer?.(map)}catch{vehicles=null}
      if(!current())throw Error();
      const canvas=document.createElement('canvas');
      canvas.className='rc-vehicles';
      canvas.setAttribute('aria-hidden','true');
      pane.append(canvas);
      let match=null,positions=null,lastView='',lastTime=-2;
      const paint=overlay(canvas,map,origin);
      const render=()=>{if(!removed)paint(match,positions,!!vehicles)};
      map.on('render',render);
      function overview(flat){
        if(!match)return {...start,...(flat?{pitch:0,bearing:0}:{})};
        const initial=match.at(-5);
        const coords=[initial.a,initial.b,match.center];
        const xs=coords.map(p=>p[0]),ys=coords.map(p=>p[1]);
        const mid=a=>(Math.min(...a)+Math.max(...a))/2;
        const center=[mid(xs),mid(ys)];
        const span=a=>Math.max(...a)-Math.min(...a);
        const w=span(xs)*111319.49*Math.cos(center[1]*rad),h=span(ys)*111319.49;
        const ppm=Math.min(pane.clientWidth/(w+44),pane.clientHeight/(h+44),
          Math.min(pane.clientHeight,pane.clientWidth)/85);
        return {center,zoom:zoom(center[1],ppm),pitch:flat?0:49,bearing:flat?0:-25};
      }
      function draw(t,view='orbit'){
        if(removed)return;
        lastTime=Number.isFinite(t)?limit(t,-5,0):lastTime;
        positions=match?.at(lastTime);
        if(vehicles){
          try{vehicles.update(positions||null)}
          catch{vehicles.remove();vehicles=null}
        }
        const changed=view!==lastView;
        if(positions && (view==='driver'||view==='other')){
          const {a,b,aHeading,bHeading}=positions;
          const pos=view==='driver'?a:b;
          const bearing=view==='driver'?aHeading:bHeading;
          const center=shift(pos,Math.sin(bearing*rad)*9,Math.cos(bearing*rad)*9);
          const preset=changed?{zoom:zoom(pos[1],limit(pane.clientHeight/30,7,20)),pitch:65}:{};
          map.jumpTo({center,bearing,...preset});
        }else if(changed)map.jumpTo(overview(view==='overhead'));
        lastView=view;
        render();
      }
      function show(next){
        if(removed)return;
        match=next || null;
        const view=lastView||'orbit';
        lastView='';
        draw(lastTime,view);
      }
      draw(lastTime);
      return {map,features,remove,show,draw};
    }catch{
      remove();
      throw Error('The 3D street map could not load. Check WebGL and the network connection.');
    }
  };
})();
