'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {lensPose,inLensFrame,offPose}=require('./real.js');

const base={lat:0,lng:0,altitude:12};
const north={lat:.0004,lng:0};
const close=(actual,expected,tolerance=.001)=>assert.ok(Math.abs(actual-expected)<tolerance,actual+' is not near '+expected);

test('aim at the selected point in all four cardinal directions',()=>{
  for(const [lat,lng,angle] of [[1,0,0],[0,1,90],[-1,0,180],[0,-1,270]]){
    const pose=lensPose(base,{lat:lat*.0004,lng:lng*.0004});
    close(pose.distance,44.478);
    close(pose.bearing,angle);
    close(pose.options.heading,angle);
    assert.equal(pose.options.cameraPosition.altitude,16);
    close(pose.options.range,Math.hypot(pose.distance,4));
    close(pose.options.tilt,90-Math.atan2(4,pose.distance)*180/Math.PI);
    assert.equal(inLensFrame(pose,16/9),true);
  }
});

test('crossing the date line and a high latitude both use the short arc',()=>{
  const pose=lensPose({...base,lng:179.9999},{lat:0,lng:-179.9999});
  close(pose.distance,22.239);
  close(pose.bearing,90);
  close(lensPose({...base,lat:80},{lat:80,lng:.001}).distance,19.309);
});

test('heading wraps, tilt stays within Google limits and the mount retains elevation',()=>{
  const {options}=lensPose({...base,altitude:-15},north,{height:6.5,yaw:-20,pitch:30,fov:75});
  assert.equal(options.cameraPosition.altitude,-8.5);
  assert.equal(options.heading,340);
  assert.equal(options.tilt,90);
  assert.equal(options.fov,75);
  assert.equal(lensPose(base,base,{pitch:-10}).options.tilt,0);
});

test('invalid coordinates, missing surface height and unstable lens settings fail closed',()=>{
  for(const p of [null,north,{...base,altitude:Infinity},{...base,lng:181},{...base,lat:-91}])
    assert.equal(lensPose(p,north),null);
  for(const settings of [{height:0},{height:21},{pitch:50},{yaw:-181},{yaw:NaN},{fov:81},{fov:3}])
    assert.equal(lensPose(base,north,settings),null);
  assert.equal(lensPose(base,{lat:NaN,lng:1}),null);
});

test('vertical and horizontal bounds differ with aspect, reject a point behind the lens',()=>{
  const wide=lensPose(base,north,{yaw:32,fov:50});
  assert.equal(inLensFrame(wide,1),false);
  assert.equal(inLensFrame(wide,16/9),true);
  assert.equal(inLensFrame(lensPose(base,north,{pitch:-28,fov:50}),16/9),false);
  assert.equal(inLensFrame(lensPose(base,north,{yaw:180}),16/9),false);
  assert.equal(inLensFrame(wide,Infinity),null);
  assert.equal(inLensFrame(lensPose(base,base),1),null);
});

test('flag a moved or constrained view without warning for heading wraparound',()=>{
  const pose=lensPose(base,north);
  const rendered=pose.options;
  assert.equal(offPose(rendered,pose),false);
  assert.equal(offPose({...rendered,heading:359.5},pose),false);
  for(const changes of [{heading:355},{tilt:54},{fov:56},{roll:30},{cameraPosition:null},
      {cameraPosition:{...rendered.cameraPosition,altitude:20}},
      {cameraPosition:{...rendered.cameraPosition,lng:.0001}}]){
    assert.equal(offPose({...rendered,...changes},pose),true);
  }
});

test('external Street View handoff sends only the chosen spot and optional direction',()=>{
  const {nearbyStreetURL}=require('./real.js');
  const url=new URL(nearbyStreetURL({...base,caseId:'secret'},north));
  assert.equal(url.origin,'https://www.google.com');
  assert.deepEqual(Object.fromEntries(url.searchParams),
    {api:'1',map_action:'pano',viewpoint:'0.000000,0.000000',heading:'0'});
  assert.equal(new URL(nearbyStreetURL(base,base)).searchParams.has('heading'),false);
  assert.equal(nearbyStreetURL({lat:0,lng:999},north),null);
});
