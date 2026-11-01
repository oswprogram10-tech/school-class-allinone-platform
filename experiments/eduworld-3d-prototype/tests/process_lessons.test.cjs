'use strict';
// Dedicated automated test suite for EduWorld 3D Stage 3:
// Student Terrain Process Lessons, Scene Derivation, Server Synchronization, Deduplication and Snapshot Isolation.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');

const Core = require('../src/core.js');
const MapGen = require('../src/map.js');
const Terrain = require('../src/terrain.js');
const Assets = require('../src/assets.js');
const Lessons = require('../src/lessons.js');
const Process = require('../src/process.js');
const { Store } = require('../server/store.cjs');
const { Classroom } = require('../server/classroom.cjs');

const clone = value => JSON.parse(JSON.stringify(value));

function tempDir() {
  const dir = path.join(os.tmpdir(), 'eduworld-test-stage3-' + Math.random().toString(36).slice(2, 8));
  fs.mkdirSync(dir, { recursive: true });
  return dir;
}

test('Stage 3: default lesson provides the 2 curriculum standard terrain processes with valid steps', () => {
  const lesson = Lessons.defaultLesson();
  assert.equal(lesson.schema, 2);
  assert.ok(Array.isArray(lesson.processLessons), 'processLessons is an array');
  assert.equal(lesson.processLessons.length, 2, '2 default processes');

  const [fan, oxbow] = lesson.processLessons;
  assert.equal(fan.id, 'river_development');
  assert.equal(fan.kind, 'alluvial_fan_to_floodplain');
  assert.equal(fan.steps.length, 3);
  assert.equal(fan.steps[0].progress, 0.0);
  assert.equal(fan.steps[1].progress, 0.5);
  assert.equal(fan.steps[2].progress, 1.0);

  assert.equal(oxbow.id, 'meander_oxbow');
  assert.equal(oxbow.kind, 'meander_oxbow');
  assert.equal(oxbow.steps.length, 3);
  assert.equal(oxbow.steps[0].progress, 0.0);
  assert.equal(oxbow.steps[1].progress, 0.5);
  assert.equal(oxbow.steps[2].progress, 1.0);

  const validated = Lessons.validate(lesson);
  assert.equal(validated.processLessons.length, 2);
});

test('Stage 3: backward compatibility: schema 1 and older schema 2 lessons load cleanly without processLessons', () => {
  const legacy = Lessons.legacyDefault();
  assert.equal(legacy.schema, 1);
  assert.equal(legacy.processLessons, undefined);
  const vLegacy = Lessons.validate(legacy);
  assert.equal(vLegacy.processLessons, undefined);

  const olderSchema2 = clone(Lessons.defaultLesson());
  delete olderSchema2.processLessons;
  const vOlder = Lessons.validate(olderSchema2);
  assert.ok(Array.isArray(vOlder.processLessons));
  assert.equal(vOlder.processLessons.length, 0);
});

test('Stage 3: process lesson validation strictly rejects invalid kinds, titles, focus and step progress', () => {
  const base = Lessons.defaultLesson();

  // Invalid kind
  const badKind = clone(base);
  badKind.processLessons[0].kind = 'volcano_eruption';
  assert.throws(() => Lessons.validate(badKind), /PROCESS_KIND_INVALID/);

  // Invalid title
  const badTitle = clone(base);
  badTitle.processLessons[0].title = '   ';
  assert.throws(() => Lessons.validate(badTitle), /PROCESS_TITLE_INVALID/);

  // Invalid focus (out of land bounds)
  const badFocus = clone(base);
  badFocus.processLessons[0].focus = { x: 500, z: 500 };
  assert.throws(() => Lessons.validate(badFocus), /PROCESS_OFF_LAND/);

  // Too few steps (< 2)
  const fewSteps = clone(base);
  fewSteps.processLessons[0].steps = [fewSteps.processLessons[0].steps[0]];
  assert.throws(() => Lessons.validate(fewSteps), /PROCESS_STEPS_INVALID/);

  // Too many steps (> 4)
  const manySteps = clone(base);
  manySteps.processLessons[0].steps = [
    { id: 's1', title: '1', guide: 'g', question: 'q', progress: 0.1 },
    { id: 's2', title: '2', guide: 'g', question: 'q', progress: 0.2 },
    { id: 's3', title: '3', guide: 'g', question: 'q', progress: 0.3 },
    { id: 's4', title: '4', guide: 'g', question: 'q', progress: 0.4 },
    { id: 's5', title: '5', guide: 'g', question: 'q', progress: 0.5 }
  ];
  assert.throws(() => Lessons.validate(manySteps), /PROCESS_STEPS_INVALID/);

  // Negative step progress
  const negProgress = clone(base);
  negProgress.processLessons[0].steps[0].progress = -0.1;
  assert.throws(() => Lessons.validate(negProgress), /STEP_PROGRESS_INVALID/);

  // Step progress > 1.0
  const overProgress = clone(base);
  overProgress.processLessons[0].steps[0].progress = 1.05;
  assert.throws(() => Lessons.validate(overProgress), /STEP_PROGRESS_INVALID/);

  // Non-numeric step progress
  const nonNumProgress = clone(base);
  nonNumProgress.processLessons[0].steps[0].progress = 'half';
  assert.throws(() => Lessons.validate(nonNumProgress), /STEP_PROGRESS_INVALID/);

  // Non-monotonic step progress (step 2 progress < step 1 progress)
  const nonMono = clone(base);
  nonMono.processLessons[0].steps[1].progress = 0.2;
  nonMono.processLessons[0].steps[2].progress = 0.1;
  assert.throws(() => Lessons.validate(nonMono), /STEP_PROGRESS_INVALID/);
});

test('Stage 3: EduProcess.deriveScene deterministically produces fan and oxbow overlays without mutating world', () => {
  const lesson = Lessons.defaultLesson();
  const world = Lessons.worldFor(lesson);
  const originalHeights = [...world.terrain.heights];

  // Process 1: alluvial_fan_to_floodplain
  const fanConfig = lesson.processLessons.find(p => p.kind === 'alluvial_fan_to_floodplain');

  // Step 0: base valley
  const scene0 = Process.deriveScene(world, { ...fanConfig, stepIndex: 0 });
  assert.ok(scene0.water.rivers.length >= 1, 'mountain stream river generated');
  assert.equal(scene0.water.lakes.length, 0);

  // Step 1: fan deposition
  const scene1 = Process.deriveScene(world, { ...fanConfig, stepIndex: 1 });
  assert.ok(scene1.heightEdits.length > 0, 'fan mound height edits produced');
  assert.equal(scene1.water.rivers.length, 3, '3 braided distributary channels');
  assert.ok(scene1.features.some(f => f.kind === 'sandflat'), 'fan sandflat surface produced');

  // Step 2: floodplain
  const scene2 = Process.deriveScene(world, { ...fanConfig, stepIndex: 2 });
  assert.ok(scene2.features.some(f => f.kind === 'floodplain'), 'floodplain feature produced');
  assert.equal(scene2.water.rivers[0].width, 6, 'meandering downstream channel');

  // Process 2: meander_oxbow
  const oxbowConfig = lesson.processLessons.find(p => p.kind === 'meander_oxbow');

  // Step 0: wide meander
  const oxScene0 = Process.deriveScene(world, { ...oxbowConfig, stepIndex: 0 });
  assert.ok(oxScene0.water.rivers.length >= 1);
  assert.equal(oxScene0.water.lakes.length, 0);

  // Step 1: narrowed neck
  const oxScene1 = Process.deriveScene(world, { ...oxbowConfig, stepIndex: 1 });
  assert.ok(oxScene1.features.some(f => f.kind === 'sandflat'), 'point bar deposits produced');

  // Step 2: chute cutoff + oxbow lake
  const oxScene2 = Process.deriveScene(world, { ...oxbowConfig, stepIndex: 2 });
  assert.equal(oxScene2.water.rivers.length, 1, 'straight chute cutoff channel');
  assert.equal(oxScene2.water.lakes.length, 1, 'oxbow lake separated');
  assert.equal(oxScene2.water.lakes[0].shape, 'oxbow');

  // Non-mutability assertion
  assert.deepEqual(world.terrain.heights, originalHeights, 'base world heights were untouched');
});

test('Stage 3: classroom server process start, step advance, answer submission, deduplication, isolation and checkpoint restore', () => {
  const dir = tempDir();
  const store = new Store(dir);
  const classroom = new Classroom(store);

  // Setup teacher and class
  const teacher = classroom.register({ username: 'stage3_teacher', name: '지형교사', pass: 'teacherPassword123' }, null).actor;
  const createdClass = classroom.createClass(teacher, { title: '지형탐구반', names: ['김탐구', '박관찰'] });
  const [s1, s2] = createdClass.students;

  // Student logins
  const student1Session = classroom.join({ classCode: createdClass.code, studentCode: s1.code });
  const student2Session = classroom.join({ classCode: createdClass.code, studentCode: s2.code });
  classroom.connect(student1Session.actor, 'tab-student-1');
  classroom.connect(student2Session.actor, 'tab-student-2');

  // Create & publish lesson with process lessons
  const lessonRow = classroom.createLesson(teacher, Lessons.defaultLesson('social'));
  lessonRow.draft.curriculum.reviewed = true;
  lessonRow.draft.curriculum.standardCode = 'SOC-2022-GEO-01';
  classroom.saveLesson(teacher, lessonRow.id, lessonRow.draft, 1);
  const published = classroom.publish(teacher, lessonRow.id, 2);

  // Start classroom run
  const initialSnap = classroom.start(teacher, { classId: createdClass.id, lessonId: lessonRow.id, revisionId: published.revisions[0].id });
  const runId = initialSnap.run.id;
  assert.equal(initialSnap.run.process, null, 'no process active initially');
  assert.equal(initialSnap.run.processLessons.length, 2, '2 process lessons present');

  // Teacher starts river development process
  classroom.control(teacher, { classId: createdClass.id, runId, action: 'process_start', processId: 'river_development' });

  // Verify snapshots after process start
  const teacherSnap1 = classroom.snapshot(teacher, createdClass.id);
  assert.ok(teacherSnap1.run.process, 'process active for teacher');
  assert.equal(teacherSnap1.run.process.processId, 'river_development');
  assert.equal(teacherSnap1.run.process.stepIndex, 0);
  assert.equal(teacherSnap1.run.process.step.title, '1단계: 원래 지형');

  const s1Snap1 = classroom.snapshot(student1Session.actor, createdClass.id);
  assert.ok(s1Snap1.run.process, 'process active for student 1');
  assert.equal(s1Snap1.run.process.stepIndex, 0);
  assert.equal(s1Snap1.run.myProcessResponse, null, 'no response yet');

  // Teacher advances step to step 1 (선상지 퇴적)
  classroom.control(teacher, { classId: createdClass.id, runId, action: 'process_step', stepIndex: 1 });
  const teacherSnap2 = classroom.snapshot(teacher, createdClass.id);
  assert.equal(teacherSnap2.run.process.stepIndex, 1);
  assert.equal(teacherSnap2.run.process.step.title, '2단계: 선상지 퇴적');

  // Out of range step index is rejected
  assert.throws(() => classroom.control(teacher, { classId: createdClass.id, runId, action: 'process_step', stepIndex: 99 }), /STEP_INDEX_INVALID/);
  assert.throws(() => classroom.control(teacher, { classId: createdClass.id, runId, action: 'process_step', stepIndex: -1 }), /STEP_INDEX_INVALID/);

  // Student 1 submits observation answer for step 1
  const reqId1 = 'req-submit-answer-01';
  const submitRes1 = classroom.command(student1Session.actor, {
    classId: createdClass.id,
    runId,
    requestId: reqId1,
    action: 'process_answer',
    processId: 'river_development',
    stepId: 'step_2',
    answer: '골짜기를 나온 하천의 유속이 느려지면서 부채꼴 모양의 선상지가 형성되고 물길이 여러 갈래로 분기됩니다.'
  }, 'tab-student-1');
  assert.equal(submitRes1.ok, true);
  assert.equal(submitRes1.submitted, true);

  // Idempotency: re-submitting with same requestId returns cached result without duplicating
  const submitRes1Duplicate = classroom.command(student1Session.actor, {
    classId: createdClass.id,
    runId,
    requestId: reqId1,
    action: 'process_answer',
    processId: 'river_development',
    stepId: 'step_2',
    answer: '골짜기를 나온 하천의 유속이 느려지면서 부채꼴 모양의 선상지가 형성되고 물길이 여러 갈래로 분기됩니다.'
  }, 'tab-student-1');
  assert.deepEqual(submitRes1Duplicate, submitRes1);

  // Student snapshot isolation check:
  // Student 1 sees their own submission
  const s1Snap2 = classroom.snapshot(student1Session.actor, createdClass.id);
  assert.ok(s1Snap2.run.myProcessResponse);
  assert.equal(s1Snap2.run.myProcessResponse.stepId, 'step_2');
  assert.match(s1Snap2.run.myProcessResponse.answer, /부채꼴 모양의 선상지/);

  // Student 2 has NOT submitted yet and sees myProcessResponse: null, and has NO access to student 1's response
  const s2Snap2 = classroom.snapshot(student2Session.actor, createdClass.id);
  assert.equal(s2Snap2.run.myProcessResponse, null);
  assert.equal(s2Snap2.run.processResponses, undefined, 'student snapshot never includes processResponses array');

  // Teacher sees all responses
  const teacherSnap3 = classroom.snapshot(teacher, createdClass.id);
  assert.equal(teacherSnap3.run.processResponses.length, 1);
  assert.equal(teacherSnap3.run.processResponses[0].studentName, '김탐구');
  assert.match(teacherSnap3.run.processResponses[0].answer, /부채꼴 모양의 선상지/);

  // Checkpoint restore test: create a new Store instance from the same directory and verify state recovery
  store.close();
  const reloadedStore = new Store(dir);
  const reloadedClassroom = new Classroom(reloadedStore);
  const restoredTeacherSnap = reloadedClassroom.snapshot(teacher, createdClass.id);
  assert.ok(restoredTeacherSnap.run.process, 'active process restored on reload');
  assert.equal(restoredTeacherSnap.run.process.stepIndex, 1);
  assert.equal(restoredTeacherSnap.run.processResponses.length, 1, 'submitted responses preserved');

  // Teacher ends process
  reloadedClassroom.control(teacher, { classId: createdClass.id, runId, action: 'process_end' });
  const finalSnap = reloadedClassroom.snapshot(teacher, createdClass.id);
  assert.equal(finalSnap.run.process, null, 'process is null after ending');

  reloadedStore.close();
});

const vm = require('node:vm');

class EditorElement {
  constructor(id = '') {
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
    this._classes = new Set();
    this.classList = {
      toggle: (cls, force) => { if (force === undefined) { if (this._classes.has(cls)) this._classes.delete(cls); else this._classes.add(cls); } else if (force) this._classes.add(cls); else this._classes.delete(cls); },
      contains: cls => this._classes.has(cls),
      add: cls => this._classes.add(cls),
      remove: cls => this._classes.delete(cls)
    };
    this.label = '';
  }
  get value() { return this._value; }
  set value(value) { this._value = String(value); }
  addEventListener(type, fn) { (this.listeners[type] ||=[]).push(fn); }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = [...items]; }
  setAttribute() {}
  getContext() { return new Proxy({}, { get: () => () => {} }); }
  getBoundingClientRect() { return { left: 0, top: 0, width: 600, height: 600 }; }
  setPointerCapture() {}
  async dispatch(type, event = {}) { for (const fn of this.listeners[type] || []) await fn({ preventDefault() {}, pointerId: 1, ...event }); }
}

function editorFixture(lesson) {
  const elements = new Map(), get = id => { if (!elements.has(id)) elements.set(id, new EditorElement(id)); return elements.get(id); };
  const root = { innerHTML: '', querySelector: selector => { const match = /\[data-map="([^"]+)"\]/.exec(selector); return match ? get(match[1]) : null; } };
  const context = { window: { EduMap: MapGen, EduLessons: Lessons, EduWorldCore: Core, EduTerrain: Terrain, EduProcess: Process, EduAssets: Assets, EduWorldView: class { update() {} dispose() {} resetCamera() {} }, EduMapEditor: null }, document: { createElement: () => new EditorElement() }, crypto, console };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../src/map-editor.js'), 'utf8'), context);
  const changes = [];
  const editor = new context.window.EduMapEditor(root, { lesson, onChange: value => changes.push(value) });
  get('river-width').value = '6'; get('brush').value = '1'; get('rotation').value = '0'; get('scale').value = '1'; get('tool').value = 'raise';
  get('layer-sea').checked = false; get('layer-cave').checked = false; get('process-kind').value = 'erosion'; get('process-step').value = '0';
  return { get, editor, changes };
}

const toClient = (x, z) => ({ clientX: (x + 120) * (560 / 240) + 20, clientY: (z + 120) * (560 / 240) + 20 });

test('Stage 3: Teacher Process Lesson Builder in MapEditor allows custom editing, coordinate picking, step configuration and validation', async () => {
  const f = editorFixture(Lessons.defaultLesson());
  assert.equal(f.editor.lesson.processLessons.length, 2);
  assert.equal(f.get('pl-title').value, '선상지에서 범람원으로 이어지는 하천 발달');
  assert.equal(f.get('pl-kind').value, 'alluvial_fan_to_floodplain');
  assert.equal(f.get('pl-step-title-0').value, '1단계: 원래 지형');

  // Teacher edits title, guide, question, focus coordinates, then clicks save
  f.get('pl-title').value = '우리 동네 부채꼴 선상지 탐구';
  f.get('pl-step-guide-0').value = '골짜기 입구의 퇴적 지형을 자세히 관찰해 보세요.';
  f.get('pl-step-question-0').value = '부채꼴 모양의 퇴적 지형 이름을 무엇이라고 할까요?';
  f.get('pl-step-progress-0').value = '0.0';
  await f.get('pl-save').dispatch('click');

  assert.equal(f.editor.lesson.processLessons[0].title, '우리 동네 부채꼴 선상지 탐구');
  assert.equal(f.editor.lesson.processLessons[0].steps[0].guide, '골짜기 입구의 퇴적 지형을 자세히 관찰해 보세요.');
  assert.equal(f.editor.lesson.processLessons[0].steps[0].question, '부채꼴 모양의 퇴적 지형 이름을 무엇이라고 할까요?');
  assert.equal(f.get('status').classList.contains('error'), false);

  // Map coordinate picking via pl-pick-focus
  await f.get('pl-pick-focus').dispatch('click');
  assert.equal(f.editor.pickingProcessFocus, true);
  await f.get('canvas').dispatch('pointerdown', toClient(12, -18));
  assert.equal(f.editor.pickingProcessFocus, false);
  assert.equal(f.get('pl-focus-x').value, '12');
  assert.equal(f.get('pl-focus-z').value, '-18');
  await f.get('pl-save').dispatch('click');
  assert.deepEqual(f.editor.lesson.processLessons[0].focus, { x: 12, z: -18 });

  // Add a step (from 3 to 4)
  assert.equal(f.editor.lesson.processLessons[0].steps.length, 3);
  await f.get('pl-add-step').dispatch('click');
  assert.equal(f.editor.lesson.processLessons[0].steps.length, 4);

  // Delete a step (from 4 back to 3)
  await f.get('pl-step-delete-3').dispatch('click');
  assert.equal(f.editor.lesson.processLessons[0].steps.length, 3);

  // Add a new process
  await f.get('pl-add').dispatch('click');
  assert.equal(f.editor.lesson.processLessons.length, 3);
  assert.equal(f.editor.lesson.processLessons[2].title, '새 지형 과정 3');
  assert.equal(f.editor.lesson.processLessons[2].steps.length, 2);

  // Delete the process
  await f.get('pl-delete').dispatch('click');
  assert.equal(f.editor.lesson.processLessons.length, 2);

  // Load standard processes
  await f.get('pl-load-default').dispatch('click');
  assert.equal(f.editor.lesson.processLessons.length, 2);
  assert.equal(f.editor.lesson.processLessons[0].id, 'river_development');
  assert.equal(f.editor.lesson.processLessons[1].id, 'meander_oxbow');

  // Validation: non-monotonic step progress is rejected with friendly notice
  f.get('pl-step-progress-0').value = '0.9';
  f.get('pl-step-progress-1').value = '0.2';
  await f.get('pl-save').dispatch('click');
  assert.equal(f.get('status').classList.contains('error'), true);
  assert.match(f.get('status').textContent, /단계 진행도는 0\.0~1\.0 사이이며/);
});
