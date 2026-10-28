'use strict';
const fs=require('node:fs'),path=require('node:path'),out=path.resolve(__dirname,'..'),game=path.resolve(out,'../../../..');
const A=require(path.join(game,'src/assets.js')),L=require(path.join(game,'src/lessons.js')),S=require(path.join(game,'src/spaces.js')),prior=require('./phase2_exhibit.cjs');
function empty(){const l=prior.empty();l.title='랜드마크4차10개 · 지상 출입 체험';return l;}
function build(){
 const rows=JSON.parse(fs.readFileSync(path.join(out,'phase4-manifest.json'),'utf8')).assets,spots=[];
 for(const x of[-90,-54,-18,18,54,90])for(const z of[-90,-54,-18,18,54,90])spots.push({x,z});spots.sort((a,b)=>Math.hypot(a.x,a.z)-Math.hypot(b.x,b.z)||a.z-b.z||a.x-b.x);
 let l=empty();l.assets=rows.map((r,i)=>{const spec=A.list().find(x=>x.sourceAssetId===r.assetId);if(!spec)throw Error('CATALOGUE_MISSING:'+r.assetId);return{id:'landmark4-'+i,assetId:spec.id,type:'building',...spots[i],rotation:0,scale:1}});
 l=L.validate(l);const batch=S.connectAll(l,L.worldFor(l));if(batch.failed.length)throw Error(JSON.stringify(batch.failed));l.interiors=batch.interiors;l.interiorsVersion=1;l=L.validate(l);fs.writeFileSync(path.join(out,'phase4-lesson.json'),JSON.stringify(l,null,2));return l;
}
module.exports={empty,build};if(require.main===module){const l=build();console.log(JSON.stringify({models:l.assets.length,interiors:l.interiors.bindings.length}))}
