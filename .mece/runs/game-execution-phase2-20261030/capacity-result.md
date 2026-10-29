# Engine capacity phase-2 run

Started: 2026-10-29T22:32:50.866Z

Scope: loopback synthetic gateway + real bundled engine child processes

- PASS cap-a-teacher engine entry starts — {"status":200,"ms":154,"location":"/play/alley8/class/synthetic-class-a/teacher/"}
- PASS cap-f-teacher engine entry starts — {"status":200,"ms":141,"location":"/play/donut/class/synthetic-class-f/teacher.html"}
- PASS cap-b-teacher engine entry starts — {"status":200,"ms":124,"location":"/play/alley8/class/synthetic-class-b/teacher/"}
- PASS cap-c-teacher engine entry starts — {"status":200,"ms":123,"location":"/play/alley8/class/synthetic-class-c/teacher/"}
- PASS four concurrent class-scoped engine processes are running — ["alley8__synthetic-class-a","donut__synthetic-class-f","alley8__synthetic-class-b","alley8__synthetic-class-c"]
- PASS all four processes are real child processes with pids — [{"key":"alley8__synthetic-class-a","pid":13776,"ready":true},{"key":"donut__synthetic-class-f","pid":9688,"ready":true},{"key":"alley8__synthetic-class-b","pid":19820,"ready":true},{"key":"alley8__synthetic-class-c","pid":21760,"ready":true}]
- PASS different engine types coexist as separate processes — ["alley8__synthetic-class-a","donut__synthetic-class-f","alley8__synthetic-class-b","alley8__synthetic-class-c"]
- PASS same-type/same-class entry reuses the running engine (no new process) — {"before":{"instance":"af018ed6-e6c4-41d7-a8ac-c4a8833a9f11","port":49156,"pid":13776,"ready":true,"exitCode":null},"after":{"instance":"af018ed6-e6c4-41d7-a8ac-c4a8833a9f11","port":49156,"pid":13776,"ready":true,"exitCode":null},"count":4}
- PASS fifth concurrent entry is rejected, not queued — {"status":429,"body":"{\"error\":\"동시에 실행할 수 있는 게임 방 수에 도달했습니다. 다른 방을 닫고 다시 시도해 주세요.\",\"code\":\"GAME_RUNTIME_CAPACITY\"}","engines":["alley8__synthetic-class-a","donut__synthetic-class-f","alley8__synthetic-class-b","alley8__synthetic-class-c"]}
- PASS fifth entry remains rejected on immediate retry (no queue drain) — 429
- PASS class A engine cookie cannot open the class B engine path — 401 {"error":"학생 또는 교사 화면에서 게임 입장을 눌러 주세요.","code":"ENGINE_UNAVAILABLE"}
- PASS crashed engine slot is released without same-room re-entry — {"killed_pid":13776,"engine_still_in_map":false,"engines":["donut__synthetic-class-f","alley8__synthetic-class-b","alley8__synthetic-class-c"]}
- PASS different class can claim the reclaimed slot — {"status":200,"new_class_engine":{"instance":"2f447501-f746-4704-b8f3-c19db3b38ab9","port":49168,"pid":19844,"ready":true,"exitCode":null},"engines":["donut__synthetic-class-f","alley8__synthetic-class-b","alley8__synthetic-class-c","alley8__synthetic-class-e"]}
- PASS EduWorld checkpoint restore rejects a foreign class scope — {"foreign_rejected":true,"valid_accepted":true,"response":{"type":"thinkgrow-state","error":true},"messages":2}
- PASS EduWorld checkpoint restore accepts the matching class scope — {"foreign_rejected":true,"valid_accepted":true,"response":{"type":"thinkgrow-state","error":true},"messages":2}

Summary: 15 pass / 0 fail