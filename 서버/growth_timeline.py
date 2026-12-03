"""Local SQLite implementation of Growth Evidence Timeline.

Consolidates evidence from essay answers, observations, inquiry reflections,
team products, game activities, and general tasks into a unified, privacy-respecting timeline.
"""
import json
from typing import Any, Dict, List, Optional

KNOWN_GAMES = {
    "fraction_blitz": ("⚡ 분수 연산 스피드 챌린지", "수학"),
    "word_match": ("🧩 교과 핵심 어휘 매칭", "국어"),
    "alley8": ("🏮 8번 골목 (우리 동네 안심 귀갓길)", "사회"),
    "donut": ("🍩 스마트 도넛 카운티", "과학"),
    "pico": ("🐾 에듀 파크", "과학"),
}


def _inquiry_subject_sql(db):
    """SQL for an inquiry activity's subject; a database gets the column when the inquiry service first starts."""
    columns = {row[1] for row in db.execute("PRAGMA table_info(inquiry_activities)")}
    return "a.subject" if "subject" in columns else "'과학'"


def _dedupe_timeline_items(items):
    """id가 같은 항목은 처음 나온 것만 남긴다."""
    deduped: Dict[str, Dict[str, Any]] = {}
    for it in items:
        if it["id"] not in deduped:
            deduped[it["id"]] = it
    return list(deduped.values())


def _filter_timeline_items(items, filters):
    """filters(subject/source_type/evidence_type/date_from/date_to)를 순서대로 적용한다."""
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


def _timeline_sort_key(it):
    return (
        str(it.get("occurred_at") or ""),
        str(it.get("source_type") or ""),
        str(it.get("id") or ""),
    )


def _paginate_timeline_items(items, total_items, filters):
    """page/limit 인자를 검증하고 (page, limit, total_pages, 해당 페이지 항목)을 돌려준다."""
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
    return page, limit, total_pages, paginated_items


def _count_timeline_items(items):
    """source_type / evidence_type 별 개수를 센다."""
    by_source: Dict[str, int] = {}
    by_evidence: Dict[str, int] = {}
    for it in items:
        st = it.get("source_type", "unknown")
        et = it.get("evidence_type", "unknown")
        by_source[st] = by_source.get(st, 0) + 1
        by_evidence[et] = by_evidence.get(et, 0) + 1
    return by_source, by_evidence



class GrowthTimelineLocalMixin:
    """Local SQLite mixin providing unified student growth evidence timeline across domains."""

    def get_growth_timeline(
        self,
        actor: Any,
        class_id: str,
        student_id: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Aggregate cross-domain student growth evidence into a unified timeline on SQLite."""
        actor_id = actor["id"] if isinstance(actor, dict) else actor
        filters = filters or {}

        with self.read_connection() as db:
            user = db.execute("SELECT role FROM users WHERE id=?", (actor_id,)).fetchone()
            if not user:
                raise self.Error("로그인이 필요합니다.", 401)
            role = user["role"]

            allowed_subjects: Optional[set] = None

            # 1. Authorization
            if role == "teacher":
                self.class_access(db, actor_id, class_id, "read", roster=True)
                room = db.execute("SELECT teacher_id FROM classes WHERE id=?", (class_id,)).fetchone()
                if room and room["teacher_id"] != actor_id:
                    grant = db.execute(
                        "SELECT subjects FROM class_teacher_grants WHERE class_id=? AND teacher_id=? AND revoked=0",
                        (class_id, actor_id),
                    ).fetchone()
                    if grant and grant["subjects"]:
                        try:
                            subs = json.loads(grant["subjects"])
                            if isinstance(subs, list) and subs:
                                allowed_subjects = set(subs)
                        except Exception:
                            pass

                if allowed_subjects and filters.get("subject"):
                    req_sub = filters.get("subject")
                    if req_sub not in allowed_subjects:
                        raise self.Error("이 교과의 권한이 없습니다.", 403)

                if not student_id:
                    raise self.Error("조회할 학생 ID가 필요합니다.", 400)

            elif role == "student":
                if not student_id:
                    student_id = actor_id
                elif student_id != actor_id:
                    raise self.Error("다른 학생의 타임라인은 조회할 수 없습니다.", 403)

                mem = db.execute(
                    "SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                    (class_id, student_id),
                ).fetchone()
                if not mem:
                    raise self.Error("해당 학급의 학생이 아닙니다.", 403)
            else:
                raise self.Error("접근 권한이 없습니다.", 403)

            stu = db.execute(
                "SELECT u.id, u.display_name, m.number FROM users u JOIN class_members m ON m.student_id=u.id WHERE u.id=? AND m.class_id=?",
                (student_id, class_id),
            ).fetchone()
            if not stu:
                raise self.Error("해당 학급의 학생 정보를 찾을 수 없습니다.", 404)
            stu_name = stu["display_name"]
            stu_number = stu["number"]

            items: List[Dict[str, Any]] = []

            # 2. Source Adapters
            self._collect_essay_answer_items(items, db, class_id, student_id, role, allowed_subjects)
            self._collect_observation_items(items, db, class_id, student_id, role)
            self._collect_inquiry_reflection_items(items, db, class_id, student_id, allowed_subjects)
            self._collect_inquiry_product_items(items, db, class_id, student_id, allowed_subjects)
            self._collect_inquiry_personal_summary_items(items, db, class_id, student_id, allowed_subjects)
            self._collect_game_event_items(items, db, class_id, student_id, allowed_subjects)
            self._collect_verified_game_content_items(items, db, class_id, student_id, allowed_subjects)
            self._collect_general_task_items(items, db, class_id, student_id, role, allowed_subjects)

            # 3. De-duplication
            items = _dedupe_timeline_items(items)

            # 4. Filtering
            if filters:
                items = _filter_timeline_items(items, filters)

            # 5. Stable Multi-key Sort: occurred_at DESC, source_type ASC, id ASC
            items.sort(key=_timeline_sort_key, reverse=True)

            # 6. Pagination
            total_items = len(items)
            page, limit, total_pages, paginated_items = _paginate_timeline_items(items, total_items, filters)

            # 7. Summary Counts
            by_source, by_evidence = _count_timeline_items(items)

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

    def _collect_essay_answer_items(self, items, db, class_id, student_id, role, allowed_subjects):
        """서술형 답안 버전 기록을 items에 추가한다."""
        ans_rows = db.execute(
            """SELECT a.id as answer_id, asgn.id as assignment_id, asgn.status as asgn_status,
                          p.id as problem_id, p.title as problem_title, p.subject,
                          v.id as version_id, v.version, v.body, v.saved_at as created_at
                   FROM answers a
                   JOIN assignments asgn ON asgn.id=a.assignment_id
                   JOIN problems p ON p.id=asgn.problem_id
                   JOIN answer_versions v ON v.answer_id=a.id
                   WHERE asgn.class_id=? AND a.student_id=?
                   ORDER BY asgn.created_at, v.version""",
            (class_id, student_id),
        ).fetchall()

        for r in ans_rows:
            subj = r["subject"] or "공통"
            if allowed_subjects and subj not in allowed_subjects:
                continue
            if role == "student" and r["asgn_status"] != "published":
                continue

            vid = r["version_id"]
            ver_num = r["version"] or 1

            # Select newest grading revision only (ORDER BY rowid DESC LIMIT 1)
            grade = db.execute(
                "SELECT * FROM grading_results WHERE answer_version_id=? ORDER BY rowid DESC LIMIT 1",
                (vid,),
            ).fetchone()

            f = None
            if grade:
                f = db.execute(
                    "SELECT body, public FROM feedback WHERE grading_id=?",
                    (grade["id"],),
                ).fetchone()

            # Public only if grade is confirmed and feedback has public == 1
            is_pub = bool(grade and grade["confirmed"] and f and f["public"])

            if role == "student":
                if is_pub:
                    eval_disp = {
                        "status": "published",
                        "score": grade["total_score"],
                        "level": grade["level"] or ("잘함" if grade["total_score"] and grade["total_score"] >= 4 else "보통"),
                        "feedback": f["body"] or "",
                    }
                    ver_stat = "verified"
                else:
                    eval_disp = {"status": "미평가", "score": None, "level": "미평가", "feedback": ""}
                    ver_stat = "unconfirmed"
            else:
                ver_stat = "verified" if (grade and grade["confirmed"]) else "unconfirmed"
                eval_disp = {
                    "status": "published" if is_pub else ("confirmed" if (grade and grade["confirmed"]) else ("unconfirmed" if (grade and grade["total_score"] is not None) else "미평가")),
                    "score": grade["total_score"] if grade else None,
                    "level": grade["level"] if grade else None,
                    "feedback": (f["body"] or "") if f else "",
                }

            body_excerpt = (r["body"] or "")[:150]
            items.append({
                "id": f"essay_answer__{vid}__{ver_num}",
                "source_type": "essay_answer",
                "source_id": vid,
                "version": ver_num,
                "class_id": class_id,
                "student_id": student_id,
                "occurred_at": str(r["created_at"] or ""),
                "title": f"{r['problem_title'] or '서술형 과제'} (답안 버전 {ver_num})",
                "subject": subj,
                "summary": body_excerpt,
                "visibility": "public",
                "evidence_type": "individual_work",
                "verification_status": ver_stat,
                "origin_path": f"/api/essay/revision-history?assignment_id={r['assignment_id']}&student_id={student_id}",
                "details": {
                    "assignment_id": r["assignment_id"],
                    "assignment_title": r["problem_title"] or "",
                    "evaluation": eval_disp,
                    "body_length": len(r["body"] or ""),
                },
            })

    def _collect_observation_items(self, items, db, class_id, student_id, role):
        """교사 관찰 기록을 items에 추가한다."""
        obs_sql = "SELECT id, standard_id, note_text, is_public, observed_at, created_at, teacher_id FROM observations WHERE class_id=? AND student_id=?"
        obs_params = [class_id, student_id]
        if role == "student":
            obs_sql += " AND is_public=1"
        obs_rows = db.execute(obs_sql, obs_params).fetchall()

        for obs in obs_rows:
            is_pub = (obs["is_public"] == 1)
            occ = str(obs["observed_at"] or obs["created_at"] or "")
            items.append({
                "id": f"observation__{obs['id']}__1",
                "source_type": "observation",
                "source_id": obs["id"],
                "version": 1,
                "class_id": class_id,
                "student_id": student_id,
                "occurred_at": occ,
                "title": "교사 관찰 기록",
                "subject": "공통",
                "summary": obs["note_text"] or "",
                "visibility": "public" if is_pub else "teacher_only",
                "evidence_type": "teacher_observation",
                "verification_status": "verified",
                "origin_path": f"/api/essay/observations?class_id={class_id}&student_id={student_id}",
                "details": {
                    "standard_id": obs["standard_id"],
                    "is_public": is_pub,
                    "teacher_id": obs["teacher_id"],
                },
            })

    def _collect_inquiry_reflection_items(self, items, db, class_id, student_id, allowed_subjects):
        """탐구 개인 성찰(exit ticket) 기록을 items에 추가한다."""
        has_exit_tickets = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='inquiry_exit_tickets'").fetchone()
        if has_exit_tickets:
            subject_sql = _inquiry_subject_sql(db)
            ticket_rows = db.execute(
                f"""SELECT t.id, t.activity_id, t.group_id, t.my_contribution, t.learned_new, t.remaining_questions, t.submitted_at,
                              a.title as activity_title, {subject_sql} AS activity_subject
                       FROM inquiry_exit_tickets t
                       JOIN inquiry_activities a ON a.id=t.activity_id
                       WHERE a.class_id=? AND t.student_id=?""",
                (class_id, student_id),
            ).fetchall()

            for t in ticket_rows:
                act_subj = t["activity_subject"] or "과학"
                if allowed_subjects and act_subj not in allowed_subjects:
                    continue

                summary_parts = []
                if t["my_contribution"]:
                    summary_parts.append(f"기여: {t['my_contribution']}")
                if t["learned_new"]:
                    summary_parts.append(f"배움: {t['learned_new']}")
                if t["remaining_questions"]:
                    summary_parts.append(f"질문: {t['remaining_questions']}")
                summary = " / ".join(summary_parts) if summary_parts else "탐구 개인 성찰 제출 완료"

                items.append({
                    "id": f"inquiry_reflection__{t['id']}__1",
                    "source_type": "inquiry_reflection",
                    "source_id": t["id"],
                    "version": 1,
                    "class_id": class_id,
                    "student_id": student_id,
                    "occurred_at": str(t["submitted_at"] or ""),
                    "title": f"탐구 개인 성찰 — {t['activity_title'] or '함께 탐구실'}",
                    "subject": act_subj,
                    "summary": summary[:200],
                    "visibility": "public",
                    "evidence_type": "individual_work",
                    "verification_status": "completed",
                    "origin_path": f"/api/inquiry/activity?id={t['activity_id']}",
                    "details": {
                        "activity_id": t["activity_id"],
                        "activity_title": t["activity_title"] or "",
                        "group_id": t["group_id"],
                        "my_contribution": t["my_contribution"] or "",
                        "learned_new": t["learned_new"] or "",
                        "remaining_questions": t["remaining_questions"] or "",
                    },
                })

    def _collect_inquiry_product_items(self, items, db, class_id, student_id, allowed_subjects):
        """모둠 산출물 기록을 items에 추가한다."""
        has_inquiry_files = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='inquiry_files'").fetchone()
        if has_inquiry_files:
            subject_sql = _inquiry_subject_sql(db)
            file_rows = db.execute(
                f"""SELECT DISTINCT f.id, f.activity_id, f.group_id, f.file_name, f.file_type, f.file_size, f.sha256,
                              f.uploader_id, f.uploader_name, f.status, f.created_at,
                              g.name as group_name, a.title as activity_title, {subject_sql} AS activity_subject
                       FROM inquiry_files f
                       JOIN inquiry_activities a ON a.id=f.activity_id
                       JOIN inquiry_groups g ON g.id=f.group_id
                       JOIN inquiry_group_members gm ON (gm.group_id=f.group_id OR gm.home_group_id=f.group_id OR gm.expert_group_id=f.group_id) AND gm.activity_id=f.activity_id
                       WHERE a.class_id=? AND gm.student_id=? AND f.status='active'""",
                (class_id, student_id),
            ).fetchall()

            for f in file_rows:
                act_subj = f["activity_subject"] or "과학"
                if allowed_subjects and act_subj not in allowed_subjects:
                    continue

                fid = f["id"]
                file_name = f["file_name"] or "산출물"
                file_type = (f["file_type"] or "").upper()
                file_size = f["file_size"] or 0
                uploader_name = f["uploader_name"] or f["uploader_id"] or "모둠원"
                g_name = f["group_name"] or "모둠"

                summary = f"모둠 공동 제출 산출물 ({file_type}, {file_size:,} bytes) · 업로더: {uploader_name}"
                items.append({
                    "id": f"inquiry_product__{fid}__1",
                    "source_type": "inquiry_product",
                    "source_id": fid,
                    "version": 1,
                    "class_id": class_id,
                    "student_id": student_id,
                    "occurred_at": str(f["created_at"] or ""),
                    "title": f"[모둠 산출물] {file_name} ({g_name})",
                    "subject": act_subj,
                    "summary": summary,
                    "visibility": "public",
                    "evidence_type": "team_product",
                    "verification_status": "completed",
                    "origin_path": f"/api/inquiry/file-download?file_id={fid}",
                    "details": {
                        "activity_id": f["activity_id"],
                        "activity_title": f["activity_title"] or "",
                        "group_id": f["group_id"],
                        "group_name": g_name,
                        "file_id": fid,
                        "file_name": file_name,
                        "file_type": f["file_type"] or "",
                        "file_size": file_size,
                        "uploader_id": f["uploader_id"],
                        "uploader_name": uploader_name,
                    },
                })

    def _collect_inquiry_personal_summary_items(self, items, db, class_id, student_id, allowed_subjects):
        """직소 소주제 개인 요약 기록을 items에 추가한다."""
        has_personal_summaries = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='inquiry_personal_summaries'").fetchone()
        if has_personal_summaries:
            subject_sql = _inquiry_subject_sql(db)
            sum_rows = db.execute(
                f"""SELECT s.id, s.activity_id, s.student_id, s.topic_id, s.summary_text, s.key_points, s.updated_at,
                              a.title as activity_title, a.jigsaw_config, {subject_sql} AS activity_subject
                       FROM inquiry_personal_summaries s
                       JOIN inquiry_activities a ON a.id=s.activity_id
                       WHERE a.class_id=? AND s.student_id=?""",
                (class_id, student_id),
            ).fetchall()

            for s in sum_rows:
                act_subj = s["activity_subject"] or "과학"
                if allowed_subjects and act_subj not in allowed_subjects:
                    continue
                sid = s["id"]
                j_cfg = json.loads(s["jigsaw_config"] or "{}") if s["jigsaw_config"] else {}
                subtopic_title = "소주제"
                for t in j_cfg.get("topics", []):
                    if t.get("id") == s["topic_id"]:
                        subtopic_title = t.get("title") or "소주제"
                        break

                summary_text = s["summary_text"] or ""
                occ = str(s["updated_at"] or "")
                items.append({
                    "id": f"inquiry_personal_summary__{sid}__1",
                    "source_type": "inquiry_personal_summary",
                    "source_id": sid,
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
                    "origin_path": f"/api/inquiry/activity?id={s['activity_id']}",
                    "details": {
                        "activity_id": s["activity_id"],
                        "activity_title": s["activity_title"] or "",
                        "topic_id": s["topic_id"],
                        "topic_title": subtopic_title,
                        "summary_text": summary_text,
                    },
                })

    def _collect_game_event_items(self, items, db, class_id, student_id, allowed_subjects):
        """게임 활동 기록을 items에 추가한다."""
        has_game_logs = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='game_activity_logs'").fetchone()
        if has_game_logs:
            game_rows = db.execute(
                """SELECT id, game_id, event_type, details, sequence, created_at
                       FROM game_activity_logs
                       WHERE class_id=? AND student_id=?""",
                (class_id, student_id),
            ).fetchall()

            for g in game_rows:
                game_id = g["game_id"] or ""
                game_meta = KNOWN_GAMES.get(game_id, (game_id, "학습활동"))
                game_title, game_subj = game_meta
                if allowed_subjects and game_subj not in allowed_subjects:
                    continue

                event_type = g["event_type"] or "play"
                seq = int(g["sequence"] or 0)
                try:
                    details = json.loads(g["details"]) if g["details"] else {}
                except Exception:
                    details = {}

                score = details.get("score")
                level = details.get("level")
                score_str = f" · 점수: {score}" if score is not None else ""
                lvl_str = f" · 단계: {level}" if level is not None else ""
                summary = f"게임 진행 기록: {event_type}{score_str}{lvl_str} (학생 자기보고 활동)"

                items.append({
                    "id": f"game_event__{g['id']}__{seq}",
                    "source_type": "game_event",
                    "source_id": g["id"],
                    "version": seq,
                    "class_id": class_id,
                    "student_id": student_id,
                    "occurred_at": str(g["created_at"] or ""),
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

    def _collect_verified_game_content_items(self, items, db, class_id, student_id, allowed_subjects):
        """서버 채점된 공통 문항 게임 결과를 items에 추가한다."""
        # Student answers are not stored; only server-graded progress is read.
        has_content_games = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='game_content_progress'"
        ).fetchone()
        if has_content_games:
            content_rows = db.execute(
                """SELECT p.session_id,p.set_id,p.problem_id,p.question_type,p.subject,p.score,p.max_score,p.updated_at,
                              s.game_id,s.status AS session_status,s.closed_at,
                              c.title AS set_title,c.items_json
                       FROM game_content_progress p
                       JOIN game_content_sessions s ON s.id=p.session_id
                       JOIN game_content_sets c ON c.id=p.set_id
                       WHERE p.class_id=? AND p.student_id=? AND p.solved=1
                         AND s.status IN ('completed','stopped') AND s.closed_at IS NOT NULL""",
                (class_id, student_id),
            ).fetchall()
            for item in content_rows:
                if allowed_subjects and item['subject'] not in allowed_subjects:
                    continue
                try:
                    snapshot_items = json.loads(item['items_json'])
                except (TypeError, ValueError):
                    snapshot_items = []
                question = next((row for row in snapshot_items
                                 if row.get('source_problem_id') == item['problem_id']), {})
                question_title = str(question.get('title') or '문항')
                mode_title = '학급 공동 목표' if item['game_id'] == 'class-goal' else '공통 문항 퀴즈'
                items.append({
                    'id': f"game_content__{item['session_id']}__{item['problem_id']}",
                    'source_type': 'verified_game_content', 'source_id': item['session_id'], 'version': 1,
                    'class_id': class_id, 'student_id': student_id,
                    'occurred_at': str(item['updated_at'] or item['closed_at'] or ''),
                    'title': f"{mode_title} 성취 — {question_title}", 'subject': item['subject'],
                    'summary': f"서버 채점 완료 · {item['score']}/{item['max_score']}점 · 이 기록은 공식 성적이 아닙니다.",
                    'visibility': 'public', 'evidence_type': 'individual_work',
                    'verification_status': 'verified', 'origin_path': None,
                    'details': {
                        'session_id': item['session_id'], 'set_id': item['set_id'],
                        'set_title': item['set_title'], 'problem_id': item['problem_id'],
                        'question_type': item['question_type'], 'game_id': item['game_id'],
                        'score': item['score'], 'max_score': item['max_score'],
                    },
                })

    def _collect_general_task_items(self, items, db, class_id, student_id, role, allowed_subjects):
        """일반 과제 기록을 items에 추가한다."""
        has_tasks = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='general_tasks'").fetchone()
        if has_tasks:
            task_rows = db.execute(
                """SELECT r.id, r.task_id, r.status, r.completed_at, r.verified_at, r.revision_requested_at,
                              r.revision_note, r.exemption_reason, r.revision, r.created_at, r.updated_at,
                              t.title as task_title, t.description, t.due_at, t.status as task_status
                       FROM general_task_records r
                       JOIN general_tasks t ON t.id=r.task_id
                       WHERE r.class_id=? AND r.student_id=? AND t.status='published'""",
                (class_id, student_id),
            ).fetchall()

            for r in task_rows:
                task_subj = "일반"
                if allowed_subjects and task_subj not in allowed_subjects:
                    continue

                stat = r["status"] or "assigned"
                stat_kr = {
                    "assigned": "배정됨",
                    "completed": "학생 제출 완료",
                    "verified": "교사 확인 완료",
                    "needs_revision": "보완 요청",
                    "exempted": "면제 처리됨",
                }.get(stat, stat)

                occ = str(r["verified_at"] or r["completed_at"] or r["updated_at"] or r["created_at"] or "")
                summary = f"과제 상태: {stat_kr}"
                if r["revision_note"]:
                    summary += f" · 보완 요청: {r['revision_note']}"
                if r["exemption_reason"]:
                    summary += f" · 면제 사유: {r['exemption_reason']}"

                rev = int(r["revision"] or 1)
                task_origin = (
                    f"/api/essay/general-task-records?task_id={r['task_id']}"
                    if role == "teacher"
                    else f"/api/essay/general-tasks?class_id={class_id}"
                )
                items.append({
                    "id": f"general_task__{r['id']}__{rev}",
                    "source_type": "general_task",
                    "source_id": r["id"],
                    "version": rev,
                    "class_id": class_id,
                    "student_id": student_id,
                    "occurred_at": occ,
                    "title": f"일반 과제 — {r['task_title'] or '과제'}",
                    "subject": task_subj,
                    "summary": summary[:200],
                    "visibility": "public",
                    "evidence_type": "individual_work",
                    "verification_status": stat,
                    "origin_path": task_origin,
                    "details": {
                        "task_id": r["task_id"],
                        "task_title": r["task_title"] or "",
                        "status": stat,
                        "due_at": str(r["due_at"] or ""),
                        "revision": rev,
                        "revision_note": r["revision_note"] or "",
                        "exemption_reason": r["exemption_reason"] or "",
                    },
                })

