const crypto = require('node:crypto');
const { Firestore } = require('@google-cloud/firestore');
const { StorageAdapterInterface } = require('./storage-interface');
const {activities, commonGuide} = require('../domain/production-content');

const DATABASE_ID = 'b22-transition-support';
const digest = value => crypto.createHash('sha256').update(String(value)).digest('hex');
const copy = value => JSON.parse(JSON.stringify(value));
const timestampMillis = value => value?.toDate ? value.toDate().getTime() : Date.parse(value);

class FirestoreStorageAdapter extends StorageAdapterInterface {
  constructor({ projectId, databaseId, firestore } = {}) {
    super();
    if (!projectId || databaseId !== DATABASE_ID) {
      throw new Error(`B22 Firestore requires an explicit project and databaseId=${DATABASE_ID}`);
    }
    this.db = firestore || new Firestore({ projectId, databaseId });
    if (this.db.databaseId && this.db.databaseId !== DATABASE_ID) {
      throw new Error(`B22 refused Firestore database ${this.db.databaseId}`);
    }
    this.mode = 'firestore';
    this.databaseId = DATABASE_ID;
  }

  col(name) { return this.db.collection(name); }
  ref(name, id) { return this.col(name).doc(digest(id)); }
  async get(name, id) { const snap = await this.ref(name, id).get(); return snap.exists ? snap.data() : null; }
  async all(name, field, value) {
    const snap = await this.col(name).where(field, '==', value).get();
    return snap.docs.map(doc => doc.data());
  }
  async put(name, id, data) { await this.ref(name, id).set(copy(data)); return data; }
  async merge(name, id, data) {
    const ref = this.ref(name, id);
    return this.db.runTransaction(async tx => {
      const snap = await tx.get(ref);
      if (!snap.exists) return null;
      const merged = { ...snap.data(), ...copy(data) };
      tx.set(ref, merged); return merged;
    });
  }

  async createGroup(group) { return this.put('groups', group.id, group); }
  async getGroup(id) { return this.get('groups', id); }
  async listGroupsForStaff(staffId) {
    const snap = await this.col('groups').where('assigned_staff_ids', 'array-contains', staffId).get();
    return snap.docs.map(doc => doc.data());
  }
  async updateGroup(id, updates) { return this.merge('groups', id, updates); }

  async addMembership(membership) {
    const id = `${membership.group_id}\0${membership.student_id}`;
    const assignment = this.ref('studentAssignments', membership.student_id);
    return this.db.runTransaction(async tx => {
      const snap = await tx.get(assignment);
      if (snap.exists && snap.data().group_id !== membership.group_id) {
        throw new Error('VALIDATION_ERROR: 이미 다른 전환 그룹에 배정된 학생입니다.');
      }
      tx.set(assignment, {student_id: membership.student_id, group_id: membership.group_id});
      tx.set(this.ref('memberships', id), copy(membership)); return membership;
    });
  }
  async removeMembership(groupId, studentId) {
    const assignment = this.ref('studentAssignments', studentId);
    return this.db.runTransaction(async tx => {
      const snap = await tx.get(assignment);
      tx.delete(this.ref('memberships', `${groupId}\0${studentId}`));
      if (snap.exists && snap.data().group_id === groupId) tx.delete(assignment);
      return true;
    });
  }
  async getMembership(groupId, studentId) { return this.get('memberships', `${groupId}\0${studentId}`); }
  async listMembershipsByGroup(groupId) { return this.all('memberships', 'group_id', groupId); }
  async getStudentGroup(studentId) {
    const assignment = await this.get('studentAssignments', studentId);
    if (assignment) return this.getGroup(assignment.group_id);
    const rows = await this.all('memberships', 'student_id', studentId);
    for (const row of rows) {
      const group = await this.getGroup(row.group_id);
      if (group) return group;
    }
    return null;
  }

  async getSchoolGuide(schoolId) { return this.get('schoolGuides', schoolId); }
  async saveSchoolGuide(schoolId, guideData) {
    const existing = await this.getSchoolGuide(schoolId) || { school_id: schoolId };
    return this.put('schoolGuides', schoolId, { ...existing, ...copy(guideData) });
  }
  async listPublishedSchoolGuides() {
    const snap = await this.col('schoolGuides').where('published', '==', true).get();
    return snap.docs.map(doc => doc.data());
  }
  async getCommonGuide() { return await this.get('guides', 'common') || copy(commonGuide); }
  async saveCommonGuide(guideData) {
    return this.put('guides', 'common', { ...copy(guideData), updated_at: new Date().toISOString() });
  }

  async listActivitiesByPeriod(period) {
    const query = period ? this.col('activities').where('period', '==', period) : this.col('activities');
    const snap = await query.get();
    const rows = new Map(activities.filter(row => !period || row.period === period).map(row => [row.id, copy(row)]));
    for (const doc of snap.docs) rows.set(doc.data().id, doc.data());
    return [...rows.values()];
  }
  async getActivity(id) { return await this.get('activities', id) || copy(activities.find(row => row.id === id) || null); }
  async saveActivity(activity) { return this.put('activities', activity.id, activity); }

  async getProgress(studentId, activityId) { return this.get('progress', `${studentId}\0${activityId}`); }
  async saveProgress(progressData) {
    const id = `${progressData.student_id}\0${progressData.activity_id}`;
    const existing = await this.get('progress', id) || {};
    return this.put('progress', id, { ...existing, ...copy(progressData), updated_at: new Date().toISOString() });
  }
  async listProgressForStudent(studentId) { return this.all('progress', 'student_id', studentId); }
  async listProgressForGroup(groupId) {
    const memberships = await this.listMembershipsByGroup(groupId);
    const rows = await Promise.all(memberships.map(member => this.listProgressForStudent(member.student_id)));
    return rows.flat();
  }

  async createHelpRequest(request) {
    const id = request.id || `hr_${crypto.randomUUID()}`;
    const saved = { ...copy(request), id, status: request.status || 'pending', staff_response: request.staff_response || null,
      created_at: request.created_at || new Date().toISOString() };
    await this.ref('helpRequests', id).create(saved); return saved;
  }
  async getHelpRequest(id) { return this.get('helpRequests', id); }
  async listHelpRequestsForStudent(studentId) { return (await this.all('helpRequests', 'student_id', studentId)).sort((a,b) => Date.parse(b.created_at)-Date.parse(a.created_at)); }
  async listHelpRequestsForGroup(groupId) { return (await this.all('helpRequests', 'group_id', groupId)).sort((a,b) => Date.parse(b.created_at)-Date.parse(a.created_at)); }
  async updateHelpRequest(id, updates) { return this.merge('helpRequests', id, { ...copy(updates), updated_at: new Date().toISOString() }); }

  async createReflection(reflection) {
    const id = reflection.id || `refl_${crypto.randomUUID()}`;
    const saved = { ...copy(reflection), id, created_at: reflection.created_at || new Date().toISOString() };
    await this.ref('reflections', id).create(saved); return saved;
  }
  async listReflectionsForStudent(studentId) { return (await this.all('reflections', 'student_id', studentId)).sort((a,b) => Date.parse(b.created_at)-Date.parse(a.created_at)); }
  async listReflectionsForGroup(groupId) { return (await this.all('reflections', 'group_id', groupId)).sort((a,b) => Date.parse(b.created_at)-Date.parse(a.created_at)); }

  async createAuthFlow(flow) { await this.ref('authFlows', flow.id).create({ ...copy(flow), expiresAt: new Date(flow.expiresAt) }); return flow; }
  async consumeAuthFlow(id) {
    const ref = this.ref('authFlows', id);
    return this.db.runTransaction(async tx => {
      const snap = await tx.get(ref);
      if (!snap.exists) return null;
      const flow = snap.data();
      const expiry = timestampMillis(flow.expiresAt);
      if (!Number.isFinite(expiry) || expiry <= Date.now()) { tx.delete(ref); return null; }
      tx.delete(ref); return flow;
    });
  }
  async createAppSession(token, session) {
    const ref = this.ref('authSessions', token);
    const { token: _ignored, ...stored } = copy(session);
    if (stored.expires_at) stored.expires_at = new Date(stored.expires_at);
    await ref.create(stored); return session;
  }
  async getAppSession(token) {
    const session = await this.get('authSessions', token);
    if (!session) return null;
    const expiry = session.expires_at ? timestampMillis(session.expires_at) : NaN;
    return { ...session, token,
      ...(session.expires_at ? { expires_at: Number.isFinite(expiry) ? new Date(expiry).toISOString() : '' } : {}) };
  }
  async deleteAppSession(token) {
    const ref = this.ref('authSessions', token);
    const snap = await ref.get(); if (!snap.exists) return false;
    await ref.delete(); return true;
  }
}

module.exports = { FirestoreStorageAdapter, B22_DATABASE_ID: DATABASE_ID };
