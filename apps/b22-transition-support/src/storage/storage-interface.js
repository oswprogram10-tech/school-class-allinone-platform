/**
 * B22 Transition Support Storage Adapter Interface
 *
 * Defines the contract for all persistent storage implementations.
 * B22 does not access ThinkGrow Firestore or local SQLite directly.
 * Local development uses InMemoryStorageAdapter or JsonFileStorageAdapter.
 * Production uses FirestoreStorageAdapter with B22's dedicated named database;
 * local development uses InMemoryStorageAdapter or JsonFileStorageAdapter.
 */

class StorageAdapterInterface {
  // Transition Groups
  async createGroup(group) { throw new Error('Not implemented'); }
  async getGroup(id) { throw new Error('Not implemented'); }
  async listGroupsForStaff(staffId) { throw new Error('Not implemented'); }
  async updateGroup(id, updates) { throw new Error('Not implemented'); }

  // Memberships
  async addMembership(membership) { throw new Error('Not implemented'); }
  async removeMembership(groupId, studentId) { throw new Error('Not implemented'); }
  async getMembership(groupId, studentId) { throw new Error('Not implemented'); }
  async listMembershipsByGroup(groupId) { throw new Error('Not implemented'); }
  async getStudentGroup(studentId) { throw new Error('Not implemented'); }

  // School Transition Guides
  async getSchoolGuide(schoolId) { throw new Error('Not implemented'); }
  async saveSchoolGuide(schoolId, guideData) { throw new Error('Not implemented'); }
  async listPublishedSchoolGuides() { throw new Error('Not implemented'); }

  // Common Transition Guides
  async getCommonGuide() { throw new Error('Not implemented'); }
  async saveCommonGuide(guideData) { throw new Error('Not implemented'); }

  // Activities & Checklists
  async listActivitiesByPeriod(period) { throw new Error('Not implemented'); }
  async getActivity(id) { throw new Error('Not implemented'); }
  async saveActivity(activity) { throw new Error('Not implemented'); }

  // Student Progress (Checklist completions)
  async getProgress(studentId, activityId) { throw new Error('Not implemented'); }
  async saveProgress(progressData) { throw new Error('Not implemented'); }
  async listProgressForStudent(studentId) { throw new Error('Not implemented'); }
  async listProgressForGroup(groupId) { throw new Error('Not implemented'); }

  // Help Requests
  async createHelpRequest(request) { throw new Error('Not implemented'); }
  async getHelpRequest(id) { throw new Error('Not implemented'); }
  async listHelpRequestsForStudent(studentId) { throw new Error('Not implemented'); }
  async listHelpRequestsForGroup(groupId) { throw new Error('Not implemented'); }
  async updateHelpRequest(id, updates) { throw new Error('Not implemented'); }

  // Reflections
  async createReflection(reflection) { throw new Error('Not implemented'); }
  async listReflectionsForStudent(studentId) { throw new Error('Not implemented'); }
  async listReflectionsForGroup(groupId) { throw new Error('Not implemented'); }
}

/**
 * UnconfiguredStorageAdapter
 * Fail-closed default storage adapter when operating in unconfigured production mode.
 */
class UnconfiguredStorageAdapter extends StorageAdapterInterface {
  _throwUnconfigured() {
    throw new Error('STORAGE_UNCONFIGURED: 운영 데이터베이스 저장소가 아직 구성되지 않았습니다.');
  }

  async createGroup() { this._throwUnconfigured(); }
  async getGroup() { this._throwUnconfigured(); }
  async listGroupsForStaff() { this._throwUnconfigured(); }
  async updateGroup() { this._throwUnconfigured(); }
  async addMembership() { this._throwUnconfigured(); }
  async removeMembership() { this._throwUnconfigured(); }
  async getMembership() { this._throwUnconfigured(); }
  async listMembershipsByGroup() { this._throwUnconfigured(); }
  async getStudentGroup() { this._throwUnconfigured(); }
  async getSchoolGuide() { this._throwUnconfigured(); }
  async saveSchoolGuide() { this._throwUnconfigured(); }
  async listPublishedSchoolGuides() { this._throwUnconfigured(); }
  async getCommonGuide() { this._throwUnconfigured(); }
  async saveCommonGuide() { this._throwUnconfigured(); }
  async listActivitiesByPeriod() { this._throwUnconfigured(); }
  async getActivity() { this._throwUnconfigured(); }
  async saveActivity() { this._throwUnconfigured(); }
  async getProgress() { this._throwUnconfigured(); }
  async saveProgress() { this._throwUnconfigured(); }
  async listProgressForStudent() { this._throwUnconfigured(); }
  async listProgressForGroup() { this._throwUnconfigured(); }
  async createHelpRequest() { this._throwUnconfigured(); }
  async getHelpRequest() { this._throwUnconfigured(); }
  async listHelpRequestsForStudent() { this._throwUnconfigured(); }
  async listHelpRequestsForGroup() { this._throwUnconfigured(); }
  async updateHelpRequest() { this._throwUnconfigured(); }
  async createReflection() { this._throwUnconfigured(); }
  async listReflectionsForStudent() { this._throwUnconfigured(); }
  async listReflectionsForGroup() { this._throwUnconfigured(); }
}

module.exports = {
  StorageAdapterInterface,
  UnconfiguredStorageAdapter,
};
