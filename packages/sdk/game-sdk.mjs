const PROTOCOL = "thinkgrow.game-host/2";
const MAX_EVENT_BYTES = 65536;
const EVENT_TYPES = new Set([
  "started", "stage_changed", "question_answered", "score_updated",
  "paused", "resumed", "checkpoint_saved", "completed", "heartbeat"
]);
const HOST_COMMANDS = new Set(["start", "pause", "resume", "stop"]);
const RESERVED_PAYLOAD_KEYS = new Set([
  "publisher_id", "game_id", "game_release", "content_sha256",
  "install_id", "run_id", "credential_epoch", "scope", "actor"
]);

function isPlainObject(value) {
  return value !== null && typeof value === "object" &&
    (Object.getPrototypeOf(value) === Object.prototype || Object.getPrototypeOf(value) === null);
}

function requiredString(value, field, max = 200) {
  if (typeof value !== "string" || value.length < 1 || value.length > max) {
    throw new TypeError("Invalid host context field: " + field);
  }
  return value;
}

function exactOrigin(value) {
  if (typeof value !== "string" || value === "*" || value === "null") {
    throw new TypeError("hostOrigin must be an exact HTTP(S) origin.");
  }
  const parsed = new URL(value);
  if (!["https:", "http:"].includes(parsed.protocol) || parsed.origin !== value) {
    throw new TypeError("hostOrigin must not contain a path, query, or fragment.");
  }
  return value;
}

function validateContext(value) {
  if (!isPlainObject(value)) throw new TypeError("Host context must be an object.");
  requiredString(value.publisher_id, "publisher_id", 63);
  requiredString(value.game_id, "game_id", 32);
  requiredString(value.game_release, "game_release");
  if (typeof value.content_sha256 !== "string" || !/^[0-9a-f]{64}$/.test(value.content_sha256)) {
    throw new TypeError("Invalid host context field: content_sha256");
  }
  requiredString(value.install_id, "install_id");
  requiredString(value.run_id, "run_id");
  if (!Number.isSafeInteger(value.credential_epoch) || value.credential_epoch < 0) {
    throw new TypeError("Invalid host context field: credential_epoch");
  }
  if (!["cloud_server", "classroom_server", "device_solo"].includes(value.source)) {
    throw new TypeError("Invalid host context field: source");
  }
  if (!isPlainObject(value.scope)) throw new TypeError("Host scope must be an object.");
  const scope = {};
  for (const key of ["class_id", "student_id"]) {
    const item = value.scope[key];
    if (item !== undefined && item !== null) scope[key] = requiredString(item, "scope." + key);
  }
  if (!isPlainObject(value.capabilities) || !Array.isArray(value.capabilities.events) ||
      value.capabilities.events.some((item) => typeof item !== "string" || !EVENT_TYPES.has(item)) ||
      !["none", "read", "read_write"].includes(value.capabilities.checkpoint)) {
    throw new TypeError("Invalid host capabilities.");
  }
  return Object.freeze({
    publisher_id: value.publisher_id,
    game_id: value.game_id,
    game_release: value.game_release,
    content_sha256: value.content_sha256,
    install_id: value.install_id,
    run_id: value.run_id,
    credential_epoch: value.credential_epoch,
    source: value.source,
    scope: Object.freeze(scope),
    capabilities: Object.freeze({
      events: Object.freeze([...new Set(value.capabilities.events)]),
      checkpoint: value.capabilities.checkpoint
    })
  });
}

export class GameHostSDK {
  constructor({
    windowRef = globalThis.window,
    hostOrigin,
    timeoutMs = 10000,
    idFactory = () => {
      if (!globalThis.crypto || typeof globalThis.crypto.randomUUID !== "function") {
        throw new Error("crypto.randomUUID is required.");
      }
      return globalThis.crypto.randomUUID();
    },
    now = () => new Date().toISOString()
  } = {}) {
    if (!windowRef || typeof windowRef.addEventListener !== "function" || !windowRef.parent) {
      throw new TypeError("A browser window inside the game host is required.");
    }
    if (windowRef.parent === windowRef) throw new TypeError("The game must run inside the host frame.");
    if (!Number.isSafeInteger(timeoutMs) || timeoutMs < 100 || timeoutMs > 60000) {
      throw new TypeError("timeoutMs must be between 100 and 60000.");
    }
    this.window = windowRef;
    this.hostOrigin = exactOrigin(hostOrigin);
    this.timeoutMs = timeoutMs;
    this.idFactory = idFactory;
    this.now = now;
    this.context = null;
    this.port = null;
    this.sequence = 0;
    this.initializing = false;
    this._initCleanup = null;
    this._initReject = null;
    this.commands = new Set();
    this.pending = new Map();
    this.disposed = false;
    this._onPortMessage = this._onPortMessage.bind(this);
  }

  initialize() {
    if (this.disposed) return Promise.reject(new Error("SDK has been disposed."));
    if (this.context || this.initializing) return Promise.reject(new Error("SDK initialization is single-use."));
    this.initializing = true;

    return new Promise((resolve, reject) => {
      const cleanup = () => {
        clearTimeout(timer);
        this.window.removeEventListener("message", receive);
        this._initCleanup = null;
        this._initReject = null;
      };
      this._initCleanup = cleanup;
      this._initReject = reject;
      const timer = setTimeout(() => {
        cleanup();
        this.initializing = false;
        reject(new Error("Timed out waiting for the game host."));
      }, this.timeoutMs);
      const receive = (event) => {
        if (event.source !== this.window.parent || event.origin !== this.hostOrigin) return;
        const data = event.data;
        if (!isPlainObject(data) || data.type !== "THINKGROW_GAME_INIT" ||
            data.protocol !== PROTOCOL || !Array.isArray(event.ports) || event.ports.length !== 1) return;
        let context;
        try {
          context = validateContext(data.context);
        } catch (error) {
          cleanup();
          this.initializing = false;
          reject(error);
          return;
        }
        cleanup();
        this.initializing = false;
        this.context = context;
        this.port = event.ports[0];
        this.port.addEventListener("message", this._onPortMessage);
        if (typeof this.port.start === "function") this.port.start();
        this.port.postMessage({ type: "THINKGROW_GAME_READY", protocol: PROTOCOL });
        resolve(context);
      };
      this.window.addEventListener("message", receive);
    });
  }

  onCommand(handler) {
    if (typeof handler !== "function") throw new TypeError("handler must be a function.");
    this.commands.add(handler);
    return () => this.commands.delete(handler);
  }

  emitEvent(eventType, payload = {}) {
    this._assertReady();
    if (!EVENT_TYPES.has(eventType) || !this.context.capabilities.events.includes(eventType)) {
      throw new Error("The host did not grant this event capability.");
    }
    if (!isPlainObject(payload)) throw new TypeError("Event payload must be a plain object.");
    for (const key of Object.keys(payload)) {
      if (RESERVED_PAYLOAD_KEYS.has(key)) {
        throw new TypeError("Event payload cannot replace host-owned identity fields: " + key);
      }
    }
    const serialized = JSON.stringify(payload);
    if (typeof serialized !== "string" || new TextEncoder().encode(serialized).byteLength > MAX_EVENT_BYTES) {
      throw new TypeError("Event payload exceeds the size limit or is not JSON serializable.");
    }
    this.sequence += 1;
    const event = {
      type: "THINKGROW_GAME_EVENT",
      event_id: this.idFactory(),
      sequence: this.sequence,
      publisher_id: this.context.publisher_id,
      game_id: this.context.game_id,
      game_release: this.context.game_release,
      content_sha256: this.context.content_sha256,
      install_id: this.context.install_id,
      run_id: this.context.run_id,
      credential_epoch: this.context.credential_epoch,
      source: this.context.source,
      scope: this.context.scope,
      event_type: eventType,
      payload: JSON.parse(serialized),
      client_claimed_at: this.now()
    };
    this.port.postMessage(event);
    return event.event_id;
  }

  saveCheckpoint(checkpoint) {
    this._assertReady();
    if (this.context.capabilities.checkpoint !== "read_write") throw new Error("Checkpoint write capability was not granted.");
    if (!isPlainObject(checkpoint)) throw new TypeError("Checkpoint must be a plain object.");
    return this._requestHost("CHECKPOINT_SAVE", { checkpoint });
  }

  loadCheckpoint() {
    this._assertReady();
    if (!["read", "read_write"].includes(this.context.capabilities.checkpoint)) throw new Error("Checkpoint read capability was not granted.");
    return this._requestHost("CHECKPOINT_LOAD", {});
  }

  dispose() {
    if (this.disposed) return;
    this.disposed = true;
    const cancelInitialization = this._initCleanup;
    const rejectInitialization = this._initReject;
    if (cancelInitialization) cancelInitialization();
    this.initializing = false;
    if (rejectInitialization) rejectInitialization(new Error("SDK disposed before initialization."));
    if (this.port) {
      this.port.removeEventListener("message", this._onPortMessage);
      this.port.close();
    }
    for (const [requestId, pending] of this.pending) {
      clearTimeout(pending.timer);
      pending.reject(new Error("SDK disposed before host response."));
      this.pending.delete(requestId);
    }
    this.commands.clear();
    this.port = null;
    this.context = null;
  }

  _requestHost(type, data) {
    this._assertReady();
    const requestId = this.idFactory();
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(requestId);
        reject(new Error("Timed out waiting for host response."));
      }, this.timeoutMs);
      this.pending.set(requestId, { resolve, reject, timer });
      this.port.postMessage({
        type,
        request_id: requestId,
        run_id: this.context.run_id,
        install_id: this.context.install_id,
        credential_epoch: this.context.credential_epoch,
        ...data
      });
    });
  }

  _onPortMessage(event) {
    const data = event.data;
    if (!isPlainObject(data)) return;
    if (data.type === "THINKGROW_HOST_COMMAND" && HOST_COMMANDS.has(data.command)) {
      for (const handler of this.commands) handler(data.command, data.payload || {});
      return;
    }
    if (data.type !== "THINKGROW_HOST_RESPONSE" || typeof data.request_id !== "string") return;
    const pending = this.pending.get(data.request_id);
    if (!pending) return;
    this.pending.delete(data.request_id);
    clearTimeout(pending.timer);
    if (data.ok === true) pending.resolve(data.data);
    else pending.reject(new Error(typeof data.error === "string" ? data.error : "Host request failed."));
  }

  _assertReady() {
    if (this.disposed || !this.context || !this.port) throw new Error("SDK is not initialized.");
  }
}

export const GAME_HOST_PROTOCOL = PROTOCOL;