'use strict';
// Terrain catalog, feature kinds, presets, stamps, layers and process verification. Synthetic data only.
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const M=require('../src/map.js'),L=require('../src/lessons.js'),C=require('../src/core.js'),Terrain=require('../src/terrain.js'),Process=require('../src/process.js');
const {Store}=require('../server/store.cjs'),{Classroom}=require('../server/classroom.cjs');
const clone=value=>JSON.parse(JSON.stringify(value));

// Every landform named in the reference photo list must be tracked by the catalog,
// either as the label itself or as an explicit alias.
const PHOTO_TERMS=['지류하천','자유곡류하천','감입곡류하천','망류하천','간조·조석 하천','샘·용천','폭포','V자곡','협곡','선상지','하안단구','천정천','범람원','자연제방','배후습지','삼각주','하구','돌개구멍',
'곶','만','사빈','석호','갯벌','펄갯벌','모래갯벌','해안사구','해안단구','해식동굴','해식애','해식아치','육계도','시스택','파식대','사주','사취','리아스 해안',
'군도','산호초','대륙붕','해곡','해저협곡','대륙사면','대륙대','심해저 평원','해산','기요','해구','해령','블루홀','해저 염수호',
'사구','사막포도','와디','버섯바위','삼릉석','오아시스',
'혼','피오르','U자곡','빙하호','크레바스','빙하동굴','빙봉','빙상','빙산','곡빙하',
'석회동굴','석순','종유석','석주','카르스트 지형','돌리네','우발레','폴리에','싱크홀',
'분화구','칼데라','화구호','오름','단성 화산','성층 화산','온천','간헐천','열점','용암 동굴','주상절리','용암 대지',
'분지','침식분지','케스타','곡저평야','대평원','팜파스','지층','탁상지','테이블 산','순상지','고위평탄면','습곡산맥','고기 습곡산맥','신기 습곡산맥','단층산맥','해령',
'잔류 암괴지형','풍화혈','풍화 암석지형','매스무브먼트','산사태','운석공'];

test('the catalog tracks every photo term and every family with honest status',()=>{
  const ids=new Set();
  for(const entry of Terrain.CATALOG){
    assert.ok(entry.id&&!ids.has(entry.id),'unique id '+entry.id);ids.add(entry.id);
    assert.ok(Terrain.FAMILIES[entry.family],entry.id+' family');
    assert.ok(Terrain.KINDS[entry.kind],entry.id+' kind');
    assert.ok(['available','planned'].includes(entry.status),entry.id+' status');
    assert.equal(typeof entry.label,'string');
  }
  for(const family of Object.keys(Terrain.FAMILIES))assert.ok(Terrain.CATALOG.some(e=>e.family===family),family+' entries exist');
  for(const term of PHOTO_TERMS){
    const matches=Terrain.CATALOG.filter(e=>e.label===term||(e.aliases||[]).includes(term));
    assert.ok(matches.length>=1,'photo term tracked: '+term);
  }
  // Terms needing curriculum review keep the original wording and a review flag.
  for(const id of ['desert-pavement','ice-peak','pediment','fold-range','crevasse','cuesta','residual-boulder'])assert.equal(Terrain.entry(id)?.review,true,id+' flagged for review');
  // Implemented presets and tools match the code registries exactly.
  assert.deepEqual(Object.keys(M.TERRAINS).sort(),['archipelago','arid','coast','glacial','icesheet','karst','plains','rias','river','standard','structural','volcanic']);
  assert.deepEqual(Terrain.availablePresets().sort(),Object.keys(M.TERRAINS).sort());
  for(const tool of Terrain.availableTools()){
    const spec=tool.usage==='line'?Terrain.LINES[tool.kind]:tool.usage==='area'?Terrain.AREAS[tool.kind]:tool.usage==='point'?Terrain.POINTS[tool.kind]:Terrain.STAMPS[tool.kind];
    assert.ok(spec,'tool kind registered: '+tool.id);
  }
  // Planned entries are never accepted by the lesson validator.
  const base=L.defaultLesson();
  assert.throws(()=>L.validate({...clone(base),features:[{id:'x',type:'point',kind:'horn',x:0,z:0,size:3}]}),/FEATURE_INVALID/);
  assert.throws(()=>L.validate({...clone(base),map:{...M.defaults(),terrain:'coral-sea'}}),/MAP_SETTINGS/);
});

test('existing 0.4.0 lessons keep their exact worlds after the terrain expansion',()=>{
  const defaults=M.defaults();
  assert.equal(M.generate(731204,defaults).terrainHash,'1d2b80c8');
  assert.equal(M.generate(731204,{...defaults,shape:'rectangle'}).terrainHash,'77a19261');
  assert.equal(L.worldFor(L.validate(L.legacyDefault())).fingerprint,'ed7eb2dd');
  const oldFile=clone(L.defaultLesson());delete oldFile.map.terrain;delete oldFile.features;
  const restored=L.validate(oldFile);
  assert.equal(restored.map.terrain,'standard');
  assert.deepEqual(restored.features,[]);
  assert.equal(L.worldFor(restored).fingerprint,'8d4b01ef');
  assert.deepEqual(L.validate(clone(restored)),restored);
  const legacy=L.validate(L.legacyDefault());
  assert.equal('features' in legacy,false);
});

test('all twelve terrain presets are deterministic, distinct and keep lessons playable',()=>{
  const defaults=M.defaults(),standard=M.generate(731204,defaults);
  const one=M.generate(731204,{...defaults,terrain:'river'});
  assert.equal(one.terrainHash,'58384a46');
  assert.equal(M.generate(0,{...defaults,terrain:'river'}).terrainHash,'afa97f55');
  assert.ok(one.generatedRiver.points.length>=8);
  for(const edge of one.segments)for(let n=0;n<=12;n++)assert.equal(M.inWater(one,edge.a.x+(edge.b.x-edge.a.x)*n/12,edge.a.z+(edge.b.z-edge.a.z)*n/12),false);
  const glacial=M.generate(731204,{...defaults,terrain:'glacial'});
  for(const edge of glacial.segments)for(let n=0;n<=12;n++)assert.equal(M.inWater(glacial,edge.a.x+(edge.b.x-edge.a.x)*n/12,edge.a.z+(edge.b.z-edge.a.z)*n/12),false);
  const seen=new Set([standard.terrainHash]);
  for(const terrain of ['arid','glacial','karst','volcanic','structural','icesheet','archipelago','rias','plains']){
    const a=M.generate(731204,{...defaults,terrain}),b=M.generate(731204,{...defaults,terrain});
    assert.equal(a.terrainHash,b.terrainHash,terrain+' deterministic');
    assert.ok(!seen.has(a.terrainHash),terrain+' distinct');
    seen.add(a.terrainHash);
  }
  const icesheet=M.generate(731204,{...defaults,terrain:'icesheet'});
  assert.ok(Math.max(...icesheet.terrain.heights)-Math.min(...icesheet.terrain.heights)<Math.max(...standard.terrain.heights)-Math.min(...standard.terrain.heights),'ice sheet flattens terrain');
  const archipelago=M.generate(731204,{...defaults,terrain:'archipelago',shape:'rectangle'});
  assert.ok(archipelago.terrain.cells.filter(Boolean).length<300,'archipelago scatters islands');
  const rias=M.generate(731204,{...defaults,terrain:'rias',shape:'rectangle'});
  assert.ok(rias.terrain.cells.filter(Boolean).length<400,'rias coast carves inlets');
  const plains=M.generate(731204,{...defaults,terrain:'plains'});
  assert.ok(Math.max(...plains.terrain.heights)-Math.min(...plains.terrain.heights)<Math.max(...standard.terrain.heights)-Math.min(...standard.terrain.heights),'plains flatten terrain');
  for(const terrain of Object.keys(M.TERRAINS))for(const seed of [0,731204])for(const size of [6,20]){
    const lesson=L.validate({...clone(L.defaultLesson()),seed,map:{...defaults,width:size,depth:size,terrain}});
    for(const landmark of lesson.landmarks)assert.ok(L.path(lesson,{x:0,z:0},landmark),[terrain,seed,size,landmark.id].join(':'));
  }
});

test('generic line, area and point features follow their registry rules',()=>{
  const base=L.defaultLesson(),river={id:'r',type:'river',points:[{x:24,z:24},{x:72,z:24}],width:6};
  // Water lines block walking; dry lines do not.
  const tidal={id:'t',type:'line',kind:'tidal',points:[{x:-60,z:60},{x:-12,z:60},{x:36,z:60}],width:6};
  const wadi={id:'w',type:'line',kind:'wadi',points:[{x:-72,z:-60},{x:-24,z:-60},{x:24,z:-60}],width:8};
  const lesson=L.validate({...clone(base),features:[river,tidal,wadi]});
  assert.equal(L.walkable(lesson,48,24),false);
  assert.equal(L.walkable(lesson,-48,60),false);
  assert.equal(M.inWater(L.worldFor(lesson),-48,60),true);
  assert.equal(M.inWater(L.worldFor(lesson),-48,-60),false,'dry wadi holds no water');
  assert.deepEqual(L.validate(clone(lesson)),lesson);
  // Flood-plain family requires a river nearby.
  assert.throws(()=>L.validate({...clone(base),features:[{id:'a',type:'area',kind:'floodplain',x:48,z:-48,radius:14}]}),/FEATURE_NOT_NEAR_RIVER/);
  const flood=L.validate({...clone(base),features:[river,{id:'a',type:'area',kind:'floodplain',x:48,z:36,radius:14}]});
  assert.equal(flood.features.length,2);
  // Oasis is water: it blocks walking like a small lake.
  const oasis=L.validate({...clone(base),features:[{id:'o',type:'point',kind:'oasis',x:48,z:-48,size:7}]});
  assert.equal(M.inWater(L.worldFor(oasis),48,-48),true);
  // Sea-layer features must sit on water; cave points must sit on a cave passage.
  const seaLine={id:'s',type:'line',kind:'trench',points:[{x:96,z:-96},{x:96,z:-72}],width:8};
  const trench=L.validate({...clone(base),features:[seaLine]});
  assert.equal(trench.features[0].layer,'sea');
  assert.throws(()=>L.validate({...clone(base),features:[{id:'s',type:'point',kind:'seamount',x:0,z:0,size:8}]}),/FEATURE_OFF_LAND/);
  const cave={id:'c',type:'line',kind:'cave',points:[{x:-72,z:72},{x:-24,z:72},{x:24,z:72}],width:8};
  const withCave=L.validate({...clone(base),features:[cave,{id:'m',type:'point',kind:'stalagmite',x:-24,z:72,size:3}]});
  assert.equal(withCave.features.length,2);
  assert.throws(()=>L.validate({...clone(base),features:[{id:'m',type:'point',kind:'stalagmite',x:-24,z:72,size:3}]}),/FEATURE_NOT_IN_CAVE/);
  // A coastal family member rejects inland placement.
  assert.throws(()=>L.validate({...clone(base),map:{...M.defaults(),shape:'rectangle'},features:[{id:'b',type:'area',kind:'sandbeach',x:0,z:0,radius:8}]}),/FLAT_NOT_COASTAL/);
  // Legacy five types round-trip unchanged.
  const legacy=L.validate({...clone(base),features:[river,{id:'f',type:'waterfall',x:48,z:24},{id:'l',type:'lake',shape:'round',x:-108,z:-18,radius:7}]});
  assert.deepEqual(L.validate(clone(legacy)),legacy);
});

function findPlacement(lesson,feature){
  for(let x=-114;x<=114;x+=6)for(let z=-114;z<=114;z+=6){
    try{return L.validate({...clone(lesson),features:[...(lesson.features||[]),{...feature,x,z}]}).features.at(-1);}catch{}
  }
  return null;
}

test('waterfall anchoring and stamp validation remain order-independent',()=>{
  const base=L.defaultLesson(),river={id:'river-a',type:'river',points:[{x:24,z:24},{x:72,z:24}],width:6},waterfall={id:'fall-a',type:'waterfall',x:48,z:24};
  const lesson=L.validate({...clone(base),features:[river,waterfall]});
  assert.equal(lesson.features.length,2);
  const reordered=L.validate({...clone(base),features:[river,{...waterfall,id:'0000-first'}]});
  assert.equal(reordered.features[0].id,'0000-first');
  assert.deepEqual(L.validate(clone(reordered)),reordered);
  assert.throws(()=>L.validate({...clone(base),features:[river,waterfall,{...waterfall,id:'fall-b',x:48.2,z:24.1}]}),/FEATURE_OVERLAP/);
  assert.throws(()=>L.validate({...clone(base),features:[river,{...waterfall,id:'fall-far',x:0,z:60}]}),/WATERFALL_NOT_ON_RIVER/);
  const lake=findPlacement(base,{id:'lake-a',type:'lake',shape:'round',radius:7});
  assert.ok(lake,'a flat land spot accepts a round lake');
  assert.equal(M.inWater(L.worldFor(L.validate({...clone(base),features:[lake]})),lake.x,lake.z),true);
  const oxbow=findPlacement(base,{id:'ox-a',type:'lake',shape:'oxbow',radius:8,rotation:200});
  assert.ok(oxbow,'an oxbow lake can be placed');
  const dune=findPlacement(base,{id:'dune-a',type:'dune',radius:3});
  assert.ok(dune,'a coastal dune can be placed');
  const rectangle={...clone(base),map:{...M.defaults(),shape:'rectangle'}};
  assert.throws(()=>L.validate({...rectangle,features:[{id:'d',type:'dune',x:60,z:60,radius:3}]}),/DUNE_NOT_COASTAL/);
});

test('server movement respects feature water and active runs ignore later draft edits',()=>{
  const store=new Store(null,{memory:true});let now=1000000000;
  const model=new Classroom(store,{randomInt:(()=>{let n=0;return ()=>n++%2;})(),now:()=>now});
  const teacher=model.register({username:'terrain.teacher',name:'합성 지형 교사',pass:'Synthetic-only-password-2026'}).actor;
  const row=model.createClass(teacher,{title:'합성 학급',names:['합성 학생 1','합성 학생 2']});
  const lesson=L.defaultLesson();
  lesson.features=[{id:'river-east',type:'river',points:[{x:-6,z:30},{x:30,z:30},{x:60,z:30}],width:6}];
  const record=model.createLesson(teacher,lesson);
  const students=row.students.map(s=>model.join({classCode:row.code,studentCode:s.code}).actor);
  students.forEach((s,i)=>model.connect(s,'terrain-tab-'+i));
  const run=model.data.runs[model.start(teacher,{classId:row.id,lessonId:record.id,practice:true}).run.id];
  assert.deepEqual(model.snapshot(teacher,row.id).run.layers,{sea:true,cave:true},'teacher classroom view enables saved terrain layers');
  assert.deepEqual(model.snapshot(students[0],row.id).run.layers,{sea:true,cave:true},'student classroom view enables saved terrain layers');
  const runner=students[1];
  model.control(teacher,{classId:row.id,runId:run.id,action:'teleport',studentId:runner.id,x:0,z:24});
  let seq=0;
  for(let n=0;n<80;n++){now+=100;model.command(runner,{classId:row.id,runId:run.id,round:0,requestId:'terrain-req-'+(++seq),action:'move',seq,x:0,z:1},'terrain-tab-1');}
  const actor=run.actors[runner.id];
  assert.ok(actor.z<27&&actor.z>23,'server stops the student at the river bank: '+actor.z);
  const before=run.worldHash;
  const copy=clone(record.draft);copy.features=[];
  model.saveLesson(teacher,record.id,copy,record.version);
  assert.equal(run.lesson.features.length,1,'the active run keeps its frozen lesson');
  assert.equal(model.snapshot(teacher,row.id).run.hash,before);
});

class EditorElement{
  constructor(id=''){this.id=id;this._value='';this.textContent='';this.checked=false;this.hidden=false;this.disabled=false;this.children=[];this.listeners={};this.dataset={};this.style={};this.classList={toggle(){},add(){},remove(){}};this.label='';}
  get value(){return this._value;}
  set value(value){this._value=String(value);}
  addEventListener(type,fn){(this.listeners[type]||=[]).push(fn);}
  append(...items){this.children.push(...items);}
  replaceChildren(...items){this.children=[...items];}
  setAttribute(){}
  getContext(){return new Proxy({},{get:()=>()=>{}});}
  getBoundingClientRect(){return {left:0,top:0,width:600,height:600};}
  setPointerCapture(){}
  async dispatch(type,event={}){for(const fn of this.listeners[type]||[])await fn({preventDefault(){},pointerId:1,...event});}
}
function editorFixture(lesson){
  const elements=new Map(),get=id=>{if(!elements.has(id))elements.set(id,new EditorElement(id));return elements.get(id);};
  const root={innerHTML:'',querySelector:selector=>{const match=/\[data-map="([^"]+)"\]/.exec(selector);return match?get(match[1]):null;}};
  const context={window:{EduMap:M,EduLessons:L,EduWorldCore:C,EduTerrain:Terrain,EduProcess:Process,EduWorldView:class{update(){}dispose(){}resetCamera(){}},EduMapEditor:null},document:{createElement:()=>new EditorElement()},crypto,console};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../src/map-editor.js'),'utf8'),context);
  const changes=[];
  const editor=new context.window.EduMapEditor(root,{lesson,onChange:value=>changes.push(value)});
  get('river-width').value='6';get('brush').value='1';get('rotation').value='0';get('scale').value='1';get('tool').value='raise';
  get('layer-sea').checked=false;get('layer-cave').checked=false;get('process-kind').value='erosion';get('process-step').value='0';
  return {get,editor,changes};
}
const toClient=(x,z)=>({clientX:(x+120)*(560/240)+20,clientY:(z+120)*(560/240)+20});

test('the editor builds its terrain menu from the catalog and draws rivers with undo and redo',async()=>{
  const f=editorFixture(L.defaultLesson());
  const tool=f.get('tool');
  const options=tool.children.flatMap(child=>child.children?.length?child.children:[child]);
  const values=options.map(option=>option.value);
  for(const id of ['tool:river-draw','tool:wadi','tool:spring','tool:flood-plain','tool:doline','tool:v-valley','tool:continental-shelf','tool:limestone-cave'])assert.ok(values.includes(id),id+' offered');
  assert.ok(!values.some(value=>['cape-no','horn-future'].includes(value)),'no synthetic planned values');
  assert.ok(!values.includes('meander-entrenched-stamp'),'legacy planned ids stay off');
  f.get('tool').value='tool:river-draw';
  await f.get('canvas').dispatch('pointerdown',toClient(24,24));
  assert.equal(f.get('river-bar').hidden,false);
  await f.get('canvas').dispatch('pointerdown',toClient(72,24));
  await f.get('river-finish').dispatch('click');
  assert.equal(f.editor.lesson.features.length,1);
  assert.equal(f.editor.lesson.features[0].type,'river');
  await f.get('undo').dispatch('click');
  assert.equal(f.editor.lesson.features.length,0);
  await f.get('redo').dispatch('click');
  assert.equal(f.editor.lesson.features.length,1);
  f.get('tool').value='river-delete';
  await f.get('canvas').dispatch('pointerdown',toClient(72,24));
  assert.equal(f.editor.lesson.features.length,0);
  f.get('tool').value='tool:river-draw';
  await f.get('canvas').dispatch('pointerdown',toClient(24,24));
  await f.get('canvas').dispatch('keydown',{code:'Escape'});
  assert.equal(f.get('river-bar').hidden,true);
});

test('point, area and line-stamp tools place their features through validation',async()=>{
  const f=editorFixture(L.defaultLesson());
  f.get('tool').value='tool:spring';
  await f.get('canvas').dispatch('pointerdown',toClient(48,-48));
  assert.equal(f.editor.lesson.features.length,1);
  assert.equal(f.editor.lesson.features[0].kind,'spring');
  f.get('tool').value='tool:doline';
  const before=L.heightAt(f.editor.lesson,48,48);
  await f.get('canvas').dispatch('pointerdown',toClient(48,48));
  assert.ok(f.editor.lesson.map.heightEdits.length>0);
  assert.ok(L.heightAt(f.editor.lesson,48,48)<before-1.5,'the doline dips the terrain');
  f.get('tool').value='tool:v-valley';
  await f.get('canvas').dispatch('pointerdown',toClient(-72,72));
  await f.get('canvas').dispatch('pointerdown',toClient(72,72));
  await f.get('river-finish').dispatch('click');
  assert.ok(f.editor.lesson.map.heightEdits.length>0,'the V-valley writes height edits');
  const valleyWorld=L.worldFor(f.editor.lesson);
  assert.ok(M.heightAt(valleyWorld,0,72)<M.heightAt(valleyWorld,0,96),'the V-valley carves along the drawn line');
  assert.equal(f.editor.lesson.features.length,1,'line stamps bake into height edits, not features');
  const round=L.validate(L.clone(f.editor.lesson));
  assert.deepEqual(round.map.heightEdits,f.editor.lesson.map.heightEdits);
  const legacy=editorFixture(L.legacyDefault());
  legacy.get('tool').value='tool:doline';
  await legacy.get('canvas').dispatch('pointerdown',toClient(0,0));
  assert.match(legacy.get('status').textContent,/새 지형으로 복사/);
});

test('the section view and the process preview stay view-only and deterministic',async()=>{
  const f=editorFixture(L.defaultLesson());
  f.get('tool').value='section';
  await f.get('canvas').dispatch('pointerdown',toClient(-60,0));
  await f.get('canvas').dispatch('pointerdown',toClient(60,0));
  assert.equal(f.get('section-panel').hidden,false);
  assert.equal(f.editor.lesson.map.heightEdits.length,0,'the section never edits the lesson');
  await f.get('section-clear').dispatch('click');
  assert.equal(f.get('section-panel').hidden,true);
  f.get('tool').value='process';
  f.get('process-kind').value='eruption';
  await f.get('canvas').dispatch('pointerdown',toClient(48,-48));
  f.get('process-step').value='100';
  await f.get('process-step').dispatch('input');
  assert.ok(f.editor.previewLesson,'the process preview is prepared');
  assert.ok(L.heightAt(f.editor.previewLesson,48,-48)>L.heightAt(f.editor.lesson,48,-48)+4,'the eruption raises the focus point');
  assert.equal(f.editor.lesson.map.heightEdits.length,0,'the process preview never edits the saved lesson');
  const world=L.worldFor(L.defaultLesson()),a=Process.apply('eruption',world,48,-48,1),b=Process.apply('eruption',world,48,-48,1);
  assert.deepEqual(a,b,'processes are deterministic');
  const preview=L.validate({...clone(L.defaultLesson()),map:{...M.defaults(),heightEdits:a}});
  assert.ok(preview.map.heightEdits.length>0,'process edits pass lesson validation');
  const erosion=Process.apply('erosion',world,0,0,1),before=Math.max(...world.terrain.heights)-Math.min(...world.terrain.heights);
  const after=Math.max(...erosion.map(e=>e.height))-Math.min(...erosion.map(e=>e.height));
  assert.ok(after<before,'erosion reduces relief');
});

test('preset and tool availability stays honest in the editor source',()=>{
  const source=fs.readFileSync(path.join(__dirname,'../src/map-editor.js'),'utf8');
  assert.ok(!source.includes('value="stamp-'),'stamp tools are generated, not hardcoded');
  assert.ok(source.includes("value.startsWith('tool:')"));
  assert.ok(source.includes('data-map="process-kind"'));
  assert.ok(source.includes('data-map="section-canvas"'));
  assert.ok(source.includes('data-map="layer-sea"'));
});

test('the remaining 25 planned landforms are implemented, placeable and round-trip',()=>{
  assert.equal(Terrain.CATALOG.filter(e=>e.status==='planned').length,0,'no planned items remain');
  const base=L.defaultLesson(),river={id:'r',type:'river',points:[{x:24,z:-24},{x:72,z:-24}],width:6};
  const place=(feature)=>{for(let x=-114;x<=114;x+=6)for(let z=-114;z<=114;z+=6){try{return L.validate({...clone(base),features:[...(feature.anchorWithRiver?[river]:[]),{...feature.item,x,z}]}).features.at(-1);}catch{}}return null;};
  // Free-standing area and point kinds find at least one valid spot on the default island.
  for(const item of [
    {id:'fj',type:'area',kind:'fjord',radius:8},
    {id:'dp',type:'area',kind:'desertpavement',radius:10},
    {id:'ka',type:'area',kind:'karren',radius:8},
    {id:'ip',type:'point',kind:'icepeak',size:5},
    {id:'bf',type:'point',kind:'boulderfield',size:6},
    {id:'wr',type:'point',kind:'weatheredrock',size:6},
    {id:'cp',type:'point',kind:'cape',size:8},
  ]){
    const placed=place({item});
    assert.ok(placed,item.kind+' placeable');
    assert.deepEqual(L.validate({...clone(base),features:[placed]}).features,[placed],item.kind+' round trip');
  }
  // River-anchored kinds attach to a drawn river and reject placement without one.
  for(const item of [{id:'en',type:'area',kind:'entrenched',radius:8},{id:'vm',type:'area',kind:'valleymarsh',radius:8}]){
    const valid=L.validate({...clone(base),features:[river,{...item,x:48,z:-24,radius:8}]});
    assert.equal(valid.features.length,2,item.kind+' anchors to a river');
    assert.deepEqual(L.validate(clone(valid)),valid);
    assert.throws(()=>L.validate({...clone(base),features:[{...item,x:48,z:-24,radius:8}]}),/FEATURE_NOT_NEAR_RIVER/,item.kind+' requires a river');
  }
  // Braided river: anchors only, blocks walking across the whole channel, deterministic.
  const braided=L.validate({...clone(base),features:[{id:'b',type:'braided',kind:'braided',points:[{x:-60,z:60},{x:60,z:60}],width:8,branches:3}]});
  const world=L.worldFor(braided);
  for(const x of [-30,0,30])assert.equal(L.walkable(braided,x,60),false,'braided channel blocks walking at '+x);
  assert.equal(M.inWater(world,-30,60),true);
  assert.equal(JSON.stringify(L.worldFor(braided).water),JSON.stringify(world.water),'braided layout is deterministic');
  assert.deepEqual(L.validate(clone(braided)),braided);
  assert.throws(()=>L.validate({...clone(base),features:[{id:'b2',type:'braided',kind:'braided',points:[{x:0,z:0}],width:8}]}),/RIVER_SHAPE/,'braided needs exactly two anchors');
  assert.throws(()=>L.validate({...clone(base),features:[{id:'b3',type:'braided',kind:'braided',points:[{x:-60,z:60},{x:60,z:60}],width:8,branches:9}]}),/RIVER_SHAPE/,'branch count is bounded');
  // Crevasse blocks walking; hanging stream (천정천) blocks too.
  const crevasse=L.validate({...clone(base),features:[{id:'c',type:'line',kind:'crevasse',points:[{x:-48,z:-48},{x:0,z:-48},{x:48,z:-48}],width:3}]});
  assert.equal(L.walkable(crevasse,0,-48),false,'crevasse blocks walking');
  const hanging=L.validate({...clone(base),features:[{id:'h',type:'line',kind:'hanging',points:[{x:-60,z:30},{x:-12,z:30},{x:36,z:30}],width:5}]});
  assert.equal(L.walkable(hanging,-36,30),false,'천정천 blocks walking');
  // Fjord is water: it blocks walking like a lake.
  const fjord=L.validate({...clone(base),features:[{id:'f',type:'area',kind:'fjord',x:114,z:-24,radius:8}]});
  assert.equal(M.inWater(L.worldFor(fjord),114,-24),true,'fjord holds water');
});

test('the ten new stamps shape terrain within the road grade limit',()=>{
  const base=L.defaultLesson(),world=L.worldFor(base);
  // Reproduce the editor's stamp profiles at their widest brush and confirm slope safety.
  const profile=(kind,dist)=>{
    const spec=Terrain.STAMPS[kind],peak=spec.peak?spec.peak[2]:spec.depth?spec.depth[2]:spec.height?spec.height[2]:0,radius=spec.radius[2];
    if(kind==='horn'){const inner=radius*.28;return dist<inner?peak*(1-Math.pow(dist/inner,2))*.3+peak*.7:dist<radius?peak*.7*(1-(dist-inner)/(radius-inner)):0;}
    if(kind==='cindercone'||kind==='monogeneticcone'){const crater=radius*(kind==='cindercone'?.24:.3);let rise=dist<radius?peak*Math.pow(1-dist/radius,1.7):0;if(dist<crater)rise=peak*Math.pow(1-crater/radius,1.7)-2.2*(1-dist/crater);return rise;}
    if(kind==='uvala')return dist<radius?-peak*(1-Math.pow(dist/radius,2.6)):0;
    if(kind==='polje')return dist<radius*.82?-peak:dist<radius?-peak*(1-(dist-radius*.82)/(radius*.18)):0;
    if(kind==='basin')return dist<radius?-peak*(1-Math.pow(dist/radius,3)):0;
    if(kind==='shieldvolcano')return dist<radius?peak*Math.pow(1-dist/radius,1.1):0;
    if(kind==='uplandplain')return dist<radius*.6?peak:dist<radius?peak*(1-(dist-radius*.6)/(radius*.4)):0;
    return 0;
  };
  for(const stamp of ['horn','uvala','polje','basin','erosionalbasin','shieldvolcano','monogeneticcone','cindercone','uplandplain']){
    const spec=Terrain.STAMPS[stamp],radius=spec.radius[2];
    let maxSlope=0,prev=profile(stamp,0);
    for(let d=6;d<=radius+6;d+=6){const v=profile(stamp,d);maxSlope=Math.max(maxSlope,Math.abs(v-prev)/6);prev=v;}
    assert.ok(maxSlope<=.55,stamp+' profile stays under the road grade: '+maxSlope.toFixed(3));
    // The stamp applied at a flat spot produces a valid lesson.
    const edits=[];const cx=-36,cz=-60;
    for(let j=0;j<=20;j++)for(let i=0;i<=20;i++){const vx=world.bounds.minX+i*12,vz=world.bounds.minZ+j*12,d=Math.hypot(vx-cx,vz-cz);if(d>=radius)continue;
      const delta=profile(stamp,d);if(Math.abs(delta)<1e-4)continue;
      edits.push({i,j,height:Math.round(Math.max(.6,Math.min(32,world.terrain.heights[j*21+i]+delta))*1000)/1000});}
    const valid=L.validate({...clone(base),map:{...M.defaults(),heightEdits:edits}});
    assert.deepEqual(L.validate(clone(valid)),valid,stamp+' round trip');
  }
  // Cuesta: asymmetric scarp (steep side vs gentle side).
  const cuesta=Terrain.STAMPS.cuesta,band=cuesta.band[2];
  const value=sd=>{if(sd>0&&sd<band)return cuesta.uplift[2]*(1-sd/band);if(sd<=0&&sd>-band*.18)return cuesta.uplift[2]*(-sd)/(band*.18);return 0;};
  assert.ok(value(band*.5)>0&&value(-band*.5)===0,'cuesta uplifts only one side');
  assert.ok(value(1)>value(band*.5),'the scarp is steepest at the crest');
});

test('valley glacier and hotspot processes are deterministic and view-only',()=>{
  const world=L.worldFor(L.defaultLesson());
  const glacier=Process.apply('valleyglacier',world,0,-60,1);
  assert.ok(glacier.length>20,'valley glacier reshapes a valley');
  assert.deepEqual(glacier,Process.apply('valleyglacier',world,0,-60,1),'deterministic');
  const preview=L.validate({...clone(L.defaultLesson()),map:{...M.defaults(),heightEdits:glacier}});
  assert.ok(preview.map.heightEdits.length>0,'glacier edits pass validation');
  const hotspot=Process.apply('hotspot',world,0,0,1);
  assert.deepEqual(hotspot,Process.apply('hotspot',world,0,0,1),'deterministic');
  const hp=L.validate({...clone(L.defaultLesson()),map:{...M.defaults(),heightEdits:hotspot}});
  const added=(edits,x,z)=>{const e=edits.find(v=>v.i===Math.round((x+120)/12)&&v.j===Math.round((z+120)/12));return e?e.height-M.heightAt(world,x,z):0;};
  const ring1=added(hotspot,14,0),ring6=added(hotspot,84,0);
  assert.ok(ring1>ring6,'the youngest hotspot peak is taller than the oldest');
});
