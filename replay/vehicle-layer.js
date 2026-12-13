// Generic passenger vehicles for the illustrative replay, built locally in metres.
// Local axes are right (+x), forward (+y) and up (+z).
(() => {
  'use strict';
  const rad=Math.PI/180, wheelRadius=.334;

  // Bake small details into one draw call per finish, including the rim spokes.
  function batch(T) {
    const positions=[], normals=[], colours=[];
    function add(g,colour,x=0,y=0,z=0){
      const c=new T.Color(colour);
      const {position:p,normal:n}=g.attributes;
      for(let i=0;i<(g.index?.count ?? p.count);i++){
        const j=g.index ? g.index.getX(i) : i;
        positions.push(p.getX(j)+x,p.getY(j)+y,p.getZ(j)+z);
        normals.push(n.getX(j),n.getY(j),n.getZ(j));
        colours.push(c.r,c.g,c.b);
      }
      g.dispose();
    }
    function mesh(material){
      const g=new T.BufferGeometry();
      for(const [k,data] of [['position',positions],['normal',normals],['color',colours]])
        g.setAttribute(k,new T.Float32BufferAttribute(data,3));
      return new T.Mesh(g,material);
    }
    return {add,mesh};
  }

  // Cross-sections describe the changing belt line, shoulders and roof crown.
  function shell(T,sections,topWidth=.82){
    const points=[],indices=[];
    let count;
    sections.forEach(([y,w,bottom,top],i)=>{
      const half=[[.84,0],[.96,.1],[1,.38],[.995,.68],[.965,.82],
        [topWidth,.965],[topWidth*.70,.99],[topWidth*.30,1]];
      const ring=[...half,...half.slice().reverse().map(([x,z])=>[-x,z])];
      count=ring.length;
      ring.forEach(([x,z],j)=>{
        points.push(x*w,y,bottom+z*(top-bottom));
        if(!i)return;
        const a=(i-1)*count+j,b=(i-1)*count+(j+1)%count;
        indices.push(a,a+count,b+count,a,b+count,b);
      });
    });
    const end=points.length/3-count;
    for(let i=1;i<count-1;i++)indices.push(0,i,i+1,end,end+i+1,end+i);
    const g=new T.BufferGeometry();
    g.setAttribute('position',new T.Float32BufferAttribute(points,3));
    g.setIndex(indices);g.computeVertexNormals();
    return g;
  }

  function vehicle(T,paint,hatch){
    const body=new T.Group(), metal=batch(T), glass=batch(T), lamps=batch(T), wheel=batch(T);
    const dark='#101b28', chrome='#cee3ed', rim='#97aaba';
    const box=(sx,sy,sz)=>new T.BoxGeometry(sx,sy,sz);
    const disc=(r,w)=>new T.CylinderGeometry(r,r,w,32).rotateZ(Math.PI/2);
    const trim=(colour,diameter,...points)=>{
      const v=points.map(p=>new T.Vector3(...p));
      for(let i=1;i<v.length;i++){
        const d=v[i].clone().sub(v[i-1]),mid=v[i-1].clone().addScaledVector(d,.5);
        const g=new T.CylinderGeometry(diameter/2,diameter/2,d.length(),8);
        g.applyQuaternion(new T.Quaternion().setFromUnitVectors(new T.Vector3(0,1,0),d.normalize()));
        metal.add(g,colour,mid.x,mid.y,mid.z);
      }
    };
    const roof=hatch?1.54:1.46, rear=hatch?-1.32:-.93;
    metal.add(shell(T,[
      [-2.25,.69,.33,.78],[-2.19,.83,.22,.90],[-1.99,.90,.19,.95],
      [-1.48,.925,.18,.96],[-.45,.916,.17,.93],[.75,.917,.17,.90],
      [1.40,.925,.18,.88],[1.96,.898,.20,.78],[2.18,.81,.23,.68],[2.25,.66,.29,.60]
    ]),paint);
    // Dark glazing beneath a separate painted roof, with distinct rear profiles.
    glass.add(shell(T,[
      [hatch?-2.07:-1.75,.71,.84,.94],[rear-.27,.787,.83,roof-.16],
      [rear,.80,.82,roof-.045],[-.28,.814,.81,roof-.02],[.29,.807,.80,roof-.06],
      [.53,.804,.80,roof-.16],[1.18,.758,.80,.895]
    ],.79),'#17354b');
    metal.add(shell(T,[
      [rear-.13,.65,roof-.104,roof-.047],[rear+.04,.704,roof-.106,roof],
      [-.25,.71,roof-.096,roof+.015],[.285,.688,roof-.125,roof-.018],[.41,.653,roof-.14,roof-.069]
    ],.86),paint);
    for(const s of [-1,1]){
      const p=(x,y,z)=>[s*x,y,z];
      trim(paint,.069,p(.745,1.17,.89),p(.702,.42,roof-.072),p(.68,.24,roof-.039));
      trim(paint,hatch?.115:.125,p(.754,hatch?-1.96:-1.64,.95),p(.677,rear,roof-.067));
      trim(dark,.075,p(.802,-.24,.925),p(.80,-.24,roof-.21),p(.69,-.24,roof-.058));
      trim(chrome,.024,p(.76,rear-.36,.96),p(.82,-.22,.94),p(.803,.63,.908),p(.75,1.14,.884));
      trim(dark,.017,p(.899,-.24,.84),p(.922,-.24,.52),p(.875,-.24,.25));
      metal.add(box(.064,2.12,.09),dark,...p(.855,0,.205));
      for(const y of [-.94,.01]) metal.add(box(.036,.172,.038),chrome,...p(.906,y,.756));
      trim(dark,.045,p(.788,.795,.94),p(.924,.752,1.016));
      metal.add(new T.SphereGeometry(1,12,8).scale(.125,.084,.062),paint,...p(.951,.75,1.015));
      glass.add(box(.165,.018,.071),'#7997ae',...p(.958,.69,1.013));
      const lens=(sx,sy,sz,angle)=>box(sx,sy,sz).rotateZ(angle*s);
      metal.add(lens(.39,.135,.13,-.36),dark,...p(.602,2.145,.608));
      lamps.add(lens(.353,.087,.072,-.36),'#f3ffff',...p(.605,2.185,.625));
      lamps.add(lens(.294,.115,.094,.25),'#ff273a',...p(.62,-2.211,.739));
      metal.add(lens(.217,.112,.09,-.38),dark,...p(.602,2.151,.386));
      for(const y of [-1.385,1.363]){
        metal.add(disc(.384,.065),'#101720',...p(.894,y,wheelRadius));
        metal.add(new T.TorusGeometry(.383,.019,6,32,Math.PI).rotateX(Math.PI/2).rotateZ(Math.PI/2),
          paint,...p(.917,y,wheelRadius));
      }
    }
    metal.add(box(.863,.049,.244),dark,0,2.228,.458);
    for(const z of [.401,.479,.557])metal.add(box(.77,.013,.018),rim,0,2.255,z);
    metal.add(box(1.305,.079,.089),dark,0,2.197,.268);
    metal.add(box(1.464,.09,.119),dark,0,-2.181,.312);
    metal.add(box(.425,.019,.111),chrome,0,-2.25,.551);
    lamps.add(box(.38,.035,.034),'#e33144',0,-2.246,.751);
    const gloss=new T.MeshPhongMaterial({vertexColors:true,shininess:42,specular:0x45494f});
    body.add(metal.mesh(gloss),glass.mesh(new T.MeshPhongMaterial({
      vertexColors:true,shininess:78,specular:0x8298ad
    })),lamps.mesh(new T.MeshBasicMaterial({vertexColors:true})));
    wheel.add(disc(wheelRadius,.203),'#111722');
    for(const s of [-1,1]){
      wheel.add(disc(.237,.012),rim,s*.103);
      wheel.add(disc(.208,.012),'#233041',s*.110);
      wheel.add(disc(.069,.016),chrome,s*.12);
      for(let j=0;j<5;j++){
        const angle=j*2*Math.PI/5;
        wheel.add(box(.014,.047,.182).rotateX(angle),chrome,s*.119,-.139*Math.sin(angle),.139*Math.cos(angle));
      }
    }
    const tyre=wheel.mesh(gloss), wheels=[];
    for(const x of [-.834,.834])for(const y of [-1.385,1.363]){
      const m=tyre.clone();m.position.set(x,y,wheelRadius);
      wheels.push(m);body.add(m);
    }
    // Soft contact shadow, independent of perceived lighting or signal phase.
    const pixels=new Uint8Array(32*64*4);
    for(let i=0;i<32*64;i++){
      const d=((i%32-15.5)/16)**4+((Math.floor(i/32)-31.5)/32)**4;
      pixels[4*i+3]=Math.round(140*Math.max(0,1-d)**2);
    }
    const texture=new T.DataTexture(pixels,32,64);
    texture.magFilter=texture.minFilter=T.LinearFilter;texture.needsUpdate=true;
    const shadow=new T.Mesh(new T.PlaneGeometry(2.9,5.95),new T.MeshBasicMaterial({
      map:texture,transparent:true,depthWrite:false
    }));
    shadow.position.set(.065,-.08,.025);body.add(shadow);
    return {body,wheels};
  }

  window.createVehicleLayer=async function(map){
    const Mercator=window.maplibregl?.MercatorCoordinate;
    const id='replay-passenger-vehicles';
    if(!Mercator || !map?.getCanvas || map.getLayer(id))return null;
    let T;
    try { T=await import('/replay/three.module.js'); } catch { return null; }
    let renderer,anchor,removed=false;
    const scene=new T.Scene(), camera=new T.Camera(), local=new T.Matrix4();
    camera.matrixAutoUpdate=camera.matrixWorldAutoUpdate=false;
    const cars=[vehicle(T,'#43d6ff',false),vehicle(T,'#ff8950',true)];
    const sky=new T.HemisphereLight(0xe6f5ff,0x7b87a4,1.95);
    sky.position.set(0,0,1);
    scene.add(...cars.map(c=>c.body),sky);
    for(const [x,y,z,c,power] of [[-5,-3,8,0xfff6e9,2.05],[4,4,3,0xb7ddff,1.32]]){
      const light=new T.DirectionalLight(c,power);
      light.position.set(x,y,z);scene.add(light);
    }
    function dispose(){
      if(removed)return;
      removed=true;
      const resources=new Set();
      scene.traverse(m=>{
        if(m.isMesh){
          resources.add(m.geometry);resources.add(m.material);
          if(m.material.map)resources.add(m.material.map);
        }
      });
      resources.forEach(item=>item.dispose());
      renderer?.dispose(); // MapLibre owns the WebGL context.
    }
    function remove(){
      if(!removed && map.getLayer(id))map.removeLayer(id);
      dispose();
    }
    function update(pos){
      if(removed)return;
      if(!pos || ![pos.aHeading,pos.bHeading,pos.a?.[0],pos.a?.[1],pos.b?.[0],pos.b?.[1]].every(Number.isFinite)){
        anchor=null;map.triggerRepaint();return;
      }
      const points=[pos.a,pos.b].map(p=>Mercator.fromLngLat(p));
      const angles=[pos.aHeading*rad,pos.bHeading*rad];
      const diff=angles[0]-angles[1];
      const back=[2.25+.925*(1+Math.abs(Math.cos(diff)))/Math.max(.55,Math.abs(Math.sin(diff))),1.05];
      anchor=points[0];
      const scale=anchor.meterInMercatorCoordinateUnits();
      local.makeScale(scale,-scale,scale).setPosition(anchor.x,anchor.y,0);
      cars.forEach((car,i)=>{
        const point=points[i],theta=angles[i],dx=Math.sin(theta),dy=Math.cos(theta);
        if(car.last){
          const travel=((point.x-car.last.x)*dx-(point.y-car.last.y)*dy)/scale;
          for(const m of car.wheels)m.rotation.x-=travel/wheelRadius;
        }
        car.last=point;
        car.body.position.set((point.x-anchor.x)/scale-back[i]*dx,(anchor.y-point.y)/scale-back[i]*dy,.018);
        car.body.rotation.z=-theta;
      });
      map.triggerRepaint();
    }
    const layer={id,type:'custom',renderingMode:'3d',
      onAdd(owner,gl){
        renderer=new T.WebGLRenderer({canvas:owner.getCanvas(),context:gl,antialias:true,alpha:true});
        renderer.autoClear=false;
      },
      render(gl,args){
        if(!anchor || removed || gl.isContextLost())return;
        // Subtract the Mercator origin in JS doubles before GPU upload. Factor the
        // local matrix into view and projection for correct view-dependent highlights.
        const main=args.defaultProjectionData.mainMatrix;
        camera.projectionMatrix.fromArray(args.projectionMatrix);
        camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
        camera.matrixWorldInverse.fromArray(main).multiply(local).premultiply(camera.projectionMatrixInverse);
        camera.matrixWorld.copy(camera.matrixWorldInverse).invert();
        renderer.resetState();
        renderer.setViewport(0,0,gl.drawingBufferWidth,gl.drawingBufferHeight);
        renderer.render(scene,camera);
      },onRemove:dispose
    };
    try{
      map.addLayer(layer);
      if(!renderer){remove();return null;}
      return {update,remove};
    }catch{
      dispose();return null;
    }
  };
})();
