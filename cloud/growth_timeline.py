"""Growth Evidence Timeline service.

Consolidates evidence from evaluations, observations, inquiry activities,
game events, and general tasks into a unified, privacy-respecting timeline.
"""
from typing import Any, Dict, List, Optional

from .identity import IdentityError, grant_is_active
from .learning_common import iso as _iso, safe_id as _safe_id
from . import core_store

KNOWN_GAMES = {
    "question-quiz": ("공통 문항 퀴즈", "학습활동"),
    "class-goal": ("학급 공동 목표", "학습활동"),
    "fraction_blitz": ("⚡ 분수 연산 스피드 챌린지", "수학"),
    "word_match": ("🧩 교과 핵심 어휘 매칭", "국어"),
    "alley8": ("🏮 8번 골목 (우리 동네 안심 귀갓길)", "사회"),
    "donut": ("🍩 스마트 도넛 카운티", "과학"),
    "pico": ("🐾 에듀 파크", "과학"),
}


class GrowthTimelineService:
    """Service providing unified student growth evidence timeline across domains."""

    def __init__(self, identity_service, assessment_data_service=None, classroom_data_service=None):
        self.identity = identity_service
        self.assessment = assessment_data_service
        self.classroom = classroom_data_service
        self.db = identity_service.db

    def _teacher_uid(self, actor: Dict[str, Any]) -> str:
        uid = actor.get("uid") or actor.get("id")
        if not uid:
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        return uid

    def _collect_essay_assessment_items(self, items, class_id, student_id, role, allowed_subjects):
        """Source adapter A: essay answer versions with confirmed/public grading."""
        asgn_stream = self.db.collection("assignments").where("class_id", "==", class_id).stream()
        for asgn_snap in asgn_stream:
            asgn = asgn_snap.to_dict() or {}
            prob = asgn.get("snapshot") or {}
            subj = prob.get("subject", "공통")

            if allowed_subjects and subj not in allowed_subjects:
                continue
            if role == "student" and asgn.get("migration_job_id") and not asgn.get("migration_reviewed"):
                continue
            if role == "student" and asgn.get("status") != "published":
                continue

            aid = asgn_snap.id
            ans_ref = self.db.collection("answers").document(f"{aid}__{student_id}")
            ans_snap = ans_ref.get()
            if not ans_snap.exists:
                continue
            ans = ans_snap.to_dict() or {}
            ans_id = ans.get("id") or ans_snap.id

            v_snaps = list(self.db.collection("answerVersions").where("answer_id", "==", ans_id).stream())
            for v_snap in v_snaps:
                v = v_snap.to_dict() or {}
                vid = v_snap.id
                ver_num = v.get("version", 1)

                g_snaps = list(self.db.collection("gradingResults").where("answer_version_id", "==", vid).stream())
                g_snaps.sort(key=lambda x: (str((x.to_dict() or {}).get("created_at") or ""), str((x.to_dict() or {}).get("updated_at") or ""), x.id), reverse=True)
                latest_g = g_snaps[0].to_dict() if g_snaps else None
                is_pub = bool(latest_g and latest_g.get("confirmed") is True and latest_g.get("public") is True)

                if role == "student":
                    if is_pub:
                        eval_disp = {
                            "status": "published",
                            "score": latest_g.get("total_score"),
                            "level": latest_g.get("level") or ("잘함" if latest_g.get("total_score", 0) >= 4 else "보통"),
                            "feedback": latest_g.get("feedback", ""),
                        }
                        ver_stat = "verified"
                    else:
                        eval_disp = {"status": "미평가", "score": None, "level": "미평가", "feedback": ""}
                        ver_stat = "unconfirmed"
                else:
                    ver_stat = "verified" if (latest_g and latest_g.get("confirmed") is True) else "unconfirmed"
                    eval_disp = {
                        "status": "published" if is_pub else ("confirmed" if (latest_g and latest_g.get("confirmed")) else ("unconfirmed" if latest_g else "미평가")),
                        "score": latest_g.get("total_score") if latest_g else None,
                        "level": latest_g.get("level") if latest_g else None,
                        "feedback": latest_g.get("feedback", "") if latest_g else "",
                    }

                occ = _iso(v.get("saved_at") or v.get("created_at") or asgn.get("created_at"))
                body_excerpt = (v.get("body") or "")[:150]
                items.append({
                    "id": f"essay_answer__{vid}__{ver_num}",
                    "source_type": "essay_answer",
                    "source_id": vid,
                    "version": ver_num,
                    "class_id": class_id,
                    "student_id": student_id,
                    "occurred_at": occ,
                    "title": f"{prob.get('title', '서술형 과제')} (답안 버전 {ver_num})",
                    "subject": subj,
                    "summary": body_excerpt,
                    "visibility": "public",
                    "evidence_type": "individual_work",
                    "verification_status": ver_stat,
                    "origin_path": f"/api/essay/revision-history?assignment_id={aid}&student_id={student_id}",
                    "details": {
                        "assignment_id": aid,
                        "assignment_title": prob.get("title", ""),
                        "evaluation": eval_disp,
                        "body_length": len(v.get("body") or ""),
                    },
                })

    def _collect_teacher_observation_items(self, items, class_id, student_id, role):
        """Source adapter B: teacher observations."""
        obs_snaps = self.db.collection("observations").where("class_id", "==", class_id).where("student_id", "==", student_id).stream()
        for obs_snap in obs_snaps:
            obs = obs_snap.to_dict() or {}
            is_pub = (obs.get("is_public") == 1 or obs.get("is_public") is True)
            if role == "student" and not is_pub:
                continue

            occ = _iso(obs.get("observed_at") or obs.get("created_at"))
            items.append({
                "id": f"observation__{obs_snap.id}__1",
                "source_type": "observation",
                "source_id": obs_snap.id,
                "version": 1,
                "class_id": class_id,
                "student_id": student_id,
                "occurred_at": occ,
                "title": "교사 관찰 기록",
                "subject": "공통",
                "summary": obs.get("note_text", ""),
                "visibility": "public" if is_pub else "teacher_only",
                "evidence_type": "teacher_observation",
                "verification_status": "verified",
                "origin_path": f"/api/essay/observations?class_id={class_id}&student_id={student_id}",
                "details": {
                    "standard_id": obs.get("standard_id"),
                    "is_public": is_pub,
                    "teacher_id": obs.get("teacher_id"),
                },
            })

    def _collect_inquiry_reflection_items(self, items, class_id, student_id, allowed_subjects):
        """Source adapter C: individual inquiry exit tickets / reflections."""
        ticket_snaps = self.db.collection("inquiryExitTickets").where("student_id", "==", student_id).stream()
        for t_snap in ticket_snaps:
            t = t_snap.to_dict() or {}
            act_id = t.get("activity_id")
            if not act_id:
                continue
            act_snap = self.db.collection("inquiryActivities").document(act_id).get()
            if not act_snap.exists:
                continue
            act = act_snap.to_dict() or {}
            if act.get("class_id") != class_id:
                continue
            act_subj = act.get("subject", "과학")
            if allowed_subjects and act_subj not in allowed_subjects:
                continue

            summary_parts = []
            if t.get("my_contribution"):
                summary_parts.append(f"기여: {t.get('my_contribution')}")
            if t.get("learned_new"):
                summary_parts.append(f"배움: {t.get('learned_new')}")
            if t.get("remaining_questions"):
                summary_parts.append(f"질문: {t.get('remaining_questions')}")
            summary = " / ".join(summary_parts) if summary_parts else "탐구 개인 성찰 제출 완료"

            occ = _iso(t.get("submitted_at") or act.get("created_at"))
            items.append({
                "id": f"inquiry_reflection__{t_snap.id}__1",
                "source_type": "inquiry_reflection",
                "source_id": t_snap.id,
                "version": 1,
                "class_id": class_id,
                "student_id": student_id,
                "occurred_at": occ,
                "title": f"탐구 개인 성찰 — {act.get('title', '함께 탐구실')}",
                "subject": act_subj,
                "summary": summary[:200],
                "visibility": "public",
                "evidence_type": "individual_work",
                "verification_status": "completed",
                "origin_path": f"/api/inquiry/activity?id={act_id}",
                "details": {
                    "activity_id": act_id,
                    "activity_title": act.get("title", ""),
                    "group_id": t.get("group_id"),
                    "my_contribution": t.get("my_contribution", ""),
                    "learned_new": t.get("learned_new", ""),
                    "remaining_questions": t.get("remaining_questions", ""),
                },
            })

    def _collect_inquiry_product_items(self, items, class_id, student_id, allowed_subjects):
        """Source adapter D: inquiry team deliverables / products."""
        gm_snaps = self.db.collection("inquiryGroupMembers").where("student_id", "==", student_id).stream()
        seen_file_ids = set()
        for gm_snap in gm_snaps:
            gm = gm_snap.to_dict() or {}
            act_id = gm.get("activity_id")
            gids = {gm.get("group_id"), gm.get("home_group_id"), gm.get("expert_group_id")} - {None}
            if not act_id or not gids:
                continue

            act_snap = self.db.collection("inquiryActivities").document(act_id).get()
            if not act_snap.exists:
                continue
            act = act_snap.to_dict() or {}
            if act.get("class_id") != class_id:
                continue
            act_subj = act.get("subject", "과학")
            if allowed_subjects and act_subj not in allowed_subjects:
                continue

            for group_id in gids:
                g_snap = self.db.collection("inquiryGroups").document(group_id).get()
                g_name = (g_snap.to_dict() or {}).get("name", "모둠") if g_snap.exists else "모둠"

                f_snaps = self.db.collection("inquiryFiles").where("activity_id", "==", act_id).where("group_id", "==", group_id).stream()
                for f_snap in f_snaps:
                    f = f_snap.to_dict() or {}
                    if f.get("status") != "active":
                        continue
                    fid = f_snap.id
                    if fid in seen_file_ids:
                        continue
                    seen_file_ids.add(fid)
                    occ = _iso(f.get("uploaded_at") or f.get("created_at"))
                    uploader_name = f.get("uploader_name") or f.get("uploader_id", "모둠원")
                    file_name = f.get("file_name", "산출물")
                    file_type = (f.get("file_type") or "").upper()
                    file_size = f.get("file_size", 0)

                    summary = f"모둠 공동 제출 산출물 ({file_type}, {file_size:,} bytes) · 업로더: {uploader_name}"
                    items.append({
                        "id": f"inquiry_product__{fid}__1",
                        "source_type": "inquiry_product",
                        "source_id": fid,
                        "version": 1,
                        "class_id": class_id,
                        "student_id": student_id,
                        "occurred_at": occ,
                        "title": f"[모둠 산출물] {file_name} ({g_name})",
                        "subject": act_subj,
                        "summary": summary,
                        "visibility": "public",
                        "evidence_type": "team_product",
                        "verification_status": "completed",
                        "origin_path": f"/api/inquiry/file-download?file_id={fid}",
                        "details": {
                            "activity_id": act_id,
                            "activity_title": act.get("title", ""),
                            "group_id": group_id,
                            "group_name": g_name,
                            "file_id": fid,
                            "file_name": file_name,
                            "file_type": f.get("file_type", ""),
                            "file_size": file_size,
                            "uploader_id": f.get("uploader_id"),
                            "uploader_name": uploader_name,
                        },
                    })

    def _collect_jigsaw_summary_items(self, items, class_id, student_id, allowed_subjects):
        """Source adapter D-2: jigsaw personal subtopic summaries."""
        sum_snaps = self.db.collection("inquiryPersonalSummaries").where("student_id", "==", student_id).stream()
        for sum_snap in sum_snaps:
            s_data = sum_snap.to_dict() or {}
            act_id = s_data.get("activity_id")
            if not act_id:
                continue
            act_snap = self.db.collection("inquiryActivities").document(act_id).get()
            if not act_snap.exists:
                continue
            act = act_snap.to_dict() or {}
            if act.get("class_id") != class_id:
                continue
            act_subj = act.get("subject", "과학")
            if allowed_subjects and act_subj not in allowed_subjects:
                continue

            j_topics = (act.get("jigsaw_config") or {}).get("topics", [])
            subtopic_title = "소주제"
            for t in j_topics:
                if t.get("id") == s_data.get("topic_id"):
                    subtopic_title = t.get("title") or "소주제"
                    break

            summary_text = s_data.get("summary_text") or ""
            occ = _iso(s_data.get("updated_at") or s_data.get("created_at"))
            items.append({
                "id": f"inquiry_personal_summary__{sum_snap.id}__1",
                "source_type": "inquiry_personal_summary",
                "source_id": sum_snap.id,
                "version": 1,
                "class_id": class_id,
                "student_id": student_id,
                "occurred_at": occ,
                "title": f"직소 전문가 소주제 정리 — {subtopic_title}",
                "subject": act_subj,
                "summary": summary_text[:200] if summary_text else "전문가 소주제 요약 완료",
                "visibility": "public",
                "evidence_type": "individual_work",
                "verification_status": "completed",
                "origin_path": f"/api/inquiry/activity?id={act_id}",
                "details": {
                    "activity_id": act_id,
                    "activity_title": act.get("title", ""),
                    "topic_id": s_data.get("topic_id"),
                    "topic_title": subtopic_title,
                    "summary_text": summary_text,
                    "key_points": s_data.get("key_points", []),
                },
            })

    def _collect_game_activity_items(self, items, class_id, student_id, role, allowed_subjects):
        """Source adapter E: self-reported game logs and verified question-game evidence."""
        game_snaps = self.db.collection("gameActivityLogs").where("class_id", "==", class_id).where("student_id", "==", student_id).stream()
        for g_snap in game_snaps:
            g = g_snap.to_dict() or {}
            gid = g_snap.id
            game_id = g.get("game_id", "")
            game_meta = KNOWN_GAMES.get(game_id, (game_id, "학습활동"))
            game_title, game_subj = game_meta
            if allowed_subjects and game_subj not in allowed_subjects:
                continue

            event_type = g.get("event_type", "play")
            try:
                seq = int(g.get("sequence", 0))
            except (ValueError, TypeError, OverflowError):
                continue
            details = g.get("details") or {}
            score = details.get("score")
            level = details.get("level")

            score_str = f" · 점수: {score}" if score is not None else ""
            lvl_str = f" · 단계: {level}" if level is not None else ""
            summary = f"게임 진행 기록: {event_type}{score_str}{lvl_str} (학생 자기보고 활동)"
            occ = _iso(g.get("created_at"))

            items.append({
                "id": f"game_event__{gid}__{seq}",
                "source_type": "game_event",
                "source_id": gid,
                "version": seq,
                "class_id": class_id,
                "student_id": student_id,
                "occurred_at": occ,
                "title": f"[자기 보고] 게임 활동 — {game_title} ({event_type})",
                "subject": game_subj,
                "summary": summary,
                "visibility": "public",
                "evidence_type": "self_report",
                "verification_status": "unconfirmed",
                "origin_path": None,
                "details": {
                    "game_id": game_id,
                    "game_title": game_title,
                    "event_type": event_type,
                    "score": score,
                    "level": level,
                    "sequence": seq,
                },
            })

        # Verified question-game evidence is distinct from the legacy
        # self-reported game event ledger and is exposed only after closure.
        for progress_snap in self.db.collection("gameContentProgress").where("class_id", "==", class_id).where("student_id", "==", student_id).stream():
            progress = progress_snap.to_dict() or {}
            session_id = progress.get("session_id")
            if not session_id:
                continue
            session_snap = self.db.collection("gameContentSessions").document(session_id).get()
            session = session_snap.to_dict() if session_snap.exists else None
            if not session or session.get("status") not in {"completed", "stopped", "ended"}:
                continue
            set_snap = self.db.collection("gameContentSets").document(session.get("set_id", "")).get()
            content_set = set_snap.to_dict() if set_snap.exists else None
            if not content_set or content_set.get("class_id") != class_id:
                continue
            item = next((row for row in content_set.get("items", [])
                         if row.get("source_problem_id") == progress.get("problem_id")), {})
            subject = progress.get("subject") or item.get("subject") or "학습활동"
            if allowed_subjects and subject not in allowed_subjects:
                continue
            game_id = session.get("game_id", "question-quiz")
            game_title = KNOWN_GAMES.get(game_id, ("문항 게임", "학습활동"))[0]
            if session.get("mode") == "class_goal":
                game_title = KNOWN_GAMES["class-goal"][0]
            solved = progress.get("solved") is True
            try:
                score = int(progress.get("score", 0))
                max_score = int(progress.get("max_score", 0))
                attempts = int(progress.get("attempts", 0))
            except (ValueError, TypeError, OverflowError):
                continue
            title = item.get("title") or "문항"
            items.append({
                "id": f"game_content__{progress_snap.id}",
                "source_type": "verified_game_content",
                "source_id": progress_snap.id,
                "version": attempts,
                "class_id": class_id,
                "student_id": student_id,
                "occurred_at": _iso(progress.get("updated_at")),
                "title": f"{game_title} — {title}",
                "subject": subject,
                "summary": f"서버 확인 학습 결과: {'해결' if solved else '미해결'} · {score}/{max_score}점 (공식 성적 아님)",
                "visibility": "public",
                "evidence_type": "individual_work",
                "verification_status": "verified",
                "origin_path": f"/api/games/content-session?class_id={class_id}&game_id={game_id}" if role == "teacher" else None,
                "details": {
                    "session_id": session_id, "set_id": session.get("set_id"),
                    "mode": session.get("mode"), "game_id": game_id,
                    "question_id": progress.get("problem_id"), "question_title": title,
                    "solved": solved, "score": score, "max_score": max_score,
                    "attempts": attempts, "official_grade": False,
                },
            })

    def _collect_general_task_items(self, items, class_id, student_id, role, allowed_subjects):
        """Source adapter F: general tasks."""
        rec_snaps = self.db.collection("generalTaskRecords").where("class_id", "==", class_id).where("student_id", "==", student_id).stream()
        for rec_snap in rec_snaps:
            rec = rec_snap.to_dict() or {}
            task_id = rec.get("task_id")
            if not task_id:
                continue
            t_snap = self.db.collection("generalTasks").document(task_id).get()
            if not t_snap.exists:
                continue
            t = t_snap.to_dict() or {}
            if t.get("status") != "published":
                continue

            task_subj = t.get("subject", "일반")
            if allowed_subjects and task_subj not in allowed_subjects:
                continue

            stat = rec.get("status", "assigned")
            stat_kr = {
                "assigned": "배정됨",
                "completed": "학생 제출 완료",
                "verified": "교사 확인 완료",
                "needs_revision": "보완 요청",
                "exempted": "면제 처리됨",
            }.get(stat, stat)

            occ = _iso(rec.get("verified_at") or rec.get("completed_at") or rec.get("updated_at") or rec.get("created_at") or t.get("created_at"))
            summary = f"과제 상태: {stat_kr}"
            if rec.get("revision_note"):
                summary += f" · 보완 요청: {rec.get('revision_note')}"
            if rec.get("exemption_reason"):
                summary += f" · 면제 사유: {rec.get('exemption_reason')}"

            rev = rec.get("revision", 1)
            task_origin = (
                f"/api/essay/general-task-records?task_id={task_id}"
                if role == "teacher"
                else f"/api/essay/general-tasks?class_id={class_id}"
            )
            items.append({
                "id": f"general_task__{rec_snap.id}__{rev}",
                "source_type": "general_task",
                "source_id": rec_snap.id,
                "version": rev,
                "class_id": class_id,
                "student_id": student_id,
                "occurred_at": occ,
                "title": f"일반 과제 — {t.get('title', '과제')}",
                "subject": task_subj,
                "summary": summary[:200],
                "visibility": "public",
                "evidence_type": "individual_work",
                "verification_status": stat,
                "origin_path": task_origin,
                "details": {
                    "task_id": task_id,
                    "task_title": t.get("title", ""),
                    "status": stat,
                    "due_at": _iso(t.get("due_at")),
                    "revision": rev,
                    "revision_note": rec.get("revision_note", ""),
                    "exemption_reason": rec.get("exemption_reason", ""),
                },
            })

    def _dedupe_items(self, items):
        """Step 4: de-duplicate by composite id, keeping the first occurrence."""
        deduped: Dict[str, Dict[str, Any]] = {}
        for it in items:
            if it["id"] not in deduped:
                deduped[it["id"]] = it
        return list(deduped.values())

    def _filter_items(self, items, filters):
        """Step 5: apply subject/source/evidence/date filters."""
        if filters:
            subj_filter = filters.get("subject")
            if subj_filter:
                s_clean = str(subj_filter).strip()
                items = [x for x in items if s_clean == x.get("subject") or s_clean in str(x.get("subject", ""))]
            st_filter = filters.get("source_type")
            if st_filter:
                items = [x for x in items if x.get("source_type") == st_filter]
            et_filter = filters.get("evidence_type")
            if et_filter:
                items = [x for x in items if x.get("evidence_type") == et_filter]
            d_from = filters.get("date_from")
            if d_from:
                items = [x for x in items if str(x.get("occurred_at") or "") >= str(d_from)]
            d_to = filters.get("date_to")
            if d_to:
                d_to_str = str(d_to)
                if len(d_to_str) == 10:
                    d_to_str += "T23:59:59Z"
                items = [x for x in items if str(x.get("occurred_at") or "") <= d_to_str]
        return items

    def _sort_items(self, items):
        """Step 6: stable multi-key sort (occurred_at DESC, source_type, id), in place."""
        def _sort_key(it):
            return (
                str(it.get("occurred_at") or ""),
                str(it.get("source_type") or ""),
                str(it.get("id") or ""),
            )

        items.sort(key=_sort_key, reverse=True)

    def _paginate_items(self, items, filters):
        """Step 7: clamp page/limit and slice. Returns (total_items, page, limit, total_pages, paginated_items)."""
        total_items = len(items)
        try:
            page = int(filters.get("page", 1))
        except (ValueError, TypeError):
            page = 1
        if page < 1:
            page = 1

        try:
            limit = int(filters.get("limit", 20))
        except (ValueError, TypeError):
            limit = 20
        if limit < 1:
            limit = 20
        if limit > 100:
            limit = 100

        total_pages = (total_items + limit - 1) // limit if total_items > 0 else 1
        offset = (page - 1) * limit
        paginated_items = items[offset : offset + limit]
        return total_items, page, limit, total_pages, paginated_items

    def _summarize_items(self, items):
        """Step 8: count items by source_type and evidence_type."""
        by_source: Dict[str, int] = {}
        by_evidence: Dict[str, int] = {}
        for it in items:
            st = it.get("source_type", "unknown")
            et = it.get("evidence_type", "unknown")
            by_source[st] = by_source.get(st, 0) + 1
            by_evidence[et] = by_evidence.get(et, 0) + 1
        return by_source, by_evidence

    def get_growth_timeline(
        self,
        actor: Dict[str, Any],
        class_id: str,
        student_id: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Aggregate cross-domain student growth evidence into a unified timeline."""
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")

        role = actor.get("role")
        actor_id = actor["id"]
        class_id = _safe_id(class_id, "학급 ID")
        filters = filters or {}

        # 1. Access Authorization
        allowed_subjects: Optional[set] = None
        if role == "teacher":
            uid = self._teacher_uid(actor)
            room = self.identity.authorize_teacher_class(uid, class_id, action="read", roster=True)
            if not student_id:
                raise IdentityError("조회할 학생 ID가 필요합니다.", 400, "STUDENT_ID_REQUIRED")

            # Check co-teacher subject restriction
            if room.get("owner_id") != actor_id:
                grant_ref = self.db.collection("classTeacherGrants").document(f"{class_id}__{actor_id}")
                grant_snap = grant_ref.get()
                if grant_snap.exists:
                    grant = grant_snap.to_dict() or {}
                    if not grant_is_active(grant):
                        raise IdentityError("이 학급 또는 작업의 권한이 없거나 종료되었습니다.", 403, "CLASS_ACCESS_DENIED")
                    subs = grant.get("subjects", [])
                    if isinstance(subs, list) and subs:
                        allowed_subjects = set(subs)

            if allowed_subjects and filters.get("subject"):
                req_sub = filters.get("subject")
                if req_sub not in allowed_subjects:
                    raise IdentityError("이 교과의 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")

        elif role == "student":
            if not student_id:
                student_id = actor_id
            elif student_id != actor_id:
                raise IdentityError("다른 학생의 타임라인은 조회할 수 없습니다.", 403, "ACCESS_DENIED")
            self.identity.authorize_student_class(student_id, class_id)
        else:
            raise IdentityError("접근 권한이 없습니다.", 403, "ACCESS_DENIED")

        student_id = _safe_id(student_id, "학생 ID")

        # 2. Student & Class Verification
        mem_ref = core_store.class_membership_doc(self.db, f"{class_id}__{student_id}")
        mem_snap = mem_ref.get()
        if not mem_snap.exists or (mem_snap.to_dict() or {}).get("active") is not True:
            raise IdentityError("해당 학급의 학생이 아닙니다.", 404, "NOT_FOUND")
        mem_data = mem_snap.to_dict() or {}
        stu_number = mem_data.get("number", "")

        stu_ref = self.db.collection("students").document(student_id)
        stu_snap = stu_ref.get()
        stu_name = (stu_snap.to_dict() or {}).get("name", "학생") if stu_snap.exists else "학생"

        items: List[Dict[str, Any]] = []

        # 3. Source Adapters (each appends to `items` in the original order)
        self._collect_essay_assessment_items(items, class_id, student_id, role, allowed_subjects)
        self._collect_teacher_observation_items(items, class_id, student_id, role)
        self._collect_inquiry_reflection_items(items, class_id, student_id, allowed_subjects)
        self._collect_inquiry_product_items(items, class_id, student_id, allowed_subjects)
        self._collect_jigsaw_summary_items(items, class_id, student_id, allowed_subjects)
        self._collect_game_activity_items(items, class_id, student_id, role, allowed_subjects)
        self._collect_general_task_items(items, class_id, student_id, role, allowed_subjects)

        # 4. De-duplication by Composite ID
        items = self._dedupe_items(items)

        # 5. Filtering
        items = self._filter_items(items, filters)

        # 6. Stable Multi-key Sort: occurred_at DESC, source_type ASC, id ASC
        self._sort_items(items)

        # 7. Pagination
        total_items, page, limit, total_pages, paginated_items = self._paginate_items(items, filters)

        # 8. Summary Statistics
        by_source, by_evidence = self._summarize_items(items)

        return {
            "student": {
                "student_id": student_id,
                "student_name": stu_name,
                "student_number": stu_number,
                "class_id": class_id,
            },
            "items": paginated_items,
            "pagination": {
                "page": page,
                "limit": limit,
                "total_items": total_items,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_prev": page > 1,
            },
            "filters": filters,
            "summary": {
                "total_count": total_items,
                "by_source_type": by_source,
                "by_evidence_type": by_evidence,
            },
        }
