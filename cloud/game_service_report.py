"""Class-wide game report section of the game service, split out as a mixin.

``GameService`` in ``cloud/game_service.py`` inherits ``GameReportMixin``.
Rule: this module never imports ``cloud.game_service`` (that module imports this one).
"""
from datetime import datetime, timezone

from .game_service_shared import (BUILTIN_GAMES, VERIFIED_CONTENT_SESSION_STATUSES,
                                  _game_report_label, _report_earlier, _report_iso, _report_later,
                                  _safe_id)
from . import core_store


class GameReportMixin:
    """Class-wide game report methods of ``GameService``."""

    # --------------------------------------------------------------------------
    # Class-wide game report (read-only, evidence-grounded)
    # --------------------------------------------------------------------------
    def _class_roster(self, class_id):
        """Active students of one class, resolved to display names.

        Mirrors the roster authority used elsewhere: a membership is the
        enrolment record, and the student profile only supplies the name.
        """
        roster = {}
        members = core_store.class_membership_collection(self.db).where("class_id", "==", class_id).stream()
        for member in members:
            data = member.to_dict() or {}
            if data.get("active") is not True:
                continue
            student_id = data.get("student_id")
            if not isinstance(student_id, str) or not student_id:
                continue
            profile = self.db.collection("students").document(student_id).get()
            profile_data = profile.to_dict() if profile.exists else None
            roster[student_id] = (profile_data or {}).get("name") or "학생"
        return roster

    def get_class_game_report(self, actor, class_id):
        """Per-game class report built only from records that actually exist.

        Record sources and their trust levels are kept separate:
        - `gameRooms` participants = participation/connection record only.
        - `gameActivityLogs` = student self-report, never a verified result.
        - `gameContentProgress`/`gameContentAttempts` = server-graded question-game
          results, included only for sessions the teacher already finished.
        Nothing is summed, ranked, or graded across games, and no per-game field is
        invented when the underlying record does not carry it.
        """
        class_id = _safe_id(class_id, "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="read", roster=True)

        roster = self._class_roster(class_id)
        games = {}

        def game_entry(game_id):
            game_id = str(game_id)
            entry = games.get(game_id)
            if entry is None:
                title, subject = _game_report_label(game_id)
                if title == game_id and game_id not in BUILTIN_GAMES:
                    # An installed game: its own name, not the install id.
                    module = self.db.collection("gameModules").document(game_id).get()
                    name = (module.to_dict() or {}).get("name") if module.exists else None
                    if isinstance(name, str) and name.strip():
                        title = name.strip()[:100]
                entry = {
                    "game_id": game_id,
                    "title": title,
                    "subject": subject,
                    "participation": None,
                    "content_results": None,
                    "server_checked_answers": None,
                    "sdk_results": None,
                    "activity": None,
                    "notes": [],
                }
                games[game_id] = entry
            return entry

        # 1. Participation / connection record (never a play or result claim).
        self._report_participation(class_id, roster, game_entry)

        # 2. Server-validated answers for the built-in static question mini-games.
        # Older/device-reported score events remain in the self-report section below.
        self._report_activity_logs(class_id, roster, game_entry)

        # 3. Server-graded question-game results, only from finished sessions.
        self._report_content_results(class_id, roster, game_entry)

        # 4. Classification, provenance notes, and stable ordering.
        self._report_classify(games)

        return {
            "class_id": class_id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "games": sorted(games.values(), key=lambda entry: (entry["title"], entry["game_id"])),
            "scope_note": (
                "게임별 기록 출처가 다릅니다. 문항 게임 결과는 서버가 채점한 값으로 완료·종료된 세션만 "
                "반영합니다. 분수 스피드·단어 매칭 미니게임은 학생 기기 제출값을 서버 정답표와 대조한 연습 답안으로 "
                "별도 기록하며 직접 풀이 여부를 보증하지 않습니다. 그 밖의 미니게임 점수와 활동 로그는 학생 기기 보고로 "
                "학습 성과가 아닙니다. 업로드한 게임을 선생님 문항 세트로 열면 짝 판정과 점수를 서버가 확인합니다. 게임 간 점수 "
                "합산·순위·등급은 만들지 않으며 점수·시간·반복 횟수만으로 학습 수준을 판단하지 않습니다. "
                "게임 성찰 과제는 문제·과제 기록에 게임 식별자가 없어 게임 기록에 연결하지 않았습니다."
            ),
        }

    def _report_participation(self, class_id, roster, game_entry):
        """Fill participation and SDK result sections from the class's game rooms."""
        rooms = self.db.collection("gameRooms").where("class_id", "==", class_id).stream()
        for snap in rooms:
            data = snap.to_dict() or {}
            game_id = data.get("game_id") or str(snap.id).split("__")[0]
            participants = data.get("participants") or {}
            rows = []
            for student_id, player in participants.items():
                if student_id not in roster:
                    continue
                player = player if isinstance(player, dict) else {}
                rows.append({
                    "student_id": student_id,
                    "name": roster[student_id],
                    "joined_at": _report_iso(player.get("joined_at")),
                    "last_seen_at": _report_iso(player.get("last_seen_at")),
                })
            rows.sort(key=lambda row: (row["name"], row["student_id"]))
            # A room document alone is not evidence: when no active student of the
            # selected class joined it, the room must not create a report row. If
            # the same game has other real records (activity log or finished
            # question results), those sections still create and populate the row.
            if not rows:
                continue
            game_entry(game_id)["participation"] = {
                "source": "gameRooms",
                "room_status": data.get("status"),
                "joined_count": len(rows),
                "students": rows,
            }
            # Results an SDK game stored for the room's last run (sdk-result). With a teacher content set
            # the server checked every pair and computed them; otherwise they are the device's report.
            sdk_rows = []
            for student_id, player in participants.items():
                result = (player or {}).get("sdk_result") if isinstance(player, dict) else None
                if student_id not in roster or not isinstance(result, dict) or result.get("run_id") != data.get("run_id"):
                    continue
                check = result.get("content_check") if isinstance(result.get("content_check"), dict) else {}
                sdk_rows.append({
                    "student_id": student_id, "name": roster[student_id],
                    "score": result.get("score"), "max_score": result.get("max_score"),
                    "correct": result.get("correct"), "total": result.get("total"),
                    "mistakes": check.get("mistakes") if check else None,
                    "at": _report_iso(result.get("at")),
                })
            if sdk_rows:
                sdk_rows.sort(key=lambda row: (row["name"], row["student_id"]))
                game_entry(game_id)["sdk_results"] = {
                    "source": "gameRooms.sdk_result",
                    "server_checked": bool(data.get("content_set_id")),
                    "content_set_title": str(data.get("content_set_title") or "")[:100],
                    "room_status": data.get("status"),
                    "student_count": len(sdk_rows),
                    "students": sdk_rows,
                }

    def _report_activity_logs(self, class_id, roster, game_entry):
        """Fill activity and server-checked mini-game answer sections from activity logs."""
        verified_minigame = {}
        activity = {}
        logs = self.db.collection("gameActivityLogs").where("class_id", "==", class_id).stream()
        for snap in logs:
            data = snap.to_dict() or {}
            game_id = data.get("game_id")
            student_id = data.get("student_id")
            if not isinstance(game_id, str) or not game_id or student_id not in roster:
                continue
            created = data.get("created_at")
            event_type = data.get("event_type")
            is_verified_minigame_answer = (
                game_id in {"fraction_blitz", "word_match"}
                and event_type == "minigame_answer"
                and data.get("verification_contract") == "mini-answer-v1"
                and data.get("score_source") == "server_answer_validation"
                and data.get("official_grade") is False
                and type(data.get("question_id")) is int
                and type(data.get("answer_correct")) is bool
            )
            if is_verified_minigame_answer:
                record = verified_minigame.setdefault(game_id, {
                    "answer_count": 0, "correct_count": 0,
                    "latest_answer_at": None, "students": {},
                })
                record["answer_count"] += 1
                record["correct_count"] += int(data["answer_correct"])
                if _report_later(record["latest_answer_at"], created):
                    record["latest_answer_at"] = _report_iso(created)
                student = record["students"].setdefault(student_id, {
                    "student_id": student_id, "name": roster[student_id],
                    "answer_count": 0, "correct_count": 0, "latest_answer_at": None,
                })
                student["answer_count"] += 1
                student["correct_count"] += int(data["answer_correct"])
                if _report_later(student["latest_answer_at"], created):
                    student["latest_answer_at"] = _report_iso(created)
                continue
            record = activity.setdefault(game_id, {
                "event_count": 0, "latest_event_at": None, "latest_event_type": None, "students": {},
            })
            record["event_count"] += 1
            if _report_later(record["latest_event_at"], created):
                record["latest_event_at"] = _report_iso(created)
                record["latest_event_type"] = event_type
            student = record["students"].setdefault(student_id, {
                "student_id": student_id, "name": roster[student_id],
                "event_count": 0, "latest_event_at": None, "latest_event_type": None,
            })
            student["event_count"] += 1
            if _report_later(student["latest_event_at"], created):
                student["latest_event_at"] = _report_iso(created)
                student["latest_event_type"] = event_type
        for game_id, record in activity.items():
            record["students"] = sorted(
                record["students"].values(), key=lambda row: (row["name"], row["student_id"]))
            game_entry(game_id)["activity"] = {
                "verified": False,
                "source": "gameActivityLogs",
                "event_count": record["event_count"],
                "student_count": len(record["students"]),
                "latest_event_at": record["latest_event_at"],
                "latest_event_type": record["latest_event_type"],
                "students": record["students"],
            }
        for game_id, record in verified_minigame.items():
            record["students"] = sorted(
                record["students"].values(), key=lambda row: (row["name"], row["student_id"]))
            game_entry(game_id)["server_checked_answers"] = {
                "server_checked": True,
                "source": "gameActivityLogs:mini-answer-v1",
                "answer_count": record["answer_count"],
                "correct_count": record["correct_count"],
                "latest_answer_at": record["latest_answer_at"],
                "student_count": len(record["students"]),
                "students": record["students"],
            }

    def _report_content_results(self, class_id, roster, game_entry):
        """Fill server-graded question-game results from finished content sessions."""
        sessions = {}
        session_docs = self.db.collection("gameContentSessions").where("class_id", "==", class_id).stream()
        for snap in session_docs:
            data = snap.to_dict() or {}
            if data.get("status") not in VERIFIED_CONTENT_SESSION_STATUSES:
                continue
            sessions[str(snap.id)] = data

        if sessions:
            progress_by_game = {}
            for game_id in {s.get("game_id") for s in sessions.values()
                            if isinstance(s.get("game_id"), str) and s.get("game_id")}:
                progress_by_game[game_id] = {}

            progress_docs = self.db.collection("gameContentProgress").where("class_id", "==", class_id).stream()
            for snap in progress_docs:
                data = snap.to_dict() or {}
                session = sessions.get(str(data.get("session_id")))
                student_id = data.get("student_id")
                if session is None or student_id not in roster:
                    continue
                game_id = data.get("game_id") or session.get("game_id")
                if not isinstance(game_id, str) or not game_id:
                    continue
                student = progress_by_game.setdefault(game_id, {}).setdefault(student_id, {
                    "problems_attempted": 0, "problems_solved": 0,
                    "score_total": 0, "max_score_total": 0, "attempt_count": 0,
                    "latest_result_at": None,
                })
                student["problems_attempted"] += 1
                student["problems_solved"] += int(data.get("solved") is True)
                student["score_total"] += int(data.get("score") or 0)
                student["max_score_total"] += int(data.get("max_score") or 0)
                student["attempt_count"] += int(data.get("attempts") or 0)
                if _report_later(student["latest_result_at"], data.get("updated_at")):
                    student["latest_result_at"] = _report_iso(data.get("updated_at"))

            attempts_by_game = {}
            attempt_docs = self.db.collection("gameContentAttempts").where("class_id", "==", class_id).stream()
            for snap in attempt_docs:
                data = snap.to_dict() or {}
                session = sessions.get(str(data.get("session_id")))
                student_id = data.get("student_id")
                if session is None or student_id not in roster:
                    continue
                game_id = data.get("game_id") or session.get("game_id")
                if not isinstance(game_id, str) or not game_id:
                    continue
                student = attempts_by_game.setdefault(game_id, {}).setdefault(student_id, {
                    "attempt_records": 0,
                    "first_attempt_at": None, "first_attempt_correct": None,
                    "latest_attempt_at": None, "latest_attempt_correct": None,
                })
                created = data.get("created_at")
                student["attempt_records"] += 1
                if _report_earlier(student["first_attempt_at"], created):
                    student["first_attempt_at"] = _report_iso(created)
                    student["first_attempt_correct"] = data.get("is_correct") is True
                if _report_later(student["latest_attempt_at"], created):
                    student["latest_attempt_at"] = _report_iso(created)
                    student["latest_attempt_correct"] = data.get("is_correct") is True

            for game_id, students in progress_by_game.items():
                game_sessions = [s for s in sessions.values() if s.get("game_id") == game_id]
                latest_session = None
                for session in game_sessions:
                    if latest_session is None or _report_later(latest_session.get("created_at"), session.get("created_at")):
                        latest_session = session
                attempt_students = attempts_by_game.get(game_id, {})
                rows = []
                for student_id, student in students.items():
                    attempt = attempt_students.get(student_id, {})
                    student.update({
                        "student_id": student_id,
                        "name": roster[student_id],
                        "first_attempt_at": attempt.get("first_attempt_at"),
                        "first_attempt_correct": attempt.get("first_attempt_correct"),
                        "latest_attempt_at": attempt.get("latest_attempt_at"),
                        "latest_attempt_correct": attempt.get("latest_attempt_correct"),
                    })
                    rows.append(student)
                rows.sort(key=lambda row: (row["name"], row["student_id"]))
                latest_result_at = None
                for row in rows:
                    if _report_later(latest_result_at, row.get("latest_result_at")):
                        latest_result_at = row.get("latest_result_at")
                game_entry(game_id)["content_results"] = {
                    "verified": True,
                    "source": "gameContentProgress",
                    "session_count": len(game_sessions),
                    "latest_session_id": str(latest_session.get("id")) if latest_session else None,
                    "latest_result_at": latest_result_at,
                    "student_count": len(rows),
                    "students": rows,
                }

    def _report_classify(self, games):
        """Set sources, record kind and provenance notes on each collected game entry."""
        for entry in games.values():
            sources = []
            if entry["content_results"]:
                sources.append("content_results")
            if entry["server_checked_answers"]:
                sources.append("server_checked_answers")
            if entry["sdk_results"]:
                sources.append("sdk_results")
            if entry["activity"]:
                sources.append("activity_log")
            if entry["participation"] and entry["participation"]["joined_count"] > 0:
                sources.append("participation")
            entry["sources"] = sources

            if entry["content_results"]:
                entry["record_kind"] = "verified_results"
            elif entry["sdk_results"] and entry["sdk_results"]["server_checked"]:
                entry["record_kind"] = "sdk_server_checked"
            elif entry["server_checked_answers"]:
                entry["record_kind"] = "server_checked_answers"
            else:
                entry["record_kind"] = "activity_log" if entry["activity"] else (
                    "sdk_device_report" if entry["sdk_results"] else ("participation" if sources else "no_records"))
            if entry["content_results"]:
                entry["notes"].append(
                    "서버가 채점한 문항 게임 결과입니다. 완료·종료된 세션만 포함하며 "
                    "공식 성적이나 학급 경제 점수와 연결되지 않습니다.")
                students = entry["content_results"]["students"]
                if students and not any(row.get("first_attempt_at") for row in students):
                    entry["notes"].append(
                        "이 게임은 누적 시도 수만 남아 있어 최초 시도 결과를 표시하지 않습니다.")
            if entry["server_checked_answers"]:
                entry["notes"].append(
                    "학생 기기에서 보낸 답안을 서버 정답표와 대조한 연습 기록입니다. 실제로 직접 풀이했는지는 확인할 수 없으며 공식 성적이나 학습 수준 판정이 아닙니다.")

            if entry["activity"]:
                entry["notes"].append(
                    "학생이 기기에서 직접 보고한 활동 기록입니다. 서버가 정답이나 학습 성과를 검증하지 않았습니다.")
            if entry["sdk_results"]:
                sdk = entry["sdk_results"]
                entry["notes"].append(
                    (f"선생님 문항 세트 「{sdk['content_set_title']}」로 연 방의 결과입니다. " if sdk["content_set_title"] else
                     "선생님 문항 세트로 연 방의 결과입니다. ")
                    + "짝 판정과 점수는 서버가 확인했습니다. 공식 성적이 아닙니다."
                    if sdk["server_checked"] else
                    "게임이 학생 기기에서 보고한 점수입니다. 서버가 정답을 확인하지 않았으며 공식 성적이 아닙니다.")
            if entry["participation"] and not entry["content_results"] and not entry["activity"] and not entry["sdk_results"]:
                entry["notes"].append("게임 방 참여(연결) 기록만 있고 학습 결과 자료는 없습니다.")
