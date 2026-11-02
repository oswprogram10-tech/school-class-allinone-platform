'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');

function viewHarness(){
 let pixelRatio=null;
 const renderer={setPixelRatio(value){pixelRatio=value;},setSize(){},dispose(){},info:{render:{calls:7,triangles:240,},memory:{geometries:12,textures:3}}};
 class Geometry{dispose(){}}
 class Camera{}
 class Object3D{}
 const THREE={BoxGeometry:Geometry,SphereGeometry:Geometry,IcosahedronGeometry:Geometry,ConeGeometry:Geometry,WebGLRenderer:class{constructor(){return renderer;}},OrthographicCamera:Camera,Object3D,sRGBEncoding:1,ACESFilmicToneMapping:2};
 const listeners={},canvas={style:{},addEventListener(){},removeEventListener(){},getBoundingClientRect(){return{width:320,height:200};}};
 const context={window:{THREE,addEventListener(name,fn){listeners[name]=fn;},removeEventListener(){}},performance:{now:()=>100,memory:{usedJSHeapSize:2048}},devicePixelRatio:2,requestAnimationFrame:()=>1,cancelAnimationFrame(){}};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../src/view.js'),'utf8'),context,{filename:'src/view.js'});
 const view=new context.window.EduWorldView(canvas);
 return{view,renderer,get pixelRatio(){return pixelRatio;}};
}
class Element{
 constructor(tag='div'){this.tagName=tag.toUpperCase();this.children=[];this.listeners={};this.attributes={};this.hidden=false;this.disabled=false;this.value='';this.textContent='';this.style={};this.classList={add(){},remove(){},toggle(){}};}
 append(...items){this.children.push(...items);}replaceChildren(...items){this.children=[...items];}
 addEventListener(type,fn){(this.listeners[type]||=[]).push(fn);}setAttribute(k,v){this.attributes[k]=String(v);}getAttribute(k){return this.attributes[k]??null;}
}
async function roomHarness(){
 const elements=new Map(),windowListeners={},requests=[];let movementTick=null;
 const get=selector=>{if(!elements.has(selector))elements.set(selector,new Element());return elements.get(selector);};
 const snapshot={actor:{id:'s1',name:'학생 1',role:'student'},class:{id:'c1',title:'합성 학급'},run:{id:'r1',status:'running',hash:'h1',frozen:false,practice:true,lesson:{schema:2,subject:'english',title:'합성 수업',features:[],landmarks:[]},players:[{id:'s1',name:'학생 1',x:0,y:0,z:0,heading:0,online:true}],pair:{id:'p1',round:0,role:'runner',kind:'route',status:'active',phase:'travel',seq:0,message:''},process:null,layers:{sea:true,cave:false}}};
 const api={tabId:'tab-1',student:'s1',messages:{},async request(route,options={}){requests.push({route,options});if(route==='connect')return{};if(route.startsWith('state?'))return snapshot;if(route==='command')return{ok:true};throw Error('Unexpected request '+route);},events(){return{close(){}};}};
 const document={querySelector:get,querySelectorAll:()=>[],createElement:tag=>new Element(tag),createTextNode:value=>Object.assign(new Element('#text'),{textContent:String(value)}),addEventListener(){},hidden:false};
 const window={EduApi:api,EduLessons:{SUBJECTS:{english:'영어 길 안내'}},EduWorldView:class{update(){}caveStationCount(){return 0;}resetCamera(){}setLow(){}dispose(){}},addEventListener(name,fn){windowListeners[name]=fn;}};
 const context={window,document,location:{search:'?class=c1',reload(){}},URLSearchParams,crypto:require('node:crypto'),Date,JSON,Math,Map,Set,Promise,console,setTimeout(){return 1;},clearTimeout(){},setInterval(fn){movementTick=fn;return 1;},clearInterval(){}};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../src/room.js'),'utf8'),context,{filename:'src/room.js'});
 await new Promise(resolve=>setImmediate(resolve));await new Promise(resolve=>setImmediate(resolve));
 return{windowListeners,requests,async tick(){await movementTick();}};
}

test('Stage 6 low-quality mode caps pixel ratio and reports GLB loading, memory, and frame metrics',()=>{
 const f=viewHarness();f.view.frames=[16,20,24,32];
 f.view.models.set('glb:library',{byteLength:2048,meshes:[]});f.view.modelTimings.set('glb:library',{loadMs:40,byteLength:2048,failed:false});
 f.view.pendingModels.set('glb:museum',Promise.resolve());f.view.assetErrors.add('glb:failed');
 f.view.setLow(true);assert.equal(f.pixelRatio,.8);f.view.setLow(false);assert.equal(f.pixelRatio,1.5);
 const metrics=f.view.metrics();assert.equal(metrics.loadedGlbModels,1);assert.equal(metrics.pendingGlbModels,1);assert.equal(metrics.failedGlbModels,1);assert.equal(metrics.glbLoadedBytes,2048);assert.equal(metrics.glbLoadP95Ms,40);
 assert.equal(metrics.geometries,12);assert.equal(metrics.drawCalls,7);assert.equal(metrics.sampleFrames,4);assert.equal(metrics.physicalDeviceVerified,false);assert.equal(metrics.schoolNetworkVerified,false);
});

test('Stage 6 every registered bundled GLB parses locally and reports its byte size',()=>{
 const registry=require('../src/assets.js'),specs=registry.list().filter(item=>item.glb);
 assert.ok(specs.length>=12);
 const context={THREE:require('../vendor/three.min.js'),ArrayBuffer,DataView,Uint8Array,TextDecoder,atob,fetch};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../src/glb-loader.js'),'utf8'),context,{filename:'src/glb-loader.js'});
 for(const spec of specs){
  const bytes=fs.readFileSync(path.join(__dirname,'..',spec.glb.url)),buffer=bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength);let model;
  try{model=context.EduGLBLoader.parse(buffer);}catch(error){throw Error(spec.id+': '+error.message);}
  assert.equal(model.byteLength,bytes.byteLength,spec.id+' byte count');assert.ok(model.meshes.length>0,spec.id+' mesh list');
  for(const mesh of model.meshes){mesh.geometry.dispose();mesh.material.map?.dispose();mesh.material.dispose();}
 }
});

test('Stage 6 keyboard movement does not intercept focused controls and still moves the learner',async()=>{
 const f=await roomHarness(),keydown=f.windowListeners.keydown;
 let focusedPrevented=false;await keydown({code:'ArrowUp',target:{closest(){return this;}},preventDefault(){focusedPrevented=true;}});assert.equal(focusedPrevented,false);
 await f.tick();assert.equal(f.requests.some(item=>item.route==='command'),false);
 let pagePrevented=false;await keydown({code:'ArrowUp',target:{closest(){return null;}},preventDefault(){pagePrevented=true;}});assert.equal(pagePrevented,true);
 await f.tick();const move=f.requests.find(item=>item.route==='command');assert.equal(move.options.data.action,'move');assert.equal(move.options.data.z,-1);
 const roomHtml=fs.readFileSync(path.join(__dirname,'../room.html'),'utf8');assert.match(roomHtml,/id="connection" role="status" aria-live="polite"/);
});
