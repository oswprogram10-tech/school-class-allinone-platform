const assert = require("node:assert/strict");
const test = require("node:test");

function fakeWindow() {
  const handlers = new Set();
  const parent = {};
  return {
    parent,
    addEventListener(type, handler) {
      if (type === "message") handlers.add(handler);
    },
    removeEventListener(type, handler) {
      if (type === "message") handlers.delete(handler);
    },
    listenerCount() {
      return handlers.size;
    },
    dispatch(event) {
      for (const handler of [...handlers]) handler(event);
    }
  };
}

function fakePort() {
  const handlers = new Set();
  return {
    sent: [],
    addEventListener(type, handler) {
      if (type === "message") handlers.add(handler);
    },
    removeEventListener(type, handler) {
      if (type === "message") handlers.delete(handler);
    },
    start() {},
    close() {},
    postMessage(data) {
      this.sent.push(data);
    },
    dispatch(data) {
      for (const handler of [...handlers]) handler({ data });
    }
  };
}

function hostContext() {
  return {
    publisher_id: "demo-school",
    game_id: "sample-word-match",
    game_release: "demo-school/sample-word-match@1.0.0",
    content_sha256: "a".repeat(64),
    install_id: "install-1",
    run_id: "run-1",
    credential_epoch: 7,
    source: "classroom_server",
    scope: { class_id: "class-1", student_id: "student-opaque-1" },
    capabilities: { events: ["started", "completed"], checkpoint: "read_write" }
  };
}

test("requires an exact HTTP(S) host origin", async () => {
  const { GameHostSDK } = await import("../packages/sdk/game-sdk.mjs");
  const windowRef = fakeWindow();
  assert.throws(() => new GameHostSDK({ windowRef, hostOrigin: "*" }));
  assert.throws(() => new GameHostSDK({ windowRef, hostOrigin: "https://school.example/path" }));
});

test("accepts only the parent host and emits host-owned event identity", async () => {
  const { GameHostSDK, GAME_HOST_PROTOCOL } = await import("../packages/sdk/game-sdk.mjs");
  const windowRef = fakeWindow();
  const port = fakePort();
  let nextId = 0;
  const sdk = new GameHostSDK({
    windowRef,
    hostOrigin: "https://school.example",
    idFactory: () => "event-" + (++nextId),
    now: () => "2026-11-01T00:00:00.000Z"
  });
  const ready = sdk.initialize();

  windowRef.dispatch({
    source: {},
    origin: "https://school.example",
    data: { type: "THINKGROW_GAME_INIT", protocol: GAME_HOST_PROTOCOL, context: hostContext() },
    ports: [fakePort()]
  });
  windowRef.dispatch({
    source: windowRef.parent,
    origin: "https://attacker.example",
    data: { type: "THINKGROW_GAME_INIT", protocol: GAME_HOST_PROTOCOL, context: hostContext() },
    ports: [fakePort()]
  });
  windowRef.dispatch({
    source: windowRef.parent,
    origin: "https://school.example",
    data: { type: "THINKGROW_GAME_INIT", protocol: GAME_HOST_PROTOCOL, context: hostContext() },
    ports: [port]
  });

  const context = await ready;
  assert.equal(context.run_id, "run-1");
  assert.equal(port.sent[0].type, "THINKGROW_GAME_READY");

  const eventId = sdk.emitEvent("completed", { score: 9 });
  const event = port.sent[1];
  assert.equal(eventId, "event-1");
  assert.equal(event.run_id, "run-1");
  assert.equal(event.install_id, "install-1");
  assert.equal(event.scope.student_id, "student-opaque-1");
  assert.equal(event.sequence, 1);
  assert.equal(event.payload.score, 9);
  assert.throws(() => sdk.emitEvent("heartbeat", {}), /capability/);
  assert.throws(() => sdk.emitEvent("completed", { run_id: "attacker-run" }), /host-owned/);
  const checkpointResult = sdk.saveCheckpoint({ stage: 3 });
  const checkpointRequest = port.sent[2];
  assert.equal(checkpointRequest.type, "CHECKPOINT_SAVE");
  assert.equal(checkpointRequest.run_id, "run-1");
  port.dispatch({ type: "THINKGROW_HOST_RESPONSE", request_id: checkpointRequest.request_id, ok: true, data: { saved: true } });
  assert.deepEqual(await checkpointResult, { saved: true });
  sdk.dispose();
});

test("times out without a valid host handshake", async () => {
  const { GameHostSDK } = await import("../packages/sdk/game-sdk.mjs");
  const sdk = new GameHostSDK({
    windowRef: fakeWindow(),
    hostOrigin: "https://school.example",
    timeoutMs: 100
  });
  await assert.rejects(sdk.initialize(), /Timed out/);
  sdk.dispose();
});
test("dispose rejects and cleans up a pending initialization", async () => {
  const { GameHostSDK } = await import("../packages/sdk/game-sdk.mjs");
  const windowRef = fakeWindow();
  const sdk = new GameHostSDK({
    windowRef,
    hostOrigin: "https://school.example",
    timeoutMs: 10000
  });
  const pending = sdk.initialize();
  sdk.dispose();
  await assert.rejects(pending, /disposed before initialization/);
  const { GAME_HOST_PROTOCOL } = await import("../packages/sdk/game-sdk.mjs");
  windowRef.dispatch({
    source: windowRef.parent,
    origin: "https://school.example",
    data: { type: "THINKGROW_GAME_INIT", protocol: GAME_HOST_PROTOCOL, context: hostContext() },
    ports: [fakePort()]
  });
  assert.equal(windowRef.listenerCount(), 0);
});
test("denies checkpoint reads when the host grants no checkpoint capability", async () => {
  const { GameHostSDK, GAME_HOST_PROTOCOL } = await import("../packages/sdk/game-sdk.mjs");
  const windowRef = fakeWindow();
  const port = fakePort();
  const context = hostContext();
  context.capabilities.checkpoint = "none";
  const sdk = new GameHostSDK({
    windowRef,
    hostOrigin: "https://school.example",
    idFactory: () => "request-1"
  });
  const ready = sdk.initialize();
  windowRef.dispatch({
    source: windowRef.parent,
    origin: "https://school.example",
    data: { type: "THINKGROW_GAME_INIT", protocol: GAME_HOST_PROTOCOL, context },
    ports: [port]
  });
  await ready;
  assert.throws(() => sdk.loadCheckpoint(), /capability was not granted/);
  sdk.dispose();
});