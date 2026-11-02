'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const Lessons = require('../src/lessons.js');
const { Store } = require('../server/store.cjs');
const { Classroom } = require('../server/classroom.cjs');

const clone = value => JSON.parse(JSON.stringify(value));

test('Stage 0: versioned feature/process defaults are explicit and old schema 2 input is normalized without mutation', () => {
  const fresh = Lessons.defaultLesson();
  assert.equal(fresh.featuresVersion, 1);
  assert.deepEqual(fresh.features, []);
  assert.equal(fresh.processLessonsVersion, 1);
  assert.equal(fresh.processLessons.length, 2);

  const old = clone(fresh);
  delete old.featuresVersion;
  delete old.features;
  delete old.processLessonsVersion;
  delete old.processLessons;
  delete old.seafloorVersion;
  delete old.seafloor;
  const original = JSON.stringify(old);
  const normalized = Lessons.validate(old);

  assert.equal(normalized.featuresVersion, 1);
  assert.deepEqual(normalized.features, []);
  assert.equal(normalized.processLessonsVersion, 1);
  assert.deepEqual(normalized.processLessons, []);
  assert.equal(normalized.seafloorVersion, 1);
  assert.deepEqual(normalized.seafloor, { version: 1, maxDepth: 14, contourInterval: 3, spots: [] });
  assert.equal(JSON.stringify(old), original, 'validation does not mutate the stored source object');
  const unmarkedWithData = clone(fresh);
  delete unmarkedWithData.featuresVersion;
  delete unmarkedWithData.processLessonsVersion;
  delete unmarkedWithData.seafloorVersion;
  const preserved = Lessons.validate(unmarkedWithData);
  assert.deepEqual(preserved.features, fresh.features);
  assert.deepEqual(preserved.processLessons, fresh.processLessons);
  assert.deepEqual(preserved.seafloor, fresh.seafloor);
});

test('Stage 0: unsupported explicit feature and process versions are rejected', () => {
  const unsupportedFeatures = clone(Lessons.defaultLesson());
  unsupportedFeatures.featuresVersion = 2;
  assert.throws(() => Lessons.validate(unsupportedFeatures), /FEATURES_VERSION_INVALID/);

  const unsupportedProcesses = clone(Lessons.defaultLesson());
  unsupportedProcesses.processLessonsVersion = 2;
  assert.throws(() => Lessons.validate(unsupportedProcesses), /PROCESS_VERSION_INVALID/);
});

test('Stage 0: schema 1 remains legacy and receives no schema 2 feature/process fields', () => {
  const legacy = Lessons.legacyDefault();
  const normalized = Lessons.validate(legacy);
  assert.equal(legacy.schema, 1);
  assert.equal(legacy.featuresVersion, undefined);
  assert.equal(legacy.features, undefined);
  assert.equal(legacy.processLessonsVersion, undefined);
  assert.equal(legacy.processLessons, undefined);
  assert.equal(legacy.seafloorVersion, undefined);
  assert.equal(legacy.seafloor, undefined);
  assert.equal(normalized.schema, 1);
  assert.equal(normalized.featuresVersion, undefined);
  assert.equal(normalized.features, undefined);
  assert.equal(normalized.processLessonsVersion, undefined);
  assert.equal(normalized.processLessons, undefined);
});

test('Stage 0: Store.load and run start preserve a pre-versioned draft without migrating it', () => {
  const store = new Store(null, { memory: true });
  const classroom = new Classroom(store);
  const teacher = classroom.register({ username: 'stage0_teacher', name: '기준선 교사', pass: 'stage0Password123' }, null).actor;
  const classRow = classroom.createClass(teacher, { title: '기준선 학급', names: ['학생 하나', '학생 둘'] });
  const lessonRow = classroom.createLesson(teacher, Lessons.defaultLesson());

  const savedLegacy = clone(lessonRow.draft);
  delete savedLegacy.featuresVersion;
  delete savedLegacy.features;
  delete savedLegacy.processLessonsVersion;
  delete savedLegacy.processLessons;
  delete savedLegacy.seafloorVersion;
  delete savedLegacy.seafloor;
  store.data.lessons[lessonRow.id].draft = savedLegacy;
  store.save();
  const savedDraftJson = JSON.stringify(savedLegacy);
  const storedState = JSON.stringify(store.export());

  const restoredStore = new Store(null, { memory: true });
  restoredStore.load(storedState);
  assert.equal(JSON.stringify(restoredStore.data.lessons[lessonRow.id].draft), savedDraftJson);

  const restoredClassroom = new Classroom(restoredStore);
  const snapshot = restoredClassroom.start(teacher, { classId: classRow.id, lessonId: lessonRow.id, practice: true });
  assert.equal(snapshot.run.lesson.featuresVersion, undefined);
  assert.equal(snapshot.run.lesson.features, undefined);
  assert.equal(snapshot.run.lesson.processLessonsVersion, undefined);
  assert.equal(snapshot.run.lesson.processLessons, undefined);
  assert.equal(snapshot.run.lesson.seafloorVersion, undefined);
  assert.equal(snapshot.run.lesson.seafloor, undefined);
  assert.equal(JSON.stringify(restoredStore.data.lessons[lessonRow.id].draft), savedDraftJson, 'starting a run leaves the saved draft unchanged');
  assert.equal(JSON.stringify(restoredStore.data.runs[snapshot.run.id].lesson), savedDraftJson, 'the run captures the saved representation as-is');
});





