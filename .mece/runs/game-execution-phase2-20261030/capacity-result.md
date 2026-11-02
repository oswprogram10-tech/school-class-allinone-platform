# Engine capacity phase-2 run

Started: 2026-11-01T14:06:07.939Z

Scope: loopback synthetic gateway + real bundled engine child processes

- PASS cap-a-teacher engine entry starts — {"status":200,"ms":165,"location":"/play/alley8/class/synthetic-class-a/teacher/"}
- PASS cap-f-teacher engine entry starts — {"status":200,"ms":140,"location":"/play/donut/class/synthetic-class-f/teacher.html"}
- PASS cap-b-teacher engine entry starts — {"status":200,"ms":137,"location":"/play/alley8/class/synthetic-class-b/teacher/"}
- PASS cap-c-teacher engine entry starts — {"status":200,"ms":143,"location":"/play/alley8/class/synthetic-class-c/teacher/"}
- PASS four concurrent class-scoped engine processes are running — ["alley8__synthetic-class-a","donut__synthetic-class-f","alley8__synthetic-class-b","alley8__synthetic-class-c"]
- PASS all four processes are real child processes with pids — [{"key":"alley8__synthetic-class-a","pid":7496,"ready":true},{"key":"donut__synthetic-class-f","pid":25552,"ready":true},{"key":"alley8__synthetic-class-b","pid":39636,"ready":true},{"key":"alley8__synthetic-class-c","pid":25036,"ready":true}]
- PASS different engine types coexist as separate processes — ["alley8__synthetic-class-a","donut__synthetic-class-f","alley8__synthetic-class-b","alley8__synthetic-class-c"]
- PASS same-type/same-class entry reuses the running engine (no new process) — {"before":{"instance":"fdb5a93c-8114-40c1-87e4-9e9e6550b9e9","port":56949,"pid":7496,"ready":true,"exitCode":null},"after":{"instance":"fdb5a93c-8114-40c1-87e4-9e9e6550b9e9","port":56949,"pid":7496,"ready":true,"exitCode":null},"count":4}
- PASS fifth concurrent entry is rejected, not queued — {"status":429,"body":"{\"error\":\"동시에 실행할 수 있는 게임 방 수에 도달했습니다. 다른 방을 닫고 다시 시도해 주세요.\",\"code\":\"GAME_RUNTIME_CAPACITY\"}","engines":["alley8__synthetic-class-a","donut__synthetic-class-f","alley8__synthetic-class-b","alley8__synthetic-class-c"]}
- PASS fifth entry remains rejected on immediate retry (no queue drain) — 429
- PASS class A engine cookie cannot open the class B engine path — 401 {"error":"학생 또는 교사 화면에서 게임 입장을 눌러 주세요.","code":"ENGINE_UNAVAILABLE"}
- PASS crashed engine slot is released without same-room re-entry — {"killed_pid":7496,"engine_still_in_map":false,"engines":["donut__synthetic-class-f","alley8__synthetic-class-b","alley8__synthetic-class-c"]}
- PASS different class can claim the reclaimed slot — {"status":200,"new_class_engine":{"instance":"47a5715f-6e24-4329-a341-7bc47e11721c","port":56961,"pid":37072,"ready":true,"exitCode":null},"engines":["donut__synthetic-class-f","alley8__synthetic-class-b","alley8__synthetic-class-c","alley8__synthetic-class-e"]}
- PASS EduWorld checkpoint restore rejects a foreign class scope — {"foreign_rejected":true,"valid_accepted":true,"response":{"type":"thinkgrow-state","error":true},"messages":2}
- PASS EduWorld checkpoint restore accepts the matching class scope — {"foreign_rejected":true,"valid_accepted":true,"response":{"type":"thinkgrow-state","error":true},"messages":2}

Summary: 15 pass / 0 fail