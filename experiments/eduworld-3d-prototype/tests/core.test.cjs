'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const Core = require('../src/core.js');

function walkTo(session, point, maxFrames=1000) {
  let state=session;
  for(let i=0;i<maxFrames;i++) {
    const dx=point.x-state.x, dz=point.z-state.z;
    if(Math.hypot(dx,dz)<.12 || !Core.canMove(state)) return state;
    state=Core.step(state,{x:dx,z:dz},1/60);
  }
  throw new Error('Route could not reach '+JSON.stringify(point));
}
function reachPark() {return walkTo(Core.createSession(),Core.LANDMARKS.park);}

test('same seed and generator version reproduce an identical town',()=>{
  for(const seed of [0,1,731204,4294967295]) {
    const first=Core.generateWorld(seed), second=Core.generateWorld(String(seed));
    assert.deepEqual(first,second);
    assert.match(first.fingerprint,/^[0-9a-f]{8}$/);
  }
  assert.notEqual(Core.generateWorld(731204).fingerprint,Core.generateWorld(731205).fingerprint);
});
test('seed validation rejects malformed and out-of-range data',()=>{
  for(const seed of [-1,1.2,4294967296,'', '1e2','+2','NaN',' 2 ',null,undefined,{},[],true]) {
    assert.throws(()=>Core.generateWorld(seed),/SEED_INVALID/);
  }
});
test('all street intersections have a connected path to the starting square',()=>{
  for(const x of Core.ROADS) for(const z of Core.ROADS) {
    const path=Core.gridPath({x:0,z:0},{x,z});
    assert.ok(path);
    assert.deepEqual(path.at(-1),{x,z});
    for(let i=1;i<path.length;i++) assert.equal(Math.abs(path[i].x-path[i-1].x)+Math.abs(path[i].z-path[i-1].z),12);
  }
  assert.equal(Core.gridPath({x:1,z:0},{x:0,z:0}),null);
});
test('generated buildings leave the movement corridor clear across multiple towns',()=>{
  for(let seed=0;seed<60;seed++) for(const b of Core.generateWorld(seed).buildings) {
    for(const [x,z] of [[b.x-b.width/2,b.z-b.depth/2],[b.x+b.width/2,b.z+b.depth/2]]) assert.equal(Core.isWalkable(x,z),false);
  }
  for(const goal of Object.values(Core.LANDMARKS)) assert.equal(Core.isWalkable(goal.x,goal.z),true);
});
test('movement stays within streets and rejects non-finite positions',()=>{
  let state={...Core.createSession(),x:6};
  for(let i=0;i<150;i++) {
    state=Core.step(state,{x:0,z:1},1/60);
    assert.equal(Core.isWalkable(state.x,state.z),true);
  }
  assert.ok(state.z<=3.05);
  assert.equal(state.x,6);
  state={...Core.createSession(),x:39};
  for(let i=0;i<30;i++) state=Core.step(state,{x:1,z:0},1/60);
  assert.ok(state.x<=39.2);
  assert.equal(Core.isWalkable(40,0),false);
  assert.equal(Core.isWalkable(NaN,0),false);
});
test('diagonal movement has the same speed as forward movement and caps long frames',()=>{
  const a=Core.step(Core.createSession(),{x:0,z:-1},.05);
  const b=Core.step(Core.createSession(),{x:1,z:-1},.05);
  assert.ok(Math.abs(a.distance-b.distance)<1e-10);
  const c=Core.step(Core.createSession(),{x:0,z:-1},100);
  assert.equal(c.distance,a.distance);
});
test('the park checkpoint locks movement until the correct direction is chosen',()=>{
  const park=reachPark();
  assert.equal(park.stage,'choose-turn');
  assert.equal(park.reachedPark,true);
  const after=Core.step(park,{x:1,z:0},.05);
  assert.deepEqual(after,park);
  assert.equal(Core.answer(park,'right').stage,'choose-turn');
  assert.equal(Core.answer(park,'right').wrongAnswers,1);
  assert.equal(Core.answer(park,'left').stage,'to-library');
});
test('choosing a correct answer twice does not advance or complete another stage',()=>{
  const library=Core.answer(reachPark(),'left');
  assert.deepEqual(Core.answer(library,'left'),library);
  assert.deepEqual(Core.answer(Core.createSession(),'left'),Core.createSession());
});
test('the library mission ends at the entrance, not at the nearby intersection',()=>{
  let state=Core.answer(reachPark(),'left');
  state=walkTo(state,{x:-12,z:state.z});
  assert.equal(state.stage,'to-library');
  state=walkTo(state,{x:-18,z:-12});
  assert.equal(state.stage,'to-library');
  state=walkTo(state,Core.LANDMARKS.library);
  assert.equal(state.stage,'complete');
  assert.equal(state.completed,true);
  assert.ok(Math.hypot(state.x+18,state.z+14.4)<1.25);
  assert.deepEqual(Core.step(state,{x:1,z:1},.05),state);
});
test('movement and answer transitions preserve their input snapshots',()=>{
  const original=Core.createSession();
  const snapshot=JSON.stringify(original);
  Core.step(original,{x:0,z:-1},.05);
  Core.answer(original,'right');
  assert.equal(JSON.stringify(original),snapshot);
});
