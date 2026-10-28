'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const path = require('node:path');
const fs = require('node:fs');
const vm = require('node:vm');

const Core = require('../src/core.js');
const MapModule = require('../src/map.js');
const Lessons = require('../src/lessons.js');
const { Classroom, Fault } = require('../server/classroom.cjs');

// Mock in-memory store for classroom
class MockStore {
  constructor() {
    this.data = {
      teachers: {},
      invites: {},
      classes: {},
      lessons: {},
      sessions: {},
      runs: {}
    };
  }
  save() {}
}

class EditorElement {
  constructor(id='') {
    this.id = id;
    this._value = '';
    this.textContent = '';
    this.checked = false;
    this.hidden = false;
    this.disabled = false;
    this.children = [];
    this.listeners = {};
    this.dataset = {};
    this.style = {};
    this.classList = { toggle(){}, add(){}, remove(){} };
    this.label = '';
  }
  get value() { return this._value; }
  set value(v) { this._value = String(v); }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = [...items]; }
  setAttribute() {}
  closest() { return { insertAdjacentHTML() {} }; }
  getContext() { return new Proxy({}, { get: () => () => {} }); }
  getBoundingClientRect() { return { left: 0, top: 0, width: 600, height: 600 }; }
  setPointerCapture() {}
  insertAdjacentHTML() {}
}

function editorFixture(lesson) {
  const elements = new Map();
  const get = id => {
    if (!elements.has(id)) elements.set(id, new EditorElement(id));
    return elements.get(id);
  };
  const root = {
    innerHTML: '',
    querySelector: selector => {
      const match = /\[data-map="([^"]+)"\]/.exec(selector);
      return match ? get(match[1]) : null;
    },
    insertAdjacentHTML() {}
  };
  const context = {
    window: {
      EduMap: MapModule,
      EduLessons: Lessons,
      EduWorldCore: Core,
      EduTerrain: require('../src/terrain.js'),
      EduProcess: require('../src/process.js'),
      EduAssets: require('../src/assets.js'),
      EduSpaces: require('../src/spaces.js'),
      EduWorldView: class { update() {} dispose() {} resetCamera() {} },
      EduMapEditor: null
    },
    document: { createElement: () => new EditorElement() },
    crypto,
    console
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../src/map-editor.js'), 'utf8'), context);
  const changes = [];
  const editor = new context.window.EduMapEditor(root, { lesson, onChange: v => changes.push(v) });
  get('river-width').value = '6.4';
  get('brush').value = '1';
  get('rotation').value = '0';
  get('scale').value = '1';
  get('tool').value = 'raise';
  get('road-elevation').value = '0';
  get('snap').checked = true;
  get('snap-road').checked = true;
  get('layer-sea').checked = false;
  get('layer-cave').checked = false;
  get('process-kind').value = 'erosion';
  get('process-step').value = '0';
  get('width').value = '20';
  get('depth').value = '20';
  get('shape').value = 'rectangle';
  get('terrain').value = 'standard';
  get('relief').value = 'flat';
  get('elevation').value = '8';
  get('layout').value = 'town';
  return { get, editor, changes, context };
}

test('Walk controls start, move, reset and exit through their actual click handlers', () => {
  const f = editorFixture(Lessons.defaultLesson('science', 731204));
  const click = id => {
    assert.ok(f.get(id).listeners.click?.length, `${id} must have a click handler`);
    for (const handler of f.get(id).listeners.click) handler();
  };
  click('walk-mode');
  assert.equal(f.editor.walkMode, true);
  assert.equal(f.editor.view.editorWalk, true);
  f.editor.moveWalkAvatar(1, 0);
  assert.ok(f.editor.walkPos.x > 0);
  click('walk-reset');
  assert.equal(f.editor.walkPos.x, 0);
  click('walk-exit');
  assert.equal(f.editor.walkMode, false);
  assert.equal(f.editor.view.editorWalk, false);
  assert.equal(f.get('walk-reset').hidden, true);
});

test('Real Three scene builds completely and renders preview and walking avatar', () => {
  const Three = require('../vendor/three.min.js');
  let renders = 0;
  const renderer = { setPixelRatio(){}, setSize(){}, render(){ renders++; } };
  const context = {
    window: {
      THREE: { ...Three, WebGLRenderer: class { constructor(){ return renderer; } } },
      EduMap: MapModule, EduTerrain: require('../src/terrain.js'), EduLessons: Lessons,
      addEventListener(){}, removeEventListener(){}
    },
    document: { createElement: () => new EditorElement() },
    performance: { now: () => 100 }, devicePixelRatio: 1,
    requestAnimationFrame: () => 1, cancelAnimationFrame(){}, console
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../src/view.js'), 'utf8'), context);
  const lesson = Lessons.defaultLesson('science', 731204);
  const view = new context.window.EduWorldView(new EditorElement(), { editor: true });
  view.update({ actor: { id: 'preview', role: 'teacher' }, run: { lesson, hash: Lessons.worldFor(lesson).fingerprint, players: [] } });
  view.frame(100);
  assert.equal(renders, 1);
  assert.ok(view.me && view.marker && view.voxels, 'Scene initialization must reach the final objects');
  assert.equal(view.teacherLabelSprite.parent, view.teacherGroup);
  view.editorWalk = true;
  view.editorWalkPos = { x: 4.8, y: 3, z: 0, heading: 1 };
  view.frame(116);
  assert.equal(renders, 2);
  assert.equal(view.teacherGroup.visible, true);
  assert.equal(view.teacherGroup.position.x, 4.8);
  const ground = view.pickGround(300, 300);
  assert.ok(ground && Number.isFinite(ground.x) && Number.isFinite(ground.z), 'Scene picking hits actual terrain');
  view.showPlacement(ground, {width:4, depth:5});
  assert.equal(view.placementPreview.parent, view.scene);
  view.showPlacement(ground, {width:6, depth:2, points:[ground,{x:ground.x+12,z:ground.z}]});
  view.hidePlacement();
  assert.equal(view.placementPreview, null, 'Ghost removal works with bundled Three r128');
  view.placementMode=true;
  view.down({button:0,clientX:300,clientY:300,pointerId:1});
  assert.equal(view.drag,null,'Placement clicks must not start camera rotation');
  view.down({button:2,clientX:300,clientY:300,pointerId:1});
  view.move({clientX:320,clientY:310,pointerId:1});
  assert.ok(Math.abs(view.panX)+Math.abs(view.panZ)>0,'Right dragging pans the camera');
  view.up();
});

test('Roadside building alignment keeps the entire footprint outside the road on either side', () => {
  const lesson=Lessons.defaultLesson('science',731204);
  lesson.map.buildMode='nature';lesson.map.roadMode='manual';lesson.landmarks=[];
  lesson.map.roadGraph={version:2,nodes:[{id:'a',x:-36,z:0},{id:'b',x:36,z:0}],segments:[{id:'ab',from:'a',to:'b',width:6.4}]};
  const f=editorFixture(lesson);f.get('road-align').checked=true;f.get('road-setback').value='1.5';
  for(const side of [-1,1]){
    const placement=f.editor.nearestRoadsidePlacement(0,side*12,'builtin:building',0,1,Lessons.worldFor(lesson));
    assert.ok(placement);
    assert.ok(placement.z*side >= 3.2+1.5+2.25-.01, 'Center must sit beyond road half-width + setback + half-depth');
  }
});

test('Requirement A: New map buildMode options (town vs nature), deterministic seed, and fingerprint', () => {
  const townOpts = MapModule.defaults();
  townOpts.buildMode = 'town';
  const townWorld = MapModule.generate(731204, townOpts);
  assert.equal(townWorld.buildings.length, 182, 'Town mode seed 731204 must have exactly 182 buildings');
  assert.equal(townWorld.trees.length, 132, 'Town mode seed 731204 must have exactly 132 trees');
  assert.ok(townWorld.segments.length > 0, 'Town mode must generate road segments');

  assert.equal(typeof townWorld.fingerprint, 'string', 'townWorld.fingerprint must be a string');
  assert.ok(townWorld.fingerprint.length > 0, 'townWorld.fingerprint must not be empty');

  for (const tree of townWorld.trees) {
    assert.ok(typeof tree.id === 'string' && tree.id.startsWith('tree_'), 'Every generated tree must have a stable tree_* id');
  }

  const natureOpts = MapModule.defaults();
  natureOpts.buildMode = 'nature';
  const natureWorld = MapModule.generate(731204, natureOpts);
  assert.equal(natureWorld.buildings.length, 0, 'Nature mode must not generate buildings');
  assert.equal(natureWorld.segments.length, 0, 'Nature mode without manual roads must have empty roads');
  assert.equal(natureWorld.trees.length, townWorld.trees.length, 'Nature mode must preserve exact same tree count (132)');

  for (let i = 0; i < townWorld.trees.length; i++) {
    assert.equal(natureWorld.trees[i].x, townWorld.trees[i].x, `Tree ${i} X must match`);
    assert.equal(natureWorld.trees[i].z, townWorld.trees[i].z, `Tree ${i} Z must match`);
    assert.equal(natureWorld.trees[i].id, townWorld.trees[i].id, `Tree ${i} ID must match`);
  }

  const natureManualOpts = MapModule.defaults();
  natureManualOpts.buildMode = 'nature';
  natureManualOpts.roadMode = 'manual';
  natureManualOpts.roadGraph = {
    version: 2,
    nodes: [
      { id: 'n1', x: 0, y: 0, z: 0 },
      { id: 'n2', x: 20, y: 0, z: 0 }
    ],
    segments: [
      { id: 's1', from: 'n1', to: 'n2', width: 6.4, type: 'ground' }
    ]
  };
  const natureManualWorld = MapModule.generate(731204, natureManualOpts);
  assert.equal(natureManualWorld.segments.length, 1, 'Nature mode must preserve manual roads when roadMode=manual');
  assert.equal(natureManualWorld.nodes.length, 2, 'Nature mode must preserve manual nodes');

  const defaultOpts = MapModule.defaults();
  const defaultWorld = MapModule.generate(731204, defaultOpts);
  assert.equal(typeof defaultWorld.fingerprint, 'string');
  assert.equal(defaultWorld.fingerprint, townWorld.fingerprint, 'Town mode fingerprint must match legacy fingerprint exactly');
  assert.equal(defaultWorld.trees.length, townWorld.trees.length);
  assert.equal(defaultWorld.buildings.length, townWorld.buildings.length);
});

test('Requirement B: Tree collision detection via MapEditor.commit (Rotated OBB, bridge clearance, persistence after demolition)', () => {
  const baseLesson = Lessons.defaultLesson('english', 731204);
  const world = Lessons.worldFor(baseLesson);
  const targetTree = world.trees[0];
  assert.ok(targetTree, 'World must have trees');

  const f = editorFixture(baseLesson);

  // 1. Direct asset placement on targetTree triggers real MapEditor.commit() rotated OBB detection
  const collidingAsset = {
    id: 'asset-colliding',
    assetId: 'builtin:building',
    x: targetTree.x,
    z: targetTree.z,
    rotation: 45,
    scale: 1
  };
  const nextLesson = Lessons.clone(f.editor.lesson);
  nextLesson.assets = [collidingAsset];
  f.editor.commit(nextLesson, 'Place colliding asset');

  assert.ok(f.editor.lesson.clearedTrees.includes(targetTree.id), 'MapEditor.commit() must automatically detect rotated OBB collision and add tree to clearedTrees');

  // Verify tree is removed in rendered world
  const renderedWorld = Lessons.worldFor(f.editor.lesson);
  assert.ok(!renderedWorld.trees.some(t => t.id === targetTree.id), 'Cleared tree must not appear in rendered world.trees');

  // 2. Bridge vertical clearance test in MapEditor.commit()
  // High bridge (elev = 8.0) over targetTree with tree height ~2.5m (deck clearance >= 3.0m) preserves tree
  const treeBaseY = targetTree.baseY || 0;
  const highBridgeLesson = Lessons.clone(baseLesson);
  highBridgeLesson.map.roadMode = 'manual';
  highBridgeLesson.map.roadGraph = {
    version: 2,
    nodes: [
      { id: 'hb1', x: targetTree.x - 20, y: treeBaseY + 8.0, z: targetTree.z },
      { id: 'hb2', x: targetTree.x + 20, y: treeBaseY + 8.0, z: targetTree.z }
    ],
    segments: [
      { id: 's-high-bridge', from: 'hb1', to: 'hb2', width: 6.4, type: 'bridge' }
    ]
  };
  const fHigh = editorFixture(highBridgeLesson);
  fHigh.editor.commit(highBridgeLesson, 'Place high bridge');
  assert.ok(!fHigh.editor.lesson.clearedTrees.includes(targetTree.id), 'High bridge (>= 3.0m clearance) must preserve tree');

  // Low bridge (elev = 2.0) over targetTree (deck clearance < 3.0m) removes tree
  const lowBridgeLesson = Lessons.clone(baseLesson);
  lowBridgeLesson.map.roadMode = 'manual';
  lowBridgeLesson.map.roadGraph = {
    version: 2,
    nodes: [
      { id: 'lb1', x: targetTree.x - 20, y: treeBaseY + 2.0, z: targetTree.z },
      { id: 'lb2', x: targetTree.x + 20, y: treeBaseY + 2.0, z: targetTree.z }
    ],
    segments: [
      { id: 's-low-bridge', from: 'lb1', to: 'lb2', width: 6.4, type: 'bridge' }
    ]
  };
  const fLow = editorFixture(lowBridgeLesson);
  fLow.editor.commit(lowBridgeLesson, 'Place low bridge');
  assert.ok(fLow.editor.lesson.clearedTrees.includes(targetTree.id), 'Low bridge (< 3.0m clearance) must remove tree');

  // 3. Persistence after demolition
  const demolishLesson = Lessons.clone(f.editor.lesson);
  demolishLesson.assets = []; // Demolish asset
  f.editor.commit(demolishLesson, 'Demolish asset');
  assert.ok(f.editor.lesson.clearedTrees.includes(targetTree.id), 'Demolishing asset must NOT respawn cleared tree');
  const worldAfterDemolish = Lessons.worldFor(f.editor.lesson);
  assert.ok(!worldAfterDemolish.trees.some(t => t.id === targetTree.id), 'Tree remains absent after demolition');

  // JSON round-trip maintains clearedTrees
  const jsonStr = JSON.stringify(f.editor.lesson);
  const parsed = JSON.parse(jsonStr);
  const draft = Lessons.validateDraft(parsed);
  assert.ok(draft.clearedTrees.includes(targetTree.id), 'clearedTrees must persist across JSON round trips');
});

test('Requirement C: Nature mode applies empty draft, landmarks emptied, Undo/Redo/Save consistency, Readiness check, and Execution blocking', () => {
  const f = editorFixture(Lessons.defaultLesson('english', 731204));
  assert.equal(f.editor.lesson.landmarks.length, 5, 'Town lesson starts with 5 default landmarks');

  // 1. applySettings with nature mode
  f.get('buildMode').value = 'nature';
  f.get('width').value = '20';
  f.get('depth').value = '20';
  f.get('shape').value = 'rectangle';
  f.get('terrain').value = 'standard';
  f.get('relief').value = 'flat';
  f.get('elevation').value = '8';
  f.get('layout').value = 'town';

  f.editor.applySettings();

  assert.equal(f.editor.lesson.map.buildMode, 'nature', 'Map buildMode must be nature');
  assert.equal(f.editor.lesson.map.roadMode, 'manual', 'Nature mode switches roadMode to manual');
  assert.equal(f.editor.lesson.map.roadGraph.segments.length, 0, 'Road network must be empty');
  assert.equal(f.editor.lesson.landmarks.length, 0, 'Nature mode must empty all destination landmarks');
  assert.equal(f.editor.lesson.assets.length, 0, 'Assets must be empty');

  // 2. Undo / Redo consistency
  f.editor.undo();
  assert.equal(f.editor.lesson.landmarks.length, 5, 'Undo must restore the 5 default landmarks');
  assert.equal(f.editor.lesson.map.buildMode, 'town', 'Undo restores town mode');

  f.editor.redo();
  assert.equal(f.editor.lesson.landmarks.length, 0, 'Redo must re-apply nature mode and empty landmarks');
  assert.equal(f.editor.lesson.map.buildMode, 'nature', 'Redo re-applies nature mode');

  // 3. SaveDraft consistency
  const savedDraft = f.editor.saveDraft();
  assert.equal(savedDraft.landmarks.length, 0, 'saveDraft must have empty landmarks');
  assert.equal(savedDraft.map.buildMode, 'nature');

  // 4. Readiness check on empty draft
  let readiness = Lessons.checkReadiness(f.editor.lesson);
  assert.equal(readiness.ready, false, 'Empty draft must not be ready');
  assert.ok(readiness.reasons.some(r => r.includes('목적지')), 'Readiness must report missing landmarks in Korean');

  // 5. Strict validate() blocking
  assert.throws(() => {
    Lessons.validate(f.editor.lesson);
  }, /LANDMARKS_INVALID|DESTINATION_COUNT_INVALID|ROAD_GRAPH_EMPTY|ROAD_SPAWN_DISCONNECTED/);

  // 6. Stepwise addition until ready
  const stepwiseLesson = Lessons.clone(f.editor.lesson);
  stepwiseLesson.map.roadGraph.nodes.push(
    { id: 'n1', x: 0, y: 0, z: 0 },
    { id: 'n2', x: 0, y: 0, z: -12 },
    { id: 'n3', x: -18, y: 0, z: -14.4 },
    { id: 'n4', x: 18, y: 0, z: -14.4 }
  );
  stepwiseLesson.map.roadGraph.segments.push(
    { id: 's1', from: 'n1', to: 'n2', width: 6.4, type: 'ground' },
    { id: 's2', from: 'n2', to: 'n3', width: 6.4, type: 'ground' },
    { id: 's3', from: 'n2', to: 'n4', width: 6.4, type: 'ground' }
  );
  readiness = Lessons.checkReadiness(stepwiseLesson);
  assert.equal(readiness.ready, false);

  stepwiseLesson.landmarks.push(
    { id: 'park', name: '공원', x: 0, z: -12 },
    { id: 'library', name: '도서관', x: -18, z: -14.4 },
    { id: 'museum', name: '박물관', x: 18, z: -14.4 }
  );
  stepwiseLesson.curriculum.reviewed = true;
  stepwiseLesson.curriculum.standardCode = 'ENG-3-1';

  readiness = Lessons.checkReadiness(stepwiseLesson);
  assert.equal(readiness.ready, true, 'Complete stepwise lesson must be ready');
  assert.equal(readiness.reasons.length, 0);

  // 7. Server blocks start() and publish() on incomplete draft
  const store = new MockStore();
  const classroom = new Classroom(store);
  const teacher = { id: 'teacher-1', role: 'teacher', name: '김교사' };
  store.data.teachers[teacher.id] = { id: teacher.id, username: 'teacher', name: teacher.name };

  const cRow = classroom.createClass(teacher, { title: '3학년 1반', names: ['학생1', '학생2'] });
  const lRow = classroom.createLesson(teacher, f.editor.lesson);
  assert.ok(lRow.id, 'Draft lesson must be saved successfully');

  assert.throws(() => {
    classroom.publish(teacher, lRow.id, lRow.version);
  }, (err) => err instanceof Fault || err.message.length > 0, 'publish must reject incomplete draft');

  assert.throws(() => {
    classroom.start(teacher, { classId: cRow.id, lessonId: lRow.id, practice: true });
  }, (err) => err instanceof Fault || err.message.length > 0, 'start must reject incomplete draft even for practice');

  // 8. MapEditor.render() error display and recovery
  const previewErr = f.get('preview-error');
  assert.equal(previewErr.hidden, true, 'preview-error must be hidden initially on successful render');
  assert.equal(previewErr.textContent, '', 'preview-error text must be empty initially');

  // Trigger simulated render error (e.g. 3D context failure)
  const origUpdate = f.editor.view.update;
  f.editor.view.update = () => { throw new Error('Simulated 3D Context Error'); };
  f.editor.render();
  assert.equal(previewErr.hidden, false, 'preview-error must be visible when 3D render throws');
  assert.ok(previewErr.textContent.includes('3D 미리보기를 표시할 수 없습니다'), 'preview-error text must explain 3D failure');

  // Restore working render and verify recovery
  f.editor.view.update = origUpdate;
  f.editor.render();
  assert.equal(previewErr.hidden, true, 'preview-error must be hidden on subsequent successful render');
  assert.equal(previewErr.textContent, '', 'preview-error text must be cleared on successful render');
});

test('Requirement D: Real MapEditor road tools (3-click grid, curve control point drag, road-width edit, multi-crossing auto-junction, bezier shape, ramp generation, slope limit, JSON round-trip)', () => {
  const natureLesson = Lessons.defaultLesson('english', 731204);
  natureLesson.map.buildMode = 'nature';
  natureLesson.map.roadMode = 'manual';
  natureLesson.map.roadGraph = { version: 2, nodes: [], segments: [] };
  natureLesson.landmarks = [];
  natureLesson.assets = [];

  const f = editorFixture(natureLesson);

  // 1. 3-Click Grid Tool with sizing and preview
  f.get('tool').value = 'road-grid';
  f.get('river-width').value = '6.4';
  f.get('road-elevation').value = '0';

  // Click 1: Origin (0, 0)
  f.editor.handleRoadToolClick(0, 0);
  assert.ok(f.editor.roadDraft && f.editor.roadDraft.tool === 'road-grid' && f.editor.roadDraft.step === 1);

  // Click 2: Primary axis (24, 0) -> Lu = 24 -> Nu = 2
  f.editor.handleRoadToolClick(24, 0);
  assert.ok(f.editor.roadDraft && f.editor.roadDraft.step === 2);

  // Click 3: Secondary axis (0, 24) -> Lv = 24 -> Nv = 2
  f.editor.handleRoadToolClick(0, 24);
  assert.equal(f.editor.roadDraft, null, 'Grid tool must complete after 3 clicks');

  // Verify 2x2 grid created: (2+1)*(2+1) = 9 nodes, (2+1)*2 + (2+1)*2 = 12 segments
  const gridGraph = f.editor.lesson.map.roadGraph;
  assert.equal(gridGraph.nodes.length, 9, '2x2 grid must have exactly 9 nodes');
  assert.equal(gridGraph.segments.length, 12, '2x2 grid must have exactly 12 segments');

  // 2. Road width editing tool ('road-width')
  f.get('tool').value = 'road-width';
  f.get('river-width').value = '9';
  // Click on the horizontal segment connecting (0,0) to (12,0) at (6, 0)
  f.editor.handleRoadToolClick(6, 0);
  const wideSeg = f.editor.lesson.map.roadGraph.segments.find(s => {
    const fn = f.editor.lesson.map.roadGraph.nodes.find(n => n.id === s.from);
    const tn = f.editor.lesson.map.roadGraph.nodes.find(n => n.id === s.to);
    return (fn.x === 0 && tn.x === 12 && fn.z === 0 && tn.z === 0) || (fn.x === 12 && tn.x === 0 && fn.z === 0 && tn.z === 0);
  });
  assert.ok(wideSeg, 'Horizontal segment must exist');
  assert.equal(wideSeg.width, 9, 'road-width tool must update clicked segment width to 9');

  // 3. Curve Control Point Dragging in MapEditor
  // Create a curve road: (30, 0) -> control (40, 10) -> end (50, 0)
  f.get('tool').value = 'road-curve';
  f.get('river-width').value = '6.4';
  f.editor.handleRoadToolClick(30, 0);
  f.editor.handleRoadToolClick(40, 10);
  f.editor.handleRoadToolClick(50, 0);

  const curveSeg = f.editor.lesson.map.roadGraph.segments.find(s => s.controlPoints?.length >= 1);
  assert.ok(curveSeg, 'Curve segment must exist');
  assert.equal(curveSeg.controlPoints[0].x, 40);
  assert.equal(curveSeg.controlPoints[0].z, 10);

  // Drag curve control point from (40, 10) to (40, 20)
  f.get('snap').checked = false;
  const dragStarted = f.editor.beginRoadDrag(40, 10, 1);
  assert.ok(dragStarted, 'beginRoadDrag must capture curve control point');
  assert.equal(f.editor.roadDrag.type, 'cp');
  f.editor.moveRoadDrag(40, 20);
  f.editor.endRoadDrag();

  const updatedCurve = f.editor.lesson.map.roadGraph.segments.find(s => s.id === curveSeg.id);
  assert.equal(updatedCurve.controlPoints[0].x, 40);
  assert.equal(updatedCurve.controlPoints[0].z, 20, 'Control point Z must be updated to 20 via drag');

  // 4. Real multi-crossing auto-junction via editor.addRoadSegmentWithAutoJunction
  // Setup 2 vertical roads: v1 (x: -20, z: -50 to 50), v2 (x: -50, z: -50 to 50)
  const autoJuncGraph = {
    version: 2,
    nodes: [
      { id: 'v1a', x: -20, y: 0, z: -50 },
      { id: 'v1b', x: -20, y: 0, z: 50 },
      { id: 'v2a', x: -50, y: 0, z: -50 },
      { id: 'v2b', x: -50, y: 0, z: 50 }
    ],
    segments: [
      { id: 's-v1', from: 'v1a', to: 'v1b', width: 6.4, type: 'ground' },
      { id: 's-v2', from: 'v2a', to: 'v2b', width: 6.4, type: 'ground' }
    ]
  };
  const haNode = { id: 'ha', x: -80, y: 0, z: 0 };
  const hbNode = { id: 'hb', x: 0, y: 0, z: 0 };
  autoJuncGraph.nodes.push(haNode, hbNode);

  // Call real MapEditor auto-junction implementation
  f.editor.addRoadSegmentWithAutoJunction(autoJuncGraph, haNode, hbNode, 6.4, false, null);

  assert.equal(autoJuncGraph.nodes.length, 8, 'Real auto-junction must produce exactly 8 nodes (4 vertical + 2 horizontal + 2 junction)');
  assert.equal(autoJuncGraph.segments.length, 7, 'Real auto-junction must produce exactly 7 segments (2*2 split + 3 new)');

  // 5. Bezier split shape preservation
  // Real addRoadSegmentWithAutoJunction split curve verification against original curve
  const curveTestGraph = {
    version: 2,
    nodes: [
      { id: 'c1', x: 0, y: 0, z: 0 },
      { id: 'c2', x: 60, y: 0, z: 0 }
    ],
    segments: []
  };
  f.editor.addRoadSegmentWithAutoJunction(curveTestGraph, curveTestGraph.nodes[0], curveTestGraph.nodes[1], 6.4, true, [{ x: 30, z: 40 }]);
  const origCurveSamples = MapModule.sampleCurve(curveTestGraph.nodes[0], curveTestGraph.nodes[1], curveTestGraph.segments[0].controlPoints, 60);

  // Cross this curve with vertical road (30, -20) -> (30, 50) using real addRoadSegmentWithAutoJunction
  const vA = { id: 'va', x: 30, y: 0, z: -20 };
  const vB = { id: 'vb', x: 30, y: 0, z: 50 };
  curveTestGraph.nodes.push(vA, vB);
  f.editor.addRoadSegmentWithAutoJunction(curveTestGraph, vA, vB, 6.4, false, null);

  const splitCurveSegs = curveTestGraph.segments.filter(s => s.controlPoints?.length >= 1);
  assert.equal(splitCurveSegs.length, 2, 'The curve must be split into exactly 2 curve segments');

  const splitSamples = [];
  for (const seg of splitCurveSegs) {
    const fn = curveTestGraph.nodes.find(n => n.id === seg.from);
    const tn = curveTestGraph.nodes.find(n => n.id === seg.to);
    const pts = MapModule.sampleCurve(fn, tn, seg.controlPoints, 30);
    splitSamples.push(...pts);
  }

  for (const pt of splitSamples) {
    const d = MapModule.polylineDistance(pt.x, pt.z, origCurveSamples);
    assert.ok(d < 0.05, 'Every point on split curve segments must lie on original curve');
  }
  for (const pt of origCurveSamples) {
    let minD = Infinity;
    for (const seg of splitCurveSegs) {
      const fn = curveTestGraph.nodes.find(n => n.id === seg.from);
      const tn = curveTestGraph.nodes.find(n => n.id === seg.to);
      const pts = MapModule.sampleCurve(fn, tn, seg.controlPoints, 30);
      const d = MapModule.polylineDistance(pt.x, pt.z, pts);
      if (d < minD) minD = d;
    }
    assert.ok(minD < 0.05, 'Every point on original curve must be covered by split curve segments');
  }

  // 6. Height-separated overpass (>= 4.0m) vs Low-clearance collision (0.25~4.0m)
  const overpassGraph = {
    version: 2,
    nodes: [
      { id: 'og1', x: 0, y: 0, z: -20 },
      { id: 'og2', x: 0, y: 0, z: 20 },
      { id: 'ob1', x: -20, y: 8.8, z: 0 },
      { id: 'ob2', x: 20, y: 8.8, z: 0 }
    ],
    segments: [
      { id: 's-og', from: 'og1', to: 'og2', width: 6.4, type: 'ground' }
    ]
  };
  // Adding overpass at y=8.8 crossing ground road (diff = 8.8 >= 4.0m) must succeed without splitting
  f.editor.addRoadSegmentWithAutoJunction(overpassGraph, overpassGraph.nodes[2], overpassGraph.nodes[3], 6.4, false, null);
  assert.equal(overpassGraph.nodes.length, 4, 'Overpass (diff >= 4.0m) must NOT create intersection nodes');
  assert.equal(overpassGraph.segments.length, 2, 'Segments must remain separate');

  // Low-clearance collision (diff = 2.0m, between 0.25 and 4.0m) must throw collision error
  const collisionGraph = {
    version: 2,
    nodes: [
      { id: 'cg1', x: 0, y: 0, z: -20 },
      { id: 'cg2', x: 0, y: 0, z: 20 },
      { id: 'cb1', x: -20, y: 2.0, z: 0 },
      { id: 'cb2', x: 20, y: 2.0, z: 0 }
    ],
    segments: [
      { id: 's-cg', from: 'cg1', to: 'cg2', width: 6.4, type: 'ground' }
    ]
  };
  assert.throws(() => {
    f.editor.addRoadSegmentWithAutoJunction(collisionGraph, collisionGraph.nodes[2], collisionGraph.nodes[3], 6.4, false, null);
  }, /입체교차|충돌합니다/);

  // 7. Road height transition and automatic ramp generation
  // Start with a bridge segment drawn at road-elevation = 8
  const rampTestLesson = Lessons.clone(natureLesson);
  const fRamp = editorFixture(rampTestLesson);

  fRamp.get('tool').value = 'road-straight';
  fRamp.get('road-elevation').value = '8';
  fRamp.editor.handleRoadToolClick(-10, 50);
  fRamp.editor.handleRoadToolClick(10, 50);

  const bridgeSeg = fRamp.editor.lesson.map.roadGraph.segments[0];
  assert.ok(bridgeSeg, 'Bridge segment must be created');
  assert.equal(bridgeSeg.type, 'bridge', 'Segment drawn at elevation 8 must be a bridge');
  const bridgeEndNode = fRamp.editor.lesson.map.roadGraph.nodes.find(n => n.id === bridgeSeg.to);
  const groundAtEnd = MapModule.heightAt(Lessons.worldFor(fRamp.editor.lesson), 10, 50);
  assert.ok(Math.abs(bridgeEndNode.y - (groundAtEnd + 8)) < 0.2, 'Bridge end node must have ground-relative elevation 8');

  // Now change road-elevation to 0 and continue drawing from bridgeEndNode (10, 50)
  fRamp.get('road-elevation').value = '0';
  // Click 1: Click at bridgeEndNode (10, 50)
  fRamp.editor.handleRoadToolClick(10, 50);
  assert.ok(fRamp.editor.roadDraft && fRamp.editor.roadDraft.step === 1);
  assert.equal(fRamp.editor.roadDraft.start.node.id, bridgeEndNode.id, 'Must snap to and reuse bridgeEndNode');

  // Click 2: Click ground destination at (30, 50) -> len = 20m, height diff = 8m -> slope = 8/20 = 40% <= 55%
  fRamp.editor.handleRoadToolClick(30, 50);

  const rampGraph = fRamp.editor.lesson.map.roadGraph;
  // Node reuse verification: NO duplicate disconnected node at (10, 50)
  const nodesAt10_50 = rampGraph.nodes.filter(n => Math.hypot(n.x - 10, n.z - 50) < 0.5);
  assert.equal(nodesAt10_50.length, 1, 'Existing bridge node must be REUSED, no duplicate disconnected node');

  // Automatic ramp segment verification
  const createdRampSeg = rampGraph.segments.find(s => s.from === bridgeEndNode.id || s.to === bridgeEndNode.id && s.id !== bridgeSeg.id);
  assert.ok(createdRampSeg, 'Connecting segment from bridgeEndNode must exist');
  assert.equal(createdRampSeg.type, 'ramp', 'Segment connecting height 8 to ground must automatically be typed as ramp');

  // Walking height & surface ID on ramp verification
  const rampWorld = Lessons.worldFor(fRamp.editor.lesson);
  const rampMidSurf = MapModule.roadSurfaceAt(rampWorld, 20, 50); // halfway along ramp (x: 10 to 30)
  assert.ok(rampMidSurf, 'Ramp surface must exist at midpoint');
  assert.equal(rampMidSurf.type, 'ramp', 'Surface type must be ramp');
  assert.equal(rampMidSurf.surfaceId, createdRampSeg.id);
  assert.ok(Math.abs(rampMidSurf.height - (bridgeEndNode.y + groundAtEnd)/2) < 1.0, 'Midpoint height on ramp must be linearly interpolated');

  // Maximum slope validation (> 55% throws ROAD_TOO_STEEP)
  fRamp.editor.handleRoadToolClick(10, 50);
  // Distance 10m over 8m height = 80% slope > 55%
  assert.throws(() => {
    fRamp.editor.handleRoadToolClick(20, 50);
  }, /ROAD_TOO_STEEP|가파릅니다/);

  // 8. Road network JSON round-trip
  const jsonOutput = JSON.stringify(fRamp.editor.lesson);
  const parsedDraft = Lessons.validateDraft(JSON.parse(jsonOutput));
  assert.deepEqual(parsedDraft.map.roadGraph, fRamp.editor.lesson.map.roadGraph, 'Road graph must survive complete JSON round-trip identically');

  // 9. road-grid and road-parallel ground-relative elevation (ground + 8) on uneven terrain
  const hillyLesson = Lessons.defaultLesson('science', 731204);
  hillyLesson.map.buildMode = 'nature';
  hillyLesson.map.roadMode = 'manual';
  hillyLesson.map.relief = 'hills';
  hillyLesson.map.elevation = 8;
  hillyLesson.map.roadGraph = { version: 2, nodes: [], segments: [] };
  hillyLesson.landmarks = [];
  hillyLesson.assets = [];

  const fHilly = editorFixture(hillyLesson);
  fHilly.get('tool').value = 'road-grid';
  fHilly.get('river-width').value = '6.4';
  fHilly.get('road-elevation').value = '8';

  fHilly.editor.handleRoadToolClick(0, 0);
  fHilly.editor.handleRoadToolClick(24, 0);
  fHilly.editor.handleRoadToolClick(0, 24);

  const hGridWorld = Lessons.worldFor(fHilly.editor.lesson);
  const hGridGraph = fHilly.editor.lesson.map.roadGraph;
  assert.equal(hGridGraph.nodes.length, 9, '2x2 grid must have 9 nodes');

  for (const n of hGridGraph.nodes) {
    const groundY = Math.round(MapModule.heightAt(hGridWorld, n.x, n.z) * 10) / 10;
    const diff = Math.round((n.y - groundY) * 10) / 10;
    assert.ok(Math.abs(diff - 8.0) <= 0.1, `Grid node at (${n.x}, ${n.z}) must be ground + 8, got diff=${diff}`);
  }

  for (const s of hGridGraph.segments) {
    const fn = hGridGraph.nodes.find(n => n.id === s.from);
    const tn = hGridGraph.nodes.find(n => n.id === s.to);
    const midX = (fn.x + tn.x) / 2, midZ = (fn.z + tn.z) / 2;
    const surf = MapModule.roadSurfaceAt(hGridWorld, midX, midZ);
    const groundMid = MapModule.heightAt(hGridWorld, midX, midZ);
    assert.ok(surf, 'Surface must exist at midpoint');
    const diff = surf.height - groundMid;
    assert.ok(Math.abs(diff - 8.0) <= 0.6, `Grid surface height at midpoint must be ground + 8, got diff=${diff}`);
  }

  // Test road-parallel on uneven terrain with road-elevation = 8
  fHilly.get('tool').value = 'road-parallel';
  fHilly.get('river-width').value = '6.4';
  fHilly.get('road-elevation').value = '8';
  fHilly.editor.handleRoadToolClick(6, 2);

  const hParWorld = Lessons.worldFor(fHilly.editor.lesson);
  const hParGraph = fHilly.editor.lesson.map.roadGraph;
  const hParSegs = hParGraph.segments.slice(hGridGraph.segments.length);
  assert.ok(hParSegs.length >= 1, 'Parallel road must create segment');

  const hParSeg = hParSegs[0];
  const hp1 = hParGraph.nodes.find(n => n.id === hParSeg.from);
  const hp2 = hParGraph.nodes.find(n => n.id === hParSeg.to);
  const hgP1 = Math.round(MapModule.heightAt(hParWorld, hp1.x, hp1.z) * 10) / 10;
  const hgP2 = Math.round(MapModule.heightAt(hParWorld, hp2.x, hp2.z) * 10) / 10;

  assert.ok(Math.abs((hp1.y - hgP1) - 8.0) <= 0.1, 'Parallel road node 1 must be ground + 8');
  assert.ok(Math.abs((hp2.y - hgP2) - 8.0) <= 0.1, 'Parallel road node 2 must be ground + 8');

  const hpMidX = (hp1.x + hp2.x) / 2, hpMidZ = (hp1.z + hp2.z) / 2;
  const hpSurf = MapModule.roadSurfaceAt(hParWorld, hpMidX, hpMidZ);
  const hgpMid = MapModule.heightAt(hParWorld, hpMidX, hpMidZ);
  assert.ok(hpSurf, 'Parallel surface must exist at midpoint');
  assert.ok(Math.abs((hpSurf.height - hgpMid) - 8.0) <= 0.6, 'Parallel surface height must be ground + 8');
});

test('Requirement E: 3D Pathfinding without teleportation across bridges and ramps', () => {
  const lesson = Lessons.defaultLesson('english', 731204);
  lesson.map.buildMode = 'nature';
  lesson.map.roadMode = 'manual';

  const hG1 = 3.38, hG2 = 3.57, hRampBot = 3.69;
  lesson.map.roadGraph = {
    version: 2,
    nodes: [
      { id: 'g1', x: 0, y: hG1, z: 20 },
      { id: 'g2', x: 40, y: hG2, z: 20 },
      { id: 'b1', x: 20, y: 8.8, z: 0 },
      { id: 'b2', x: 20, y: 8.8, z: 40 }
    ],
    segments: [
      { id: 's-ground', from: 'g1', to: 'g2', width: 6.4, type: 'ground' },
      { id: 's-bridge', from: 'b1', to: 'b2', width: 6.4, type: 'bridge' }
    ]
  };

  const elevatedWorld = Lessons.worldFor(lesson);
  const pathWithoutRamp = MapModule.path(elevatedWorld, { x: 0, y: hG1, z: 20 }, { x: 20, y: 8.8, z: 20 });
  assert.equal(pathWithoutRamp, null, 'Must NOT teleport between ground and flyover bridge when there is no ramp');

  // Connect ground to flyover bridge via a ramp (x:0, y:hRampBot, z:0) -> (x:20, y:8.8, z:0)
  lesson.map.roadGraph.nodes.push(
    { id: 'ramp-bottom', x: 0, y: hRampBot, z: 0 }
  );
  lesson.map.roadGraph.segments.push(
    { id: 's-connect-g', from: 'g1', to: 'ramp-bottom', width: 6.4, type: 'ground' },
    { id: 's-ramp-up', from: 'ramp-bottom', to: 'b1', width: 6.4, type: 'ramp' }
  );
  const worldWithRamp = Lessons.worldFor(lesson);
  const pathWithRamp = MapModule.path(worldWithRamp, { x: 0, y: hG1, z: 20 }, { x: 20, y: 8.8, z: 20 });
  assert.ok(pathWithRamp, 'Must find path through valid ramp');
  assert.ok(pathWithRamp.length >= 3, 'Path must traverse ramp nodes');
  assert.equal(pathWithRamp[pathWithRamp.length-1].y, 8.8, 'Destination on bridge must have y=8.8');
});

test('Requirement F: Teacher live demo (WASD demo_move, elevation maintenance, timeout, keepalive, student camera independence)', () => {
  const store = new MockStore();
  const classroom = new Classroom(store);
  const teacher = { id: 'teacher-1', role: 'teacher', name: '이선생' };
  store.data.teachers[teacher.id] = { id: teacher.id, username: 'teacher', name: teacher.name };

  const cRow = classroom.createClass(teacher, { title: '4학년 2반', names: ['철수', '영희'] });
  const completeLesson = Lessons.defaultLesson('english', 731204);
  completeLesson.curriculum.reviewed = true;
  completeLesson.curriculum.standardCode = 'ENG-3-1';

  // Include an elevated bridge in completeLesson to test walking height
  completeLesson.map.roadMode = 'manual';
  completeLesson.map.roadGraph = {
    version: 2,
    nodes: [
      { id: 'n1', x: 0, y: 3.7, z: 0 },
      { id: 'n2', x: 0, y: 3.7, z: -12 },
      { id: 'n3', x: -18, y: 4.9, z: -14.4 },
      { id: 'n4', x: 18, y: 4.5, z: -14.4 },
      { id: 'n5', x: 18, y: 4.2, z: 12 },
      { id: 'n6', x: 0, y: 3.8, z: 24 },
      { id: 'b-start', x: 20, y: 8.8, z: 0 },
      { id: 'b-end', x: 40, y: 8.8, z: 0 },
      { id: 'r-start', x: 10, y: 4.0, z: 0 }
    ],
    segments: [
      { id: 's1', from: 'n1', to: 'n2', width: 6.4, type: 'ground' },
      { id: 's2', from: 'n2', to: 'n3', width: 6.4, type: 'ground' },
      { id: 's3', from: 'n2', to: 'n4', width: 6.4, type: 'ground' },
      { id: 's4', from: 'n1', to: 'n5', width: 6.4, type: 'ground' },
      { id: 's5', from: 'n1', to: 'n6', width: 6.4, type: 'ground' },
      { id: 's-conn', from: 'n1', to: 'r-start', width: 6.4, type: 'ground' },
      { id: 's-ramp', from: 'r-start', to: 'b-start', width: 6.4, type: 'ramp' },
      { id: 's-bridge', from: 'b-start', to: 'b-end', width: 6.4, type: 'bridge' }
    ]
  };

  const lRow = classroom.createLesson(teacher, completeLesson);
  const publishedRow = classroom.publish(teacher, lRow.id, lRow.version);
  const revisionId = publishedRow.revisions[0].id;

  classroom.start(teacher, { classId: cRow.id, lessonId: lRow.id, revisionId, practice: false });
  const classRun = store.data.classes[cRow.id].currentRun;
  const run = store.data.runs[classRun];
  assert.ok(run, 'Class run must be active');

  const studentIds = Object.keys(run.actors);
  const student1Id = studentIds[0];
  const studentActor = { id: student1Id, role: 'student', classId: cRow.id, name: '철수' };

  // 1. Teacher demo start directly on elevated bridge
  classroom.control(teacher, { classId: cRow.id, runId: run.id, action: 'demo_start', x: 30, z: 0 });
  assert.ok(run.teacherDemo && run.teacherDemo.active, 'Teacher demo must be active');
  assert.equal(run.teacherDemo.x, 30);
  assert.equal(run.teacherDemo.y, 8.8, 'Demo start on bridge must be at bridge height y=8.8');
  assert.equal(run.teacherDemo.surfaceId, 's-bridge');

  // 2. Teacher demo movement along bridge
  classroom.control(teacher, {
    classId: cRow.id,
    runId: run.id,
    action: 'demo_move',
    dx: 1,
    dz: 0,
    seq: 1
  });

  assert.equal(run.teacherDemo.lastSeq, 1, 'lastSeq must be 1');
  assert.ok(run.teacherDemo.x > 30, 'X position must advance with dx=1');
  assert.equal(run.teacherDemo.y, 8.8, 'Y position must remain exactly 8.8 (bridge elevation), NOT ground height');
  assert.equal(run.teacherDemo.surfaceId, 's-bridge', 'surfaceId must be s-bridge');

  // Verify student move on elevated bridge maintains elevation
  const studentPair = classroom.pairFor(run, student1Id);
  const runnerId = studentPair.members.find(m => classroom.role(studentPair, m) === 'runner');
  const runnerActor = { id: runnerId, role: 'student', classId: cRow.id, name: run.actors[runnerId].name };
  classroom.connect(runnerActor, 'tab-runner');

  run.actors[runnerId].x = 30;
  run.actors[runnerId].y = 8.8;
  run.actors[runnerId].z = 0;
  run.actors[runnerId].surfaceId = 's-bridge';

  classroom.command(runnerActor, {
    classId: cRow.id,
    runId: run.id,
    requestId: 'req-move-bridge-01',
    round: studentPair.round,
    action: 'move',
    x: 1,
    z: 0,
    seq: 1
  }, 'tab-runner');
  const studentData = run.actors[runnerId];
  assert.ok(studentData.x > 30, 'Student X advances');
  assert.equal(studentData.y, 8.8, 'Student walking on bridge must maintain y=8.8, not fall to ground terrain');
  assert.equal(studentData.surfaceId, 's-bridge');

  // 3. Keepalive ping
  const beforeSeenTime = run.teacherDemo.lastSeen;
  classroom.control(teacher, {
    classId: cRow.id,
    runId: run.id,
    action: 'demo_ping'
  });
  assert.ok(run.teacherDemo.lastSeen >= beforeSeenTime, 'demo_ping must update lastSeen timestamp');

  // 4. Timeout test: 15s inactivity
  run.teacherDemo.lastSeen = Date.now() - 16000;
  const snapAfterTimeout = classroom.snapshot(teacher, cRow.id);
  assert.equal(snapAfterTimeout.run.teacherDemo, null, 'Teacher demo must automatically deactivate after 15 seconds of inactivity');
  assert.equal(run.teacherDemo.active, false);

  // 5. Student view independence
  classroom.control(teacher, { classId: cRow.id, runId: run.id, action: 'demo_start', x: 0, z: 0 });
  const studentSnap = classroom.snapshot(studentActor, cRow.id);
  assert.ok(studentSnap.run.teacherDemo.active, 'Student snapshot sees active teacherDemo');
  assert.ok(studentSnap.run.pair, 'Student private pair state must remain intact');
  assert.equal(studentSnap.run.players.length, 2, 'Students count unchanged');

  // 6. Reset returns to spawn
  classroom.control(teacher, { classId: cRow.id, runId: run.id, action: 'demo_reset' });
  assert.equal(run.teacherDemo.x, 0);
  assert.equal(run.teacherDemo.z, 0);

  // 7. Stop deactivates demo
  classroom.control(teacher, { classId: cRow.id, runId: run.id, action: 'demo_stop' });
  assert.equal(run.teacherDemo.active, false);
});
