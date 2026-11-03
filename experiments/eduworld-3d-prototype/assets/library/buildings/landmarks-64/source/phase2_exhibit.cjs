'use strict';
const fs=require('node:fs'),path=require('node:path');const out=path.resolve(__dirname,'..'),game=path.resolve(out,'../../../..');
const A=require(path.join(game,'src/assets.js')),L=require(path.join(game,'src/lessons.js')),M=require(path.join(game,'src/map.js')),S=require(path.join(game,'src/spaces.js'));
function empty(){
 const l=L.defaultLesson(),coords=[-108,-72,-36,0,36,72,108],nodes=[],segments=[];
 for(let iz=0;iz<7;iz++)for(let ix=0;ix<7;ix++){const id='n'+ix+'_'+iz;nodes.push({id,x:coords[ix],z:coords[iz]});if(ix)segments.push({id:'x'+ix+'_'+iz,from:'n'+(ix-1)+'_'+iz,to:id,width:6.4});if(iz)segments.push({id:'z'+ix+'_'+iz,from:'n'+ix+'_'+(iz-1),to:id,width:6.4});}
 l.map={...M.defaults(),shape:'rectangle',relief:'flat',elevation:0,roadMode:'manual',roadGraph:{version:1,nodes,segments}};
 l.landmarks=l.landmarks.map((p,i)=>({...p,x:-90+i*36,z:0}));l.title='랜드마크31개 · 공통 실내·경회루 계단 체험';l.assets=[];l.features=[];delete l.interiors;delete l.interiorsVersion;return l;
}
function build(){
 const rows=JSON.parse(fs.readFileSync(path.join(out,'manifest.json'),'utf8')).assets.filter(r=>(r.phase||1)<=2),spots=[];
 for(const x of[-90,-54,-18,18,54,90])for(const z of[-90,-54,-18,18,54,90])spots.push({x,z});spots.sort((a,b)=>Math.hypot(a.x,a.z)-Math.hypot(b.x,b.z)||a.z-b.z||a.x-b.x);
 let l=empty();l.assets=rows.map((r,i)=>{const spec=A.list().find(x=>x.sourceAssetId===r.assetId);if(!spec)throw Error('CATALOGUE_MISSING:'+r.assetId);return{id:'landmark-'+i,assetId:spec.id,type:'building',...spots[i],rotation:r.walkSurface?180:0,scale:1}});
 l=L.validate(l);const batch=S.connectAll(l,L.worldFor(l));if(batch.failed.length)throw Error(JSON.stringify(batch.failed));l.interiors=batch.interiors;l.interiorsVersion=1;l=L.validate(l);
 fs.writeFileSync(path.join(out,'phase2-lesson.json'),JSON.stringify(l,null,2));return l;
}
module.exports={empty,build};if(require.main===module){const l=build();console.log(JSON.stringify({models:l.assets.length,interiors:l.interiors.bindings.length}))}
