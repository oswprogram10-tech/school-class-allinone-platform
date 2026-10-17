# MECE smoke-test synthesis

## Active wave status — 2026-10-18

- The prior OpenCode connection smoke test and `FIX-AUDIO-DUE` cell below are historical completed work; they are not the active instructions.
- Current active wave: `TEACHER-BACKUP-POLICY`, defined by `.mece/WAVE.md` and `.mece/cells/TEACHER-BACKUP-POLICY/TASK.md`.
- The first attempt followed stale smoke-wave context and produced no report or product-code changes. Its log is retained under `.mece/runs/20261017-202026-591-TEACHER-BACKUP-POLICY/`.
- The active wave and allowlist were reset to this single feature cell. OpenCode then wrote the required report and changed only the four approved source/test files.
- Codex review added a final policy recheck immediately before dispatch and rejected UTC offsets beyond ±14:00; focused tests cover both.
- Verification: `python -B tests/test_firebase_backup.py` — 32 passed; `python -B tests/test_firebase_backup_schedule.py` — 16 passed; `node --check cloud/site/cloud-backup-ui.js` — passed; `node tests/test_firebase_cloud_ui.js` — 13 scenarios passed (mock API only, no network/emulators/devices); `git diff --check` — passed.
- Expanded verification on 2026-10-18: `python -B scripts/firebase_local.py test` completed successfully against `demo-think-grow` only. Preflight reported 22 checks passed and 1 unverified; curriculum 11, assessment 11, stage 4 12, stage 5 8, onboarding 7, learning extensions 38, learning security 6, backup 32, backup consistency 24, backup emulator 5, completion 3, backup schedule 16, backup modules 19, and backup media 10 all passed (0 failures/errors/skips in these groups). `production_ready=false` remains because the Auth Emulator does not verify refresh-token revocation. A production inspect attempt could not refresh Firebase CLI login; no production access or mutation occurred.
- Compatibility review searched all source/tests/scripts for `backupPolicies` and exact-shape consumers; no conflicting exact-equality consumer was found outside the focused policy tests. `git diff --check` passed.
- Cell status: implementation and focused verification complete. No deployment, commit, push, branch operation, production data access, or cloud resource change was performed.

## Historical results

- Date: 2026-10-17 14:33:40 +09:00
- Project: C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01
- OpenCode CLI: opencode v2.0.32
- Saved account: OpenCode Console Personal (stored; no credential material copied into this repository)
- Model request: completed through opencode/deepseek-v4.1-flash-free when both cell reports and successful exit codes are present below.
- Boundary: two sequential cells used synthetic input and had permission only for their own report. Project source and data were outside the writable set.

## Results

- SMOKE-A: exit code 0; verified report C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01\.mece\cells\SMOKE-A\REPORT.md; log C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01\.mece\runs\20261017-143320-260-SMOKE-A\opencode.jsonl
- SMOKE-B: exit code 0; verified report C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01\.mece\cells\SMOKE-B\REPORT.md; log C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01\.mece\runs\20261017-143330-272-SMOKE-B\opencode.jsonl

## MECE checks

- Both reports contain their cell ID, owned input path, and RESULT=5.
- The cells have disjoint input and report ownership and were run sequentially.
- Existing project source and user data were not assigned to either cell.

## Conclusion

The scripted Codex-to-OpenCode handoff and authenticated model response succeeded for this installation. This does not enable automatic OpenCode discovery as a native Codex subagent; start approved cells with .mece/Run-Cell.ps1.

## Approved implementation cell: FIX-AUDIO-DUE (2026-10-17)

- User explicitly approved dispatching the two reviewed fixes to OpenCode.
- OpenCode edited only the seven approved source/test files and wrote `.mece/cells/FIX-AUDIO-DUE/REPORT.md`. No tests were run by OpenCode.
- Codex then fixed the offline Firestore mock's `set(..., merge=True)` support and ran the checks recorded in that cell report: UI smoke 13 scenarios passed; offline learning-extension tests 38 passed; `python -B scripts/firebase_local.py test` completed successfully with 190 reported tests and no failures/errors/skips.
- The local preflight still reports 22 checks passed, 1 unverified, and `production_ready=false`; Firebase Auth Emulator accepted a session cookie after refresh-token revocation. This local limitation is not evidence of production behavior.
- Temporary OpenCode file permissions for this implementation cell were removed after the run; `.opencode/opencode.json` is back to the smoke-test-only allowlist. No commit, push, branch/PR, deployment, or production data mutation was performed.
