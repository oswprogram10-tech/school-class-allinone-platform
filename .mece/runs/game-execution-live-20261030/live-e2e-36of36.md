# Live game-execution E2E — 36/36 (2026-10-30)

Command: `node tests/run_game_execution_live.js`
Environment: `demo-think-grow` Auth/Firestore/Storage emulators, prepared Hosting artifact, headless Chrome. Synthetic teacher/student/class only. No production access, deployment, or real class.

```text
PASS real API + Hosting: teacher console loads the synthetic class
PASS drawer-sort: actual gameplay verified (touch drag at 820x1180 placed 6/6 items, stage-clear shown)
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
PASS content: synthetic true_false problems snapshotted into an immutable set (v1, 2 questions)
PASS content question-quiz: teacher page starts a room for the synthetic set (code 9453)
PASS content question-quiz: student joins by room code, answers 2 questions in the browser, and sees the finish card
PASS content class-goal: teacher page starts a room for the synthetic set (code 3356)
PASS content class-goal: two correct browser answers raise the shared class goal to 2/2
PASS content class-goal: server records shared progress 2/2 and a completed session
{"passed":true,"checks":36,"classId":"8d4f05f0bd904820961a70c694b93719","roomCodes":{"drawer-sort":"2582","shape-clippers":"6373","edu-road":"8628","colorful-lab":"4943","fraction_blitz":"2975","word_match":"1745"},"contentSetId":"03d5a3a7ce4044bbb006239b7ea4b250","contentGames":["question-quiz","class-goal"],"realApi":true,"emulators":"demo-think-grow","production":false,"studentViewport":"820x1180","teacherViewport":"1440x900"}

```
