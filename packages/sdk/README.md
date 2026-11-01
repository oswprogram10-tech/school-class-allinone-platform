# Game Host SDK v2

This browser SDK is additive. Existing games continue to load 게임_서버/game_sdk.js until a later migration stage.

The host embeds a game frame, creates a MessageChannel, and sends THINKGROW_GAME_INIT with protocol thinkgrow.game-host/2, a verified host context, and one transferred port. The game initializes GameHostSDK with an exact hostOrigin. The SDK accepts only a message from window.parent with that origin and protocol. It never sends to window.parent with a wildcard origin.

The host context is host-authored and includes publisher/game/release/content identity, install_id, run_id, credential_epoch, source, scope, and the event capabilities granted to this run. It must not contain Firebase cookies, API keys, general-purpose bearer tokens, or database credentials. The host still reauthorizes every event and checkpoint request; client identity and timestamps are claims, not authority.

Game code can emit only event types present in the host context. Checkpoint read/write access is separately granted as none, read, or read_write; the SDK rejects requests outside that grant. Event identity, sequence, release, source, and scope are copied from that context; payloads are JSON objects limited to 64 KiB and cannot replace the host-owned top-level identity fields. The host treats all payload content as untrusted.

Host lifecycle commands flow into the game over the MessagePort. Checkpoint save/load requests return through the same port and must be authorized by the host. The SDK does not provide filesystem access, arbitrary fetch permissions, process execution, or native plugins.