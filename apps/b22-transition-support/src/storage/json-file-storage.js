/**
 * JSON File Persistent Storage Adapter for B22 Transition Support
 *
 * Implements persistent server-side file storage for local development and testing,
 * avoiding any dependence on browser localStorage.
 *
 * Safety Constraint:
 * Local JSON file storage is strictly limited to development mode (B22_ENV=development).
 * In production mode, constructing or using this adapter throws a CONFIG_ERROR.
 */

const fs = require('node:fs');
const path = require('node:path');
const { InMemoryStorageAdapter } = require('./in-memory-storage');

class JsonFileStorageAdapter extends InMemoryStorageAdapter {
  constructor(filePath, options = {}) {
    const env = options.env || process.env.B22_ENV || 'production';
    if (env !== 'development') {
      throw new Error('CONFIG_ERROR: JsonFileStorageAdapter는 개발 환경(B22_ENV=development)에서만 사용 가능합니다.');
    }

    super();
    this.filePath = filePath || path.join(__dirname, '..', '..', 'data', 'b22-local-store.json');
    this.initFile();
  }

  initFile() {
    try {
      const dir = path.dirname(this.filePath);
      if (!fs.existsSync(dir)) {
        fs.mkdirSync(dir, { recursive: true });
      }
      if (fs.existsSync(this.filePath)) {
        const raw = fs.readFileSync(this.filePath, 'utf-8');
        const data = JSON.parse(raw);
        this.loadSeed(data);
      } else {
        this.persist();
      }
    } catch (err) {
      console.warn(`[JsonFileStorage] Could not load from file, using in-memory state: ${err.message}`);
    }
  }

  persist() {
    try {
      const dump = {
        groups: Array.from(this.groups.values()),
        memberships: Array.from(this.memberships.values()),
        schoolGuides: Array.from(this.schoolGuides.values()),
        commonGuide: this.commonGuide,
        activities: Array.from(this.activities.values()),
        progress: Array.from(this.progress.values()),
        helpRequests: Array.from(this.helpRequests.values()),
        reflections: Array.from(this.reflections.values()),
      };
      fs.writeFileSync(this.filePath, JSON.stringify(dump, null, 2), 'utf-8');
    } catch (err) {
      console.error(`[JsonFileStorage] Save failed: ${err.message}`);
    }
  }

  async createGroup(g) {
    const res = await super.createGroup(g);
    this.persist();
    return res;
  }

  async removeMembership(groupId, studentId) {
    const result = await super.removeMembership(groupId, studentId);
    this.persist(); return result;
  }

  async updateGroup(id, u) {
    const res = await super.updateGroup(id, u);
    this.persist();
    return res;
  }

  async addMembership(m) {
    const res = await super.addMembership(m);
    this.persist();
    return res;
  }

  async saveCommonGuide(g) {
    const res = await super.saveCommonGuide(g);
    this.persist();
    return res;
  }

  async saveSchoolGuide(s, g) {
    const res = await super.saveSchoolGuide(s, g);
    this.persist();
    return res;
  }

  async saveActivity(a) {
    const res = await super.saveActivity(a);
    this.persist();
    return res;
  }

  async saveProgress(p) {
    const res = await super.saveProgress(p);
    this.persist();
    return res;
  }

  async createHelpRequest(r) {
    const res = await super.createHelpRequest(r);
    this.persist();
    return res;
  }

  async updateHelpRequest(id, u) {
    const res = await super.updateHelpRequest(id, u);
    this.persist();
    return res;
  }

  async createReflection(r) {
    const res = await super.createReflection(r);
    this.persist();
    return res;
  }
}

module.exports = {
  JsonFileStorageAdapter,
};
