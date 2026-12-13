'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const check = require('./visibility.js');
const matchRoads = require('./roads.js');

// Synthetic footprints and trajectories in metres relative to a single origin.
const origin = [-20,45];
const m = 6371008.8*Math.PI/180;
const ll = (x,y) => [origin[0]+x/(m*Math.cos(Math.PI/4)),origin[1]+y/m];
const rect = (x,y,w,h) => [ll(x,y),ll(x+w,y),ll(x+w,y+h),ll(x,y+h),ll(x,y)];
const building = (...rings) => ({type:'Feature',geometry:{type:'Polygon',coordinates:rings}});
const fixed = (a,b) => ({at:()=>({a,b})});
const eastNorth = fixed(ll(20,0),ll(0,20));
const wall = building(rect(5,-2,2,4));

function all(result,state,a=null,b=null) {
  assert.equal(result.state,state);
  assert.equal(result.samples.length,21);
  result.samples.forEach((s,i)=>assert.deepEqual([s.t,s.a,s.b],[i/4-5,a,b]));
}

test('browser and Node label each ray separately over the whole time range',()=>{
  const browser = {window:{}};
  vm.runInNewContext(fs.readFileSync(require.resolve('./visibility.js'),'utf8'),browser);
  for (const run of [check,browser.window.checkSightline]) {
    all(run(origin,eastNorth,[wall]),'ready',false,true);
    all(run(origin,eastNorth,[wall,wall,building(rect(-2,4,5,3))]),'ready',false,false);
    all(run(origin,eastNorth,[building(rect(6,6,3,4))]),'ready',true,true);
  }
});

test('real matcher positions change occlusion as both approaches reach the junction',()=>{
  const road = (start,end) => ({properties:{class:'minor'},
    geometry:{type:'LineString',coordinates:[start,end]}});
  const center = ll(20,20);
  const match = matchRoads({lat:center[1],lng:center[0]},
    [road(ll(20,-100),ll(20,100)),road(ll(-100,20),ll(100,20))],
    {aDir:'N',bDir:'E',aMph:25,bMph:18});
  const result = check(origin,match,[building(rect(8,8,4,4))]);
  assert.equal(result.state,'ready');
  assert.deepEqual(result.samples[0],{t:-5,a:true,b:true});
  assert.deepEqual(result.samples[18],{t:-.5,a:false,b:false});
  assert.deepEqual(result.samples[20],{t:0,a:false,b:false});
});

test('multipolygons and courtyards distinguish an interior observer from a courtyard',()=>{
  const outer = rect(-8,-8,16,16), hole = rect(-4,-4,8,8);
  const g = {geometry:{type:'MultiPolygon',coordinates:[[outer,hole],[rect(12,12,4,4)]]}};
  all(check(origin,fixed(ll(3,0),ll(0,6)),[g]),'ready',true,false);
  all(check(ll(-6,0),eastNorth,[g]),'inside');
  all(check(ll(13,13),eastNorth,[g]),'inside');
  all(check(origin,eastNorth,[g]),'ready',false,false);
  all(check(ll(4,0),eastNorth,[g]),'unknown');
});

test('boundary cases remain indeterminate unless a definite crossing is present',()=>{
  for (const x of [4.96,5,5.04]) all(check(ll(x,0),eastNorth,[wall]),'unknown');
  all(check(ll(5.5,0),eastNorth,[wall]),'inside');
  all(check(origin,eastNorth,[building(rect(5,0,3,2))]),'ready',null,true);
  all(check(origin,eastNorth,[building(rect(5,.04,3,2))]),'ready',null,true);
  all(check(origin,eastNorth,[building(rect(5,.2,3,2))]),'ready',true,true);
  all(check(origin,eastNorth,[building(rect(10,0,3,2)),wall]),'ready',false,true);
  all(check(origin,fixed(ll(5,0),ll(6,0)),[wall]),'ready',null,false);
  all(check(origin,fixed(origin,ll(0,20)),[wall]),'ready',null,true);
});

test('missing footprints, broken rings and invalid poses never imply an open path',()=>{
  for (const features of [undefined,[],[null],[building()],[building([[0,0]])],
    [building(rect(5,-2,2,4).slice(0,-1))],[wall,building([origin,ll(1,1),[NaN,0],origin])]]) {
    all(check(origin,eastNorth,features),'unknown');
  }
  for (const bad of [null,[NaN,0],[30,-100],[181,45]]) all(check(bad,eastNorth,[wall]),'unknown');
  for (const match of [null,{},fixed([undefined,0],null),{at:()=>{throw Error()}}])
    all(check(origin,match,[wall]),'unknown');
  all(check(origin,fixed(null,ll(0,20)),[wall]),'ready',null,true);
});
