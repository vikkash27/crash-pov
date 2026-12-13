/* Illustrative geometry in metres. x east, y north, z up. Headings are directions
   of travel. All three views use the same poses and physical dimensions. */
(() => {
  "use strict";
  const headings = { N:[0,1], E:[1,0], S:[0,-1], W:[-1,0] };
  const halfLength = 2.28, halfWidth = .95, lane = 1.88;
  const tau = 2 * Math.PI;
  const clamp = (x,a,b) => Math.min(b,Math.max(a,x));
  const right = ([x,y]) => [y,-x];
  const move = ([x,y], [dx,dy], distance) => [x+dx*distance,y+dy*distance];
  const dot = ([x,y], [a,b]) => x*a+y*b;
  const point = (x,y,z=0) => [x,y,z];
  function poses({aDir,bDir,aMph,bMph,t}) {
    const a = headings[aDir] || headings.N;
    let b = headings[bDir] || headings.E;
    if (dot(a,b)) b = right(a);
    const cross = move(move([0,0],right(a),lane),right(b),lane);
    const make = (id,d,speed,gap,color,dark,light) => ({
      id,d,r:right(d),color,dark,light,
      p:move(cross,d,clamp(t,-5,0)*speed*.44704-gap)
    });
    // A's bumper touches the side of B 1.15 m ahead of its centre at t=0.
    // Earlier A's forward extent is strictly short of B's near-side plane.
    return [make('A',a,aMph,halfLength+halfWidth,'#2763e6','#103684','#7fb4ff'),
            make('B',b,bMph,1.15,'#e77f27','#99471a','#ffbf6d')];
  }

  window.drawScene = function(ctx,w,h,options={}) {
    if (!(w>0 && h>0)) return;
    const state = {aDir:'N',bDir:'E',aMph:25,bMph:18,t:-2.5,view:'driver',...options};
    const cars = poses(state), overhead = state.view === 'overhead';
    const ego = cars[state.view === 'other' ? 1 : 0];
    const dir = ego.d, side = ego.r;
    const eye = move(move(ego.p,dir,-.32),side,-.33);
    // Offset the viewing frustum slightly toward cross traffic. B looks farther
    // to the side because its contact point is off its front quarter.
    const from = -dot(cars[ego===cars[0]?1:0].d,side);
    const glance = from*(ego===cars[1]?.19:.035);
    const horizon = h*.456, focal = Math.min((ego===cars[1]?.37:.46)*w,.91*h);
    // Follow both vehicles while keeping the intersection on screen in the plan view.
    const xs = [0,...cars.map(c=>c.p[0])], ys = [0,...cars.map(c=>c.p[1])];
    const bounds = values => [Math.min(-14,...values),Math.max(14,...values)];
    const [l,r]=bounds(xs), [b,t]=bounds(ys);
    const center = [(l+r)/2,(b+t)/2];
    const scale = Math.min(w/(r-l+14),h/(t-b+14));
    const altitude = 1.9*Math.max(w,h)/scale;
    const depth = ([x,y]) => (x-eye[0])*dir[0]+(y-eye[1])*dir[1];
    function project([x,y,z=0]) {
      if (overhead) {
        const k = scale*altitude/(altitude-z);
        return [w/2+(x-center[0])*k,h/2-(y-center[1])*k];
      }
      const k = focal/Math.max(.08,depth([x,y]));
      return [w*(.5-glance)+((x-eye[0])*side[0]+(y-eye[1])*side[1])*k,horizon+(1.47-z)*k];
    }
    function clip(vertices) {
      if (overhead) return vertices;
      const out = [];
      let prev=vertices[vertices.length-1], a=depth(prev);
      for (const v of vertices) {
        const d=depth(v);
        if ((a>.08)!==(d>.08)) {
          const k=(.08-a)/(d-a);
          out.push([prev[0]+k*(v[0]-prev[0]),prev[1]+k*(v[1]-prev[1]),
            (prev[2]||0)+k*((v[2]||0)-(prev[2]||0))]);
        }
        if (d>.08) out.push(v);
        prev=v; a=d;
      }
      return out;
    }
    function gradient(y1,y2,...colors) {
      const g=ctx.createLinearGradient(0,y1,0,y2);
      colors.forEach((c,i)=>g.addColorStop(i/(colors.length-1),c));
      return g;
    }
    function path(v,fill,stroke,width=1) {
      if (!v.length) return;
      ctx.beginPath(); ctx.moveTo(...v[0]);
      for(let i=1;i<v.length;i++) ctx.lineTo(...v[i]);
      if (fill) { ctx.closePath(); ctx.fillStyle=fill; ctx.fill(); }
      if (stroke) { ctx.lineWidth=width; ctx.strokeStyle=stroke; ctx.stroke(); }
    }
    const poly = (color,v) => path(clip(v).map(project),color);
    function disk(x,y,rx,ry,c) {
      ctx.beginPath();ctx.ellipse(x,y,rx,ry,0,0,tau);
      ctx.fillStyle=c;ctx.fill();
    }
    const rect = (c,x1,y1,x2,y2,z=0) => poly(c,[[x1,y1,z],[x1,y2,z],[x2,y2,z],[x2,y1,z]]);
    function line(c,width,...v) {
      if (!overhead && v.some(p=>depth(p)<.1)) return;
      const k=overhead ? scale : focal/depth(v[0]);
      path(v.map(project),null,c,Math.max(.5,k*width));
    }
    function circle(c,x,y,z,rx,ry=rx) {
      if (!overhead && depth([x,y])<.12) return;
      const p=project([x,y,z]);
      const k=overhead? scale*altitude/(altitude-z):focal/depth([x,y]);
      disk(...p,k*rx,k*ry,c);
    }
    const objects=[];
    function add(x,y,draw,bias=0) {
      const d=depth([x,y]);
      if (overhead) {
        if (Math.abs(x-center[0])>w/scale/2+16 || Math.abs(y-center[1])>h/scale/2+16) return;
      } else if (d < -10 || d > 185 ||
          Math.abs((x-eye[0])*side[0]+(y-eye[1])*side[1])>(d+14)*w*(.5+Math.abs(glance))/focal+12) return;
      objects.push({d:overhead?Math.hypot(x-center[0],y-center[1])+bias:d+bias,draw});
    }

    ctx.save();ctx.beginPath();ctx.rect(0,0,w,h);ctx.clip();
    ctx.lineJoin='round';ctx.lineCap='round';
    if (!overhead) {
      ctx.fillStyle=gradient(0,horizon,'#7db4d6','#add6e7','#faefd9');
      ctx.fillRect(0,0,w,horizon+1);
      const sx=w*.655,sy=h*.136;
      const sun=ctx.createRadialGradient(sx,sy,0,sx,sy,.26*w);
      sun.addColorStop(0,'#fff9e9e6');sun.addColorStop(.24,'#fff7d360');sun.addColorStop(1,'#f9edbc00');
      ctx.fillStyle=sun;ctx.fillRect(0,0,w,horizon);
      disk(sx,sy,.037*h,.037*h,'#fffbe8');
      for (const [x,y,k] of [[.13,.14,1.1],[.34,.24,.54],[.82,.2,.76],[.57,.31,.4],[.93,.07,.53]]) {
        ctx.beginPath();
        for (const [dx,dy,rx,ry] of [[0,0,55,6],[-36,-4,18,7],[-16,-8,19,13],[4,-11,17,17],[22,-6,14,8],[45,1,25,4]]) {
          const f=h*k/460;
          ctx.moveTo(x*w+(dx+rx)*f,y*h+dy*f);
          ctx.ellipse(x*w+dx*f,y*h+dy*f,rx*f,ry*f,0,0,tau);
        }
        ctx.fillStyle='#fffbefb8';ctx.fill();
      }
      for(let i=0;i<39;i++) {
        const ht=h*(.037+.072*Math.abs(Math.sin(i*797)));
        ctx.fillStyle=i%3?'#a4bac2':'#b0c4c7';
        ctx.fillRect(i*w/39,horizon-ht,w/38,ht+1);
      }
    }
    ctx.fillStyle=overhead?'#505966':gradient(horizon,h,'#868c90','#5a6170','#424c5c');
    ctx.fillRect(0,overhead?0:horizon,w,h);
    const white='#f3f0e4',yellow='#f6c75c',shadow='#21314136';
    for(const d of Object.values(headings)) {
      const rs=right(d);
      const P=(u,v,z=0)=>[d[0]*v+rs[0]*u,d[1]*v+rs[1]*u,z];
      const strip=(c,u,v,du,dv,z=0)=>poly(c,[P(u,v,z),P(u+du,v,z),P(u+du,v+dv,z),P(u,v+dv,z)]);
      strip(yellow,.065,11.8,.105,210);
      strip(yellow,-.17,11.8,.105,210);
      strip(white,7.31,11.8,.105,210);
      strip('#3b475455',7.88,8.3,.46,210);
      for(let k=14;k<205;k+=7.8) strip(white,3.59,k,.125,3.1);
      // Crosswalks and an advance stop line on the inbound lanes.
      for(let k=-7.49;k<=7.31;k+=.92) strip('#f3f2e7',k,8.55,.56,2.6);
      strip(white,-7.35,11.94,7.1,.4);
      strip('#383d4625',-.04,13,.08,210);
      for (const s of [1,-1]) {
        for(let k=16;k<184;k+=21) strip('#36445366',s*7.87-.21,k,.42,.74);
      }
    }
    const corners=[[-1,-1],[-1,1],[1,1],[1,-1]];
    const masonry=['#dfbba1','#bc7b60','#d6c5a4','#b4c1c2','#cf9271','#e2d2b5'];
    const shaded=['#aa8978','#945d51','#9b9181','#86999e','#a57360','#b3a693'];
    const shop=['#2e6764','#ad513b','#45607a','#d18b46','#396d74','#6f4241'];

    function block(x,y,sx,sy,width,length,height,index) {
      const i=index%6;
      const topX=x+width*sx,topY=y+length*sy;
      const face = (alongX) => {
        const extent=alongX?width:length;
        const P=(u,z)=>[x+(alongX?sx*u:0),y+(alongX?0:sy*u),z];
        const panel=(c,a,b,u,v)=>poly(c,[P(a,b),P(u,b),P(u,v),P(a,v)]);
        const lit=alongX?sy>0:sx<0;
        panel(lit?masonry[i]:shaded[i],0,.14,extent,height);
        if (overhead) return;
        const distance = Math.max(1,depth(P(extent/2,0)));
        panel('#4a5052',0,.14,extent,.5);
        panel('#ccc0a9',0,3.32,extent,3.55);
        panel('#eee3cc',0,height-.22,extent,height);
        panel('#3d3f453d',0,height-.43,extent,height-.23);
        const bays=Math.round(extent/2.6),pitch=extent/bays;
        for(let j=0;j<bays;j++) {
          const u=(j+.14)*pitch,v=(j+.86)*pitch;
          panel('#344956',u,.48,v,3.03);
          if (distance<75) {
            panel('#69858a',u+.08,1.3,v-.08,2.86);
            panel('#9eb0ae',u+.1,2.22,v-.08,2.84);
            panel('#d3d0bf',(u+v)/2-.03,.45,(u+v)/2+.03,3);
            if (j===1) panel('#324757',u,.19,v,2.77);
          }
          for(let level=4.13;level<height-1.45;level+=3) {
            const color=(j+Math.floor(level)+i)%4===0?'#9aabac':'#536d7c';
            panel('#434a50',u+.18,level,v-.18,level+1.9);
            panel(color,u+.24,level+.1,v-.24,level+1.65);
            if(distance<70) {
              panel('#f4e9d5',u+.1,level-.08,v-.1,level+.04);
              panel('#bebdb4',(u+v)/2-.035,level,(u+v)/2+.035,level+1.8);
              panel('#a7baba',u+.24,level+1.08,v-.24,level+1.57);
            }
          }
        }
        panel(shop[i],.12,2.66,extent-.12,3.31);
        panel('#00000024',.12,2.58,extent-.12,2.77);
        if(i%2===1 && distance<55) {
          for(let j=.25;j<extent-.4;j+=.65) panel('#f1d4ad',j,2.76,j+.28,3.28);
        }
      };
      if(overhead || (eye[0]-x)*sx<0) face(false);
      if(overhead || (eye[1]-y)*sy<0) face(true);
      if (overhead) {
        const roof=(c,a,b,u,v,z=height)=>rect(c,x+sx*a,y+sy*b,x+sx*u,y+sy*v,z);
        roof('#d5d0bd',0,0,width,length);
        roof('#9ba1a1',.25,.25,width-.25,length-.25);
        roof('#b4b7b2',.55,.55,width-.25,length-.25);
        roof('#798384',2.3,2.2,5.55,4.35);
        roof('#d8d9cd',1.9,1.8,5.2,3.9,height+.4);
        for(let j=0;j<2;j++) circle('#889497',x+sx*(2.8+1.5*j),y+sy*2.87,height+.45,.58);
      }
    }
    function tree(x,y,seed) {
      const k=1+.12*Math.sin(seed+4);
      if(!overhead) {
        line('#584e43',.24,[x,y,.12],[x,y,3.8*k]);
        line('#806752',.1,[x,y,2.1*k],[x+.62,y-.67,3.3*k]);
      }
      const palette=seed%2?['#336459','#487965','#71965d','#a3b968']:['#3a6654','#608a52','#85a85d','#b2c66e'];
      for(const [dx,dy,z,r,i] of [[0,0,3.57,1.41,0],[.61,.45,3.9,1.12,1],[-.73,.32,3.85,1.2,1],
          [-.17,-.64,4.14,1.22,1],[.04,.03,4.7,1.32,2],[-.61,.41,4.92,.88,3],[.43,.75,4.48,.72,2]])
        circle(palette[i],x+dx*k,y+dy*k,z*k,r*k,r*k);
    }
    function lamp(x,y,u,v) {
      const head=[x+u*1.24,y+v*1.24,6.1];
      line('#455961',.135,[x,y,.1],[x,y,5.63],[x+.23*u,y+.23*v,6],[x+.6*u,y+.6*v,6.1],head);
      line('#30434b',.29,[x,y,.17],[x,y,.84]);
      circle('#324450',...head,.39,.145);
      circle('#e6d9b7',head[0],head[1],5.99,.29,.063);
    }
    function signal(d) {
      const a=right(d);
      const P=(x,y,z)=>[x*a[0]+y*d[0],x*a[1]+y*d[1],z];
      line('#485964',.19,P(8.72,8.7,.16),P(8.72,8.7,6.44));
      line('#324652',.39,P(8.72,8.7,.17),P(8.72,8.7,.86));
      line('#54666c',.15,P(8.72,8.7,5.91),P(.83,8.7,5.91));
      line('#54666c',.063,P(8.72,8.7,6.39),P(3.1,8.7,5.91));
      for (const x of [1.9,5.36]) {
        if (overhead) {
          line('#22353f',.43,P(x,8.48,5.8),P(x,8.87,5.8));
        } else if (dot(d,dir)!==0) {
          const panel=(c,u,v,z,q)=>poly(c,[P(u,8.7,z),P(v,8.7,z),P(v,8.7,q),P(u,8.7,q)]);
          panel('#d49e49',x-.28,x+.28,4.62,5.95);
          panel('#26333a',x-.23,x+.23,4.67,5.89);
          if(dot(d,dir)>0) for (let i=0;i<3;i++) {
            circle('#101c23',...P(x,8.7,4.9+.38*i),.148);
            circle('#39444a',...P(x,8.7,4.88+.38*i),.109);
          }
        } else line('#384753',.35,P(x,8.7,4.7),P(x,8.7,5.9));
      }
    }

    corners.forEach(([sx,sy],corner)=>{
      const p=(u,v,z=.14)=>[sx*u,sy*v,z];
      function curb(c,offset,z) {
        const a=8.24+offset;
        poly(c,[p(a,225,z),p(a,9.18,z),p(a+.18,8.68+offset,z),p(a+.48,a+.17,z),
          p(9.18,a,z),p(225,a,z),p(225,225,z)]);
      }
      curb('#79828a',0,0);curb('#e8e4d6',0,.14);curb('#cbc8bd',.19,.14);
      for(const swapped of [false,true]) {
        const P=(u,v)=>swapped?p(v,u):p(u,v);
        if(!overhead && dir[swapped?1:0]!==0) continue;
        for(let j=10;j<153;j+=2.75)
          poly('#aeaFA8',[P(8.42,j),P(15,j),P(15,j+.024),P(8.42,j+.024)]);
        poly('#e2b064',[P(8.41,9.18),P(9.12,9.18),P(9.12,10.95),P(8.41,10.95)]);
        for(let k=0;k<8;k++) {
          const [x,y]=P(9.61,14.4+18*k);
          poly(shadow,Array.from({length:16},(_,i)=>[x+1.5+Math.cos(i*tau/16)*2.09,y-.82+Math.sin(i*tau/16)*1.57,.15]));
          add(x,y,()=>tree(x,y,k+corner));
          const [u,v]=P(8.9,24+18*k);
          add(u,v,()=>lamp(u,v,swapped?0:-sx,swapped?-sy:0));
        }
      }
      for(let i=0;i<9;i++) for(const swap of i?[false,true]:[false]) {
        const x=sx*(15+(swap?i*17:0)),y=sy*(15+(swap?0:i*17));
        const index=corner*7+i*5+Number(swap)*2;
        const height=6.8+3*((index*31+Math.floor(index/3)+2)%4);
        const width=16.78,length=16.78;
        if(!overhead && ((swap && dir[1])||(!swap && dir[0] && i))) continue;
        const wall=[point(x,y,.16),point(x+sx*width,y,.16),point(x+sx*width,y+sy*length,.16),point(x,y+sy*length,.16)];
        const dx=height*.51,dy=-height*.27;
        if (sx<0) poly(shadow,[wall[0],wall[3],[x+dx,y+sy*length+dy,.16],[x+dx,y+dy,.16]]);
        if (sy>0) poly(shadow,[wall[0],wall[1],[x+sx*width+dx,y+dy,.16],[x+dx,y+dy,.16]]);
        add(x+sx*8,y+sy*8,()=>block(x,y,sx,sy,width,length,height,index),8.2);
      }
    });
    for (const d of Object.values(headings)) {
      const [x,y]=move(move([0,0],d,8.7),right(d),8.72);
      add(x,y,()=>signal(d));
    }

    function vehicle(car) {
      const {p,d,r,color,dark,light}=car;
      const P=(u,v,z)=>[p[0]+u*d[0]+v*r[0],p[1]+u*d[1]+v*r[1],z];
      const face=(c,...vs)=>poly(c,vs.map(v=>P(...v)));
      const end=halfLength,wide=halfWidth;
      const delta=[eye[0]-p[0],eye[1]-p[1]];
      const near=dot(delta,r)>0?1:-1;
      const nose=dot(delta,d)>0?1:-1;
      const panels=[
        [-end,.83,.72],[-1.97,.93,.86],[-1.38,.94,.89],[-.89,.75,1.46],
        [.26,.75,1.51],[1.15,.91,.91],[2.04,.91,.81],[end,.84,.68]
      ];
      const footprint=[[-end,-.83],[-1.93,-wide],[1.9,-wide],[end,-.82],[end,.82],[1.9,wide],[-1.93,wide],[-end,.83]];
      poly('#16243551',footprint.map(([u,v])=>P(u+.12,v+.08,.035)));
      poly('#15212c88',footprint.map(([u,v])=>P(u,v,.06)));
      const flank=(s)=>{
        const Q=(u,z)=>[u,s*wide,z];
        face(dark,Q(-end,.26),Q(-end,.73),Q(-1.43,.92),Q(1.35,.92),Q(end,.68),Q(end,.24));
        face(color,Q(-end,.37),Q(-end,.7),Q(-1.91,.85),Q(1.66,.85),Q(end,.7),Q(end,.38));
        face(light,Q(-2.16,.75),Q(1.94,.75),Q(1.72,.806),Q(-1.95,.8));
        face(color,Q(-1.53,.82),[-.89,s*.75,1.46],[.26,s*.75,1.51],Q(1.23,.85));
        const G=(u,z)=>[u,s*(.95-(z-.85)*.31),z];
        face('#172e41',G(-1.39,.89),G(-.84,1.406),G(-.37,1.425),G(-.37,.89));
        face('#244153',G(-.3,.89),G(-.3,1.425),G(.22,1.438),G(1.02,.89));
        face('#52788a',G(-.24,1.355),G(.19,1.39),G(.88,.93),G(.61,.93));
        face('#55798b',G(-1.18,.98),G(-.8,1.37),G(-.45,1.38));
        for (const u of [-1.22,-.32,1.03]) line(dark,.017,P(u,s*.951,.82),P(u+.02,s*.951,.36));
        for (const u of [-1.02,-.13]) line('#d5dbe0',.032,P(u,s*.953,.67),P(u+.18,s*.953,.67));
        face('#fff0ce',Q(end,.65),Q(1.88,.72),Q(1.96,.57),Q(end,.54));
        face('#ba3631',Q(-end,.72),Q(-1.97,.72),Q(-2,.57),Q(-end,.53));
        if(!overhead) for(const u of [-1.46,1.43]) {
          for(const [radius,paint] of [[.371,'#182230'],[.309,'#222b34'],[.224,'#adb8c1'],[.174,'#485568'],[.075,'#d5dee4']])
            poly(paint,Array.from({length:24},(_,i)=>P(u+radius*Math.sin(i*tau/24),s*.957,.34+radius*Math.cos(i*tau/24))));
          for(let j=0;j<5;j++) line('#bac6ce',.03,P(u,s*.958,.34),
            P(u+.197*Math.sin(j*tau/5),s*.958,.34+.197*Math.cos(j*tau/5)));
        }
      };
      function fascia(s) {
        const F=(v,z)=>[end*s,v,z];
        face(dark,F(-wide,.27),F(-wide,.68),F(wide,.68),F(wide,.27));
        face(color,F(-.92,.32),F(-.92,.66),F(.92,.66),F(.92,.32));
        face('#1a2b36',F(-.59,.34),F(-.5,.52),F(.5,.52),F(.59,.34));
        for (const v of [-1,1]) face(s>0?'#fff4d6':'#ae3234',F(.9*v,.52),F(.9*v,.69),F(.42*v,.65),F(.54*v,.53));
      }
      if(!overhead) {
        // A solid body underneath the visible panels prevents far-side glass
        // and lights from showing through in very oblique views.
        face(dark,[-end,near*wide,.28],[-end,near*wide,.7],[-.89,near*.75,1.46],
             [.26,near*.75,1.51],[end,near*wide,.68],[end,near*wide,.28]);
        if(Math.abs(dot(delta,d))>end) fascia(nose);
      } else poly(color,footprint.map(([u,v])=>P(u,v,.65)));
      const paint=[dark,color,'#39576d',color,'#29455a',color,light];
      const order=[0,1,2,3,4,5,6];
      if(nose<0&&!overhead) order.reverse();
      for(const i of order) {
        const [u,a,z]=panels[i],[v,b,q]=panels[i+1];
        if(!overhead && ((i===2 && nose>0)||(i===4 && nose<0))) continue;
        face(paint[i],[u,-a,z],[v,-b,q],[v,b,q],[u,a,z]);
        if(i===4) face('#56788a',[u,-a+.05,z],[v,-b+.14,q],[v,.32,q],[u,-.12,z]);
        if(i===3 || i===5) line(light,.052,P(u+.04,-a+.11,z+.02),P(v-.09,-b+.11,q+.02));
      }
      if(!overhead) {
        flank(near);
        circle(dark,...P(.8,near*.93,.99),.122,.078);
        circle(color,...P(.8,near*.93,1),.111,.061);
      }
    }
    for (const car of cars) {
      if (overhead || car!==ego) add(...car.p,()=>vehicle(car),overhead?-100:0);
    }
    objects.sort((a,b)=>b.d-a.d);
    for(const object of objects) {
      ctx.globalAlpha=overhead?1:clamp(1-(object.d-45)*.006,.14,1);
      object.draw();
    }
    ctx.globalAlpha=1;
    if (overhead) {
      const radius=clamp(Math.min(w,h)*.034,9,16);
      ctx.textAlign='center';ctx.textBaseline='middle';
      ctx.font='bold '+Math.round(radius*1.16)+'px system-ui';
      for (const car of cars) {
        const [x,y]=project([...car.p,1]);
        const axis=car.id==='A'?car.r:cars[0].d;
        const offset=scale*1.7+radius;
        const u=clamp(x+axis[0]*offset,radius+3,w-radius-3);
        const v=clamp(y-axis[1]*offset,radius+3,h-radius-3);
        path([[x+axis[0]*scale,y-axis[1]*scale],[u,v]],null,'#ffffffdd',1.5);
        disk(u,v,radius+2,radius+2,'#fff');
        disk(u,v,radius,radius,car.color);
        ctx.fillStyle='#fff';ctx.fillText(car.id,u,v);
      }
      const x=w-29,y=36;
      disk(x,y,21,24,'#132232db');
      ctx.fillStyle='#fff';ctx.font='bold 11px system-ui';ctx.fillText('N',x,y-10);
      path([[x,y-2],[x-7,y+14],[x,y+10],[x+7,y+14]],'#fff');
      path([[x,y-2],[x,y+10],[x+7,y+14]],'#9eafb7');
    } else {
      // Dashboard and near hood are screen-fixed parts of the camera car.
      const {color,light,dark}=ego;
      function curve(fill,fn) {
        ctx.beginPath();fn();ctx.closePath();ctx.fillStyle=fill;ctx.fill();
      }
      ctx.scale(w,h);
      ctx.save();
      ctx.translate(-glance,0);
      curve(gradient(.714,.89,light,color,dark),()=>{
        ctx.moveTo(.045,.9);ctx.lineTo(.246,.762);ctx.quadraticCurveTo(.278,.732,.36,.731);
        ctx.quadraticCurveTo(.61,.718,.816,.739);ctx.quadraticCurveTo(.91,.751,1,.85);ctx.lineTo(1,.94);
      });
      path([[.144,.85],[.309,.75],[.363,.742],[.302,.755],[.215,.85]],'#ffffff55');
      path([[.865,.862],[.801,.748],[.811,.75],[.94,.851]],'#15274e45');
      ctx.restore();
      curve(gradient(.791,1,'#4b5866','#263340','#111c26'),()=>{
        ctx.moveTo(0,.775);ctx.bezierCurveTo(.19,.838,.78,.858,1,.775);
        ctx.lineTo(1,1);ctx.lineTo(0,1);
      });
      curve('#14232f',()=>{
        ctx.moveTo(0,.829);ctx.bezierCurveTo(.24,.92,.71,.909,1,.822);
        ctx.lineTo(1,.849);ctx.bezierCurveTo(.69,.933,.23,.929,0,.85);
      });
      path([[0,.22],[.032,.43],[.104,.808],[.039,.863],[0,.824]],'#21313e');
      path([[0,.165],[.052,.469],[.12,.81],[.101,.808],[.024,.421]],'#465869');
      path([[1,.3],[.966,.566],[.917,.809],[.984,.853],[1,.833]],'#1e2d39');
      path([[1,.24],[.957,.549],[.898,.811],[.921,.807]],'#51616f');
      ctx.scale(1/w,1/h);
      const radius=Math.min(w*.215,h*.48),cx=w*(.41-glance),cy=h*.891+radius;
      for(const [thick,c,y] of [[.175,'#111c25',0],[.132,'#35404b',-.012],[.083,'#202d39',.012]]) {
        ctx.strokeStyle=c;ctx.lineWidth=radius*thick;ctx.beginPath();
        ctx.arc(cx,cy+y*radius,radius,Math.PI,2*Math.PI);ctx.stroke();
      }
      ctx.fillStyle='#0e192453';
      for(let n=0;n<7;n++) ctx.fillRect(.665*w,.939*h+n*h*.009,.235*w,Math.max(1,h*.004));
    }
    ctx.restore();
  };
})();
