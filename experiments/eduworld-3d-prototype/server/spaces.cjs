'use strict';
const crypto=require('node:crypto'),S=require('../src/spaces.js'),L=require('../src/lessons.js'),C=require('../src/core.js');
const need=(v,c)=>{if(!v){const e=Error(c);e.status=409;throw e;}};
function reset(model,run,a,point={x:0,z:0}){a.spaceId='outdoor';a.floorId='ground';a.spaceEpoch=(a.spaceEpoch||0)+1;a.x=point.x;a.z=point.z;a.y=L.heightAt(run.lesson,a.x,a.z);delete a.pendingEntry;model.moves.delete(run.id+':'+a.id);}
function recover(model,run,a){if(a.spaceId&&a.spaceId!=='outdoor'&&!S.bySpace(run.lesson,a.spaceId)){reset(model,run,a);model.dirty=true;}}
function command(model,run,actor,input){
 const a=run.actors[actor.id];need(a,'STUDENT_NOT_FOUND');recover(model,run,a);
 need(input.action==='help'||!run.frozen,'CLASS_FROZEN');need(input.action==='help'||!run.process,'PROCESS_ACTIVE');
 const world=L.worldFor(run.lesson),epoch=a.spaceEpoch||0;
 if(input.action==='help'){a.help=true;return{ok:true};}
 need(Number.isInteger(input.spaceEpoch)&&input.spaceEpoch===epoch,'SPACE_STALE');
 if(input.action==='enter_prepare'){
  need((a.spaceId||'outdoor')==='outdoor','ALREADY_INSIDE');
  const entry=S.resolve(run.lesson,input.instanceId);need(entry,'INTERIOR_NOT_READY');
  need(S.nearest(run.lesson,a)?.asset.id===entry.asset.id&&S.outdoorWalkable(run.lesson,world,a.x,a.z),'ENTRANCE_TOO_FAR');
  const token=crypto.randomBytes(18).toString('base64url');a.pendingEntry={token,instanceId:entry.asset.id,epoch,expires:model.now()+12000};
  return {ok:true,token,profileId:entry.profile.id,expires:a.pendingEntry.expires};
 }
 if(input.action==='enter_cancel'){if(!input.token||a.pendingEntry?.token===input.token)delete a.pendingEntry;return{ok:true};}
 if(input.action==='enter_commit'){
  const p=a.pendingEntry;need(p&&p.token===input.token&&p.epoch===epoch&&p.expires>model.now(),'ENTRY_EXPIRED');
  const entry=S.resolve(run.lesson,p.instanceId);need(entry&&S.nearest(run.lesson,a)?.asset.id===entry.asset.id,'ENTRANCE_TOO_FAR');
  const peers=Object.values(run.actors).filter(other=>other.id!==a.id&&other.spaceId===entry.spaceId).length;
  const point=S.spawn(entry.profile,peers);a.spaceId=entry.spaceId;a.floorId='floor-01';a.spaceEpoch=epoch+1;Object.assign(a,point);a.heading=Math.PI;delete a.pendingEntry;model.moves.delete(run.id+':'+a.id);
  return {ok:true,spaceId:a.spaceId,spaceEpoch:a.spaceEpoch};
 }
 if(['exit','return_to_entry','space_rescue'].includes(input.action)){
  const entry=S.bySpace(run.lesson,a.spaceId);need(entry,'NOT_INSIDE');
  if(input.action==='return_to_entry'){Object.assign(a,S.spawn(entry.profile));a.spaceEpoch++;delete a.pendingEntry;model.moves.delete(run.id+':'+a.id);}
  else {need(input.action==='space_rescue'||Math.hypot(a.x-entry.profile.exit.x,a.z-entry.profile.exit.z)<=entry.profile.exitRadius,'EXIT_TOO_FAR');const point=S.safeOutside(run.lesson,world,entry);reset(model,run,a,point);}
  return{ok:true,spaceId:a.spaceId,spaceEpoch:a.spaceEpoch};
 }
 if(input.action==='move'){
  need(Number.isInteger(input.seq)&&input.seq>0,'SEQUENCE_INVALID');
  const dx=Number(input.x),dz=Number(input.z);need(Number.isFinite(dx)&&Number.isFinite(dz)&&Math.abs(dx)<=1&&Math.abs(dz)<=1,'MOVEMENT_INVALID');
  if(input.seq>a.lastSeq){
   const now=model.now(),key=run.id+':'+a.id,last=model.moves.get(key)??now-100,dt=Math.min(Math.max((now-last)/1000,0),.25),norm=Math.max(1,Math.hypot(dx,dz));model.moves.set(key,now);
   let remaining=dt;
   while(remaining>0){const t=Math.min(.025,remaining),x=a.x+dx/norm*C.SPEED*t,z=a.z+dz/norm*C.SPEED*t;
    S.moveActor(run.lesson,world,a,{x,z:a.z});
    S.moveActor(run.lesson,world,a,{x:a.x,z});
    remaining-=t;
   }
   a.y=(a.spaceId||'outdoor')==='outdoor'?S.surfaceHeight(run.lesson,world,a):0;if(dx||dz)a.heading=Math.atan2(dx,dz);a.lastSeq=input.seq;delete a.pendingEntry;model.dirty=true;
  }
  return{ok:true,x:a.x,y:a.y,z:a.z,seq:a.lastSeq,spaceId:a.spaceId||'outdoor',spaceEpoch:a.spaceEpoch||0};
 }
 need(false,'ACTION_INVALID');
}
function location(run,a){const entry=S.bySpace(run.lesson,a.spaceId),raised=!entry&&S.walkLocation(run.lesson,L.worldFor(run.lesson),a);return{spaceId:a.spaceId||'outdoor',floorId:raised?'raised-platform':a.floorId||'ground',spaceEpoch:a.spaceEpoch||0,locationName:entry?entry.spec.name+' · 1층':raised||'마을 밖'};}
module.exports={reset,recover,command,location};
