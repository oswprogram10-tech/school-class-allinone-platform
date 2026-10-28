'use strict';
// Explicitly upgrade an exported lesson into a separate file. Never edits the input.
const fs=require('node:fs'),path=require('node:path');
const game=path.resolve(__dirname,'../../../../..');
const A=require(path.join(game,'src/assets.js')),L=require(path.join(game,'src/lessons.js')),S=require(path.join(game,'src/spaces.js'));
function reconnect(value){
 const lesson=JSON.parse(JSON.stringify(value));
 const targets=(lesson.interiors?.bindings||[]).filter(b=>{const asset=lesson.assets?.find(x=>x.id===b.instanceId);return asset&&A.get(asset.assetId)?.glb?.url.startsWith('assets/library/buildings/landmarks-64/');});
 if(!targets.length)return L.validate(lesson);
 lesson.interiors={bindings:(lesson.interiors.bindings||[]).filter(b=>!targets.some(t=>t.instanceId===b.instanceId))};lesson.interiorsVersion=1;
 let current=L.validate(lesson);
 for(const binding of targets){current.interiors=S.connect(current,L.worldFor(current),binding.instanceId,binding.profileId,null);current=L.validate(current);}
 return current;
}
module.exports={reconnect};
if(require.main===module){
 const[input,output]=process.argv.slice(2);if(!input||!output)throw Error('Usage: node reconnect_landmark_entries.cjs exported-input.json separate-updated-output.json');
 const from=path.resolve(input),to=path.resolve(output);if(from===to||fs.existsSync(to))throw Error('Choose a new output file; existing files are never overwritten.');
 const result=reconnect(JSON.parse(fs.readFileSync(from,'utf8')));fs.writeFileSync(to,JSON.stringify(result,null,2),{flag:'wx'});console.log(JSON.stringify({updated:to,bindings:result.interiors?.bindings.length||0}));
}
