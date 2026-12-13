'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const match = require('./roads.js');

// Fabricated local metres with an arbitrary origin and non-equatorial longitude scale.
const point = {lat:50,lng:-10};
const scale = 6371008.8*Math.PI/180;
const east = scale*Math.cos(point.lat*Math.PI/180);
const ll = ([x,y]) => [point.lng+x/east,point.lat+y/scale];
const model = {aDir:'N',bDir:'E',aMph:25,bMph:18};
const road = (points,p={}) => ({type:'Feature',properties:{class:'minor',...p},
  geometry:{type:'LineString',coordinates:points.map(ll)}});
const vertical = (x=0,p) => road([[x,-200],[x,200]],p);
const horizontal = (y=0,p) => road([[-200,y],[200,y]],p);
function near(actual,expected,tolerance=1e-5) {
  assert.ok(Math.abs(actual-expected)<tolerance,actual+' != '+expected);
}
function position(pair,x,y) {
  near((pair[0]-point.lng)*east,x);
  near((pair[1]-point.lat)*scale,y);
}

test('browser and Node use the same nearest junction, measured by radial distance',()=>{
  const browser = {window:{}};
  vm.runInNewContext(fs.readFileSync(require.resolve('./roads.js'),'utf8'),browser);
  for (const run of [browser.window.matchRoads,match]) {
    const out = run(point,[vertical(25),horizontal(4),vertical(-3)],model);
    near(out.offset,5);
    position(out.center,-3,4);
    for (const key of ['a','b']) {
      assert.deepEqual(out[key][0],out.at(-5)[key]);
      assert.deepEqual(out[key].at(-1),out.center);
      assert.deepEqual(out.at(0)[key],out.center);
    }
    near(run(point,[vertical(35),horizontal()],model).offset,35);
    assert.equal(run(point,[vertical(25),horizontal(25)],model),null);
  }
});

test('clockwise bearings and five-second approach distances in all eight orientations',()=>{
  const dirs = {N:[0,1,0],E:[1,0,90],S:[0,-1,180],W:[-1,0,270]};
  for (const aDir of Object.keys(dirs)) for (const bDir of Object.keys(dirs)) {
    const out = match(point,[vertical(),horizontal()],{...model,aDir,bDir});
    if ('NS'.includes(aDir)==='NS'.includes(bDir)) { assert.equal(out,null); continue; }
    for (const t of [-10,-5,-1.5,0,2]) for (const [key,dir] of [['a',aDir],['b',bDir]]) {
      const [x,y,heading] = dirs[dir];
      const d = Math.max(-5,Math.min(0,t))*.44704*model[key+'Mph'];
      position(out.at(t)[key],d*x,d*y);
      near(out.at(t)[key+'Heading'],heading);
    }
  }
});

test('paths follow curved, split and repeated tile segments including a T-junction',()=>{
  const multi = {properties:{class:'primary'},geometry:{type:'MultiLineString',
    coordinates:[[[0,0],[0,-12]],[[0,-12],[0,-20]]].map(line=>line.map(ll))}};
  const out = match(point,[multi,multi,horizontal(),road([[-60,-100],[0,-20]])],model);
  assert.equal(out.a.length,4);
  position(out.a[0],-35.88*.6,-20-35.88*.8);
  position(out.at(-1).a,0,-11.176);
  near(out.at(-3).aHeading,36.86989765);
  near(out.at(-1).aHeading,0);
  assert.equal(match(point,[multi,horizontal()],model),null);
  assert.equal(match(point,[multi,horizontal(),road([[-60,-100],[0,-21]])],model),null);
});

test('tagged grade separations, paths, buildings and corners cannot supply crossings',()=>{
  const bend = road([[0,-100],[0,0],[100,0]]);
  assert.equal(match(point,[bend,bend],{...model,bDir:'W'}),null);
  for (const props of [{layer:1},{layer:'-1'},{bridge:'yes'},{tunnel:true},{brunnel:'bridge'},
    {brunnel:'tunnel'},{class:'path'},{class:'rail'},{class:'motorway'},{class:'construction'},
    {ramp:1},{access:'no'},{motor_vehicle:'no'},{junction:'roundabout'}]) {
    assert.equal(match(point,[vertical(),horizontal(0,props)],model),null,JSON.stringify(props));
  }
  const polygon = horizontal();
  polygon.geometry.type = 'Polygon';
  assert.equal(match(point,[vertical(),polygon],model),null);
  const out = match(point,[vertical(),horizontal(0,{tunnel:'yes'}),horizontal(20,{layer:0})],model);
  near(out.offset,20);
});

test('one-way restrictions apply at contact and along the whole approach',()=>{
  for (const oneway of [1,'yes',true]) {
    const roads = [vertical(0,{oneway}),horizontal(0,{oneway:-1})];
    assert.equal(match(point,roads,model),null);
    assert.ok(match(point,roads,{...model,bDir:'W'}));
  }
  assert.equal(match(point,[horizontal(),road([[0,0],[0,-10]]),
    road([[0,-10],[0,-100]],{oneway:1})],model),null);
});

test('unsupported inputs and disconnected near misses return no match',()=>{
  for (const m of [null,{...model,aMph:0},{...model,bMph:NaN},{...model,bDir:'NE'}])
    assert.equal(match(point,[horizontal(),vertical()],m),null);
  assert.equal(match(null,[horizontal(),vertical()],model),null);
  assert.equal(match(point,[null,{},horizontal(),road([[0,-100],[0,-.3]])],model),null);
});
