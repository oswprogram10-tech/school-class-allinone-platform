# Live E2E evidence - 2026-10-30

- Command: `node tests/run_game_execution_live.js`
- Environment: real `cloud/api_server.py` + `demo-think-grow` Auth/Firestore/Storage emulators + prepared Hosting + system Chrome
- Result: 30/30 pass, exit code 0
- Note: This is a work-environment run record. A reviewer must start the emulators (or set `THINKGROW_*_EMULATOR`) to reproduce it.

```text
PASS real API + Hosting: teacher console loads the synthetic class
PASS drawer-sort: actual gameplay verified (items placed=6/6, stage-clear shown)
PASS drawer-sort: student login + room-code join loads the real game and a safe tablet exit
PASS student session cannot open the teacher console
PASS drawer-sort: teacher stops the room from the console
PASS drawer-sort: console report shows the student participation record after stop
PASS drawer-sort: server report keeps participation separate from scores (no cross-game ranking)
PASS shape-clippers: actual gameplay verified (movement and Space cut changed the canvas)
PASS shape-clippers: student login + room-code join loads the real game and a safe tablet exit
PASS shape-clippers: teacher stops the room from the console
PASS shape-clippers: console report shows the student participation record after stop
PASS shape-clippers: server report keeps participation separate from scores (no cross-game ranking)
PASS edu-road: actual gameplay verified (road tile placed via toolbar click and canvas pointer (35 -> 34))
PASS edu-road: student login + room-code join loads the real game and a safe tablet exit
PASS edu-road: teacher stops the room from the console
PASS edu-road: console report shows the student participation record after stop
PASS edu-road: server report keeps participation separate from scores (no cross-game ranking)
PASS colorful-lab: actual gameplay verified (palette selection and pointer stroke changed the paint canvas)
PASS colorful-lab: student login + room-code join loads the real game and a safe tablet exit
PASS colorful-lab: teacher stops the room from the console
PASS colorful-lab: console report shows the student participation record after stop
PASS colorful-lab: server report keeps participation separate from scores (no cross-game ranking)
PASS fraction_blitz: student login + room-code join loads the real game and a safe tablet exit
PASS fraction_blitz: teacher stops the room from the console
PASS fraction_blitz: console report shows the student participation record after stop
PASS fraction_blitz: server report keeps participation separate from scores (no cross-game ranking)
PASS word_match: student login + room-code join loads the real game and a safe tablet exit
PASS word_match: teacher stops the room from the console
PASS word_match: console report shows the student participation record after stop
PASS word_match: server report keeps participation separate from scores (no cross-game ranking)
{"passed":true,"checks":30,"classId":"9eae6edd4a734019bdacde40abda3889","roomCodes":{"drawer-sort":"7625","shape-clippers":"4553","edu-road":"7081","colorful-lab":"9382","fraction_blitz":"9096","word_match":"2363"},"realApi":true,"emulators":"demo-think-grow","production":false,"studentViewport":"820x1180","teacherViewport":"1440x900"}
```
