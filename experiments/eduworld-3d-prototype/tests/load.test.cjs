'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),crypto=require('node:crypto'),fs=require('node:fs');const {serverFixture}=require('./helpers.cjs');
test('30 synthetic students receive 10 Hz class state while 15 runners send movement', {timeout:60000},async t=>{
 const L=require('../src/lessons.js'),lesson=L.defaultLesson();if(process.env.EDUWORLD_LOAD_TERRAIN==='max'){lesson.map.shape='rectangle';lesson.map.relief='ridge';lesson.map.elevation=24;}const f=await serverFixture(t,{count:30,lessonInput:lesson}),streams=[];t.after(async()=>{for(const stream of streams)await stream.close();});
 for(const student of f.students)streams.push(await student.stream(f.row.id));await Promise.all(streams.map(s=>s.first));
 const latencies=[];let requests=0,failures=0;const started=performance.now(),runners=f.students.filter((_,i)=>i%2===1);
 const ticks=Math.min(600,Math.max(24,Number(process.env.EDUWORLD_LOAD_TICKS)||24));
 for(let tick=0;tick<ticks;tick++){
  const began=performance.now();await Promise.all(runners.map(async student=>{const now=performance.now(),result=await student.post('command',{classId:f.row.id,runId:f.run.id,round:0,requestId:crypto.randomUUID(),action:'move',seq:tick+1,x:1,z:0});latencies.push(performance.now()-now);requests++;if(result.status!==200)failures++;}));
  const remaining=100-(performance.now()-began);if(remaining>0)await new Promise(resolve=>setTimeout(resolve,remaining));
 }
 assert.equal(failures,0);assert.equal(streams.length,30);assert.ok(streams.every(s=>s.count>=10));
 const before=f.app.model.snapshot(f.students[1] ? {id:f.students[1].student,role:'student',classId:f.row.id,name:'test'}:null,f.row.id).run.players.find(p=>p.id===f.students[1].student);
 await f.teacher.post('control',{classId:f.row.id,runId:f.run.id,action:'freeze'});
 const frozen=await f.students[1].post('command',{classId:f.row.id,runId:f.run.id,round:0,requestId:crypto.randomUUID(),action:'move',seq:100,x:0,z:-1});assert.equal(frozen.value.error,'CLASS_FROZEN');
 const actor=f.app.store.data.runs[f.run.id].actors[f.students[1].student];assert.equal(actor.x,before.x);assert.equal(actor.z,before.z);
 await streams[1].close();await f.students[1].post('connect',{tabId:crypto.randomUUID()});const replaced=await f.students[1].call('state?classId='+f.row.id);assert.equal(replaced.value.error,'TAB_REPLACED');
 const sorted=latencies.sort((a,b)=>a-b),report={syntheticStudents:30,runnerClients:15,movementRequests:requests,unexpectedFailures:failures,durationMs:performance.now()-started,latencyP95Ms:sorted[Math.floor(sorted.length*.95)],minimumSnapshots:Math.min(...streams.map(s=>s.count)),streamBytes:streams.reduce((n,s)=>n+s.bytes,0),physicalDevicesTested:0,schoolWifiTested:false,terrain:{width:lesson.map.width,depth:lesson.map.depth,shape:lesson.map.shape,relief:lesson.map.relief,elevation:lesson.map.elevation}};
 assert.ok(report.latencyP95Ms<1500);if(process.env.EDUWORLD_LOAD_REPORT)fs.writeFileSync(process.env.EDUWORLD_LOAD_REPORT,JSON.stringify(report,null,2));console.log('SYNTHETIC_LOAD '+JSON.stringify(report));
});
