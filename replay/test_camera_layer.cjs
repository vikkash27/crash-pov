'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {photoRows,sightFan}=require('../static/camera-layer.js');
const target={lat:10,lng:20};
const run='1111111111111111';
const frame={id:'2000000000000000',lat:10.0001,lng:20,width:320,height:210,
  thumbnail:'https://example.invalid/image',detections:['pending','confirmed','rejected'].map(
    status=>({status,box:[15,25,30,35]}))};
const state={mode:'live',id:run,...target,frames:[frame]};
test('map groups valid proposals at a photo location and omits rejects',()=>{
  const rows=photoRows(state,{run},target);
  assert.equal(rows.length,1);
  assert.deepEqual(rows[0].position,{lat:frame.lat,lng:frame.lng});
  assert.deepEqual(rows[0].marks.map(m=>m.status),['pending','confirmed']);
  assert.equal(rows[0].confirmed,true);
  assert.equal(rows[0].thumb,'/image/'+run+'/'+frame.id+'-small.jpg');
});
test('reject stale, wrong-centre, training or malformed sources',()=>{
  for (const patch of [{id:'2222222222222222'},{lat:11},{mode:'sample'},{frames:null}])
    assert.deepEqual(photoRows({...state,...patch},{run},target),[]);
  for(const patch of [{lat:null},{lng:25},{id:'../file'},{width:0},{detections:[]},
      {detections:[{status:'pending',box:[0,0,321,2]}]}])
    assert.deepEqual(photoRows({...state,frames:[{...frame,...patch}]},{run},target),[]);
});
test('SF public walkthrough is independent from a live search',()=>{
  const data=require('../static/mission-photos/index.json');
  const ctx={example:'mission'};
  assert.deepEqual(photoRows(data,{run},target),[]);
  assert.deepEqual(photoRows(state,ctx,target),[]);
  const rows=photoRows(data,ctx,target);
  assert.equal(rows.length,12);
  assert.equal(rows.reduce((n,r)=>n+r.marks.length,0),17);
  assert.equal(rows.some(r=>r.confirmed),false);
  for(const row of rows){
    assert.match(row.thumb,/^\/static\/mission-photos\/\d\d\.jpg$/);
    assert.match(row.sourceURL,/^https:\/\/(commons\.wikimedia\.org|kartaview\.org)\//);
    assert.ok(row.credit && row.license);
  }
});
test('direction fan is centred on the requested compass heading, limited to the planning distance',()=>{
  const inputs={base:target,heading:90,fov:50};
  const path=sightFan(inputs,1.6,25);
  assert.deepEqual(path[0],target);
  assert.deepEqual(path.at(-1),target);
  assert.equal(path[13].lat,target.lat);
  assert.ok(path[13].lng>target.lng);
  assert.ok(path[1].lat>target.lat && path.at(-2).lat<target.lat);
  assert.deepEqual(sightFan(inputs,Infinity,25),[]);
  assert.deepEqual(sightFan(inputs,1.6,0),[]);
  assert.deepEqual(sightFan({...inputs,heading:NaN},1,5),[]);
});
