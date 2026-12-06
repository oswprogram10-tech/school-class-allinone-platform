"""CSV and education-office export workflows for evaluation materials."""
import csv
import io
import json

from .evaluation_common import _iso
from . import core_store


class EvaluationExportsMixin:
    """Build safe exports using the host service's existing authorization boundary."""

    def sanitize_csv_cell(self, val):
        if val is None:
            return ""
        s = str(val)
        if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
            s = "'" + s
        return s

    def preview_education_office_csv(self, actor, class_id):
        self._teacher(actor)
        uid = self._teacher_uid(actor)
        # Preview is part of the export path, so require the export permission
        # (not merely read) and re-check the class scope on the server.
        self.identity.authorize_teacher_class(uid, class_id, action="export", roster=True)

        preview_items = []
        seen = set()
        duplicates = 0

        for mem_snap in core_store.class_membership_collection(self.db).where("class_id", "==", class_id).where("active", "==", True).stream():
            m = mem_snap.to_dict()
            sid = m.get("student_id")
            num = m.get("number", "")
            s_doc = self.db.collection("students").document(sid).get()
            s_name = (s_doc.to_dict() or {}).get("name", "학생") if s_doc.exists else "학생"

            asgn_snaps = list(self.db.collection("assignments").where("class_id", "==", class_id).stream())
            if not asgn_snaps:
                pair = (sid, "-")
                if pair in seen:
                    duplicates += 1
                seen.add(pair)
                preview_items.append({
                    "number": num,
                    "name": s_name,
                    "subject": "-",
                    "unit": "-",
                    "problem": "-",
                    "level": "미평가",
                    "feedback": "",
                    "date": "-",
                })
            else:
                for asgn_snap in asgn_snaps:
                    asgn = asgn_snap.to_dict()
                    prob = asgn.get("snapshot", {})
                    aid = asgn_snap.id
                    prob_title = prob.get("title", "-")

                    ans_doc = self.db.collection("answers").document(f"{aid}__{sid}").get()
                    if not ans_doc.exists:
                        pair = (sid, prob_title)
                        if pair in seen:
                            duplicates += 1
                        seen.add(pair)
                        preview_items.append({
                            "number": num,
                            "name": s_name,
                            "subject": prob.get("subject") or "-",
                            "unit": prob.get("unit") or "-",
                            "problem": prob_title,
                            "level": "미평가",
                            "feedback": "",
                            "date": "-",
                        })
                        continue
                    ans = ans_doc.to_dict()

                    versions = [v.to_dict() for v in self.db.collection("answerVersions").where("answer_id", "==", ans["id"]).stream()]
                    versions.sort(key=lambda x: x.get("version", 1), reverse=True)
                    latest_v = versions[0] if versions else None
                    if not latest_v:
                        continue

                    g_list = [g.to_dict() for g in self.db.collection("gradingResults").where("answer_version_id", "==", latest_v["id"]).stream()]
                    g_list.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
                    latest_g = g_list[0] if g_list else None
                    is_pub = bool(latest_g and latest_g.get("confirmed") is True)

                    pair = (sid, prob_title)
                    if pair in seen:
                        duplicates += 1
                    seen.add(pair)

                    preview_items.append({
                        "number": num,
                        "name": s_name,
                        "subject": prob.get("subject") or "-",
                        "unit": prob.get("unit") or "-",
                        "problem": prob_title,
                        "level": (latest_g.get("level") or "잘함") if is_pub else "미평가",
                        "feedback": (latest_g.get("feedback") or "") if is_pub else "",
                        "date": _iso(latest_g.get("updated_at")) if is_pub else "-",
                    })

        return {
            "adapter_status": "unsupported_prototype",
            "notice": "교육청 공식 연계 규격이 미확정되어 범용 매핑 시제품 상태입니다. 공식 나이스/하이러닝 직접 연동을 보장하지 않습니다.",
            "total_rows": len(preview_items),
            "duplicate_rows": duplicates,
            "preview_rows": preview_items[:10],
            "all_rows": preview_items,
        }

    def export_education_office_csv(self, actor, class_id, encoding="utf-8-sig"):
        prev = self.preview_education_office_csv(actor, class_id)
        rows_to_export = prev.get("all_rows", [])

        output = io.StringIO()
        writer = csv.writer(output, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
        headers = ["번호", "이름", "교과", "단원", "평가문항", "성취수준", "교사피드백", "평가일자"]
        writer.writerow([self.sanitize_csv_cell(h) for h in headers])

        for row in rows_to_export:
            writer.writerow([
                self.sanitize_csv_cell(row.get("number")),
                self.sanitize_csv_cell(row.get("name")),
                self.sanitize_csv_cell(row.get("subject")),
                self.sanitize_csv_cell(row.get("unit")),
                self.sanitize_csv_cell(row.get("problem")),
                self.sanitize_csv_cell(row.get("level")),
                self.sanitize_csv_cell(row.get("feedback")),
                self.sanitize_csv_cell(row.get("date")),
            ])

        csv_text = output.getvalue()
        if encoding == "utf-8-sig" and not csv_text.startswith("\ufeff"):
            csv_text = "\ufeff" + csv_text
        return csv_text

    def export_csv(self, actor, class_id):
        self._teacher(actor)
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="export", roster=True)

        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["과제명", "학생번호", "이름", "제출상태", "제출시간", "답안", "채점상태", "총점", "수준", "평가항목", "피드백", "공개여부"])

        if self.assessment:
            asgn_snaps = list(self.db.collection("assignments").where("class_id", "==", class_id).stream())
            if not asgn_snaps:
                for mem_snap in core_store.class_membership_collection(self.db).where("class_id", "==", class_id).where("active", "==", True).stream():
                    m = mem_snap.to_dict()
                    sid = m.get("student_id")
                    s_doc = self.db.collection("students").document(sid).get()
                    s_name = (s_doc.to_dict() or {}).get("name", "학생") if s_doc.exists else "학생"
                    row_vals = ["-", m.get("number", ""), s_name, "not_started", "", "", "ungraded", "", "", "[]", "", False]
                    writer.writerow([self.sanitize_csv_cell(v) for v in row_vals])
            else:
                for asgn_snap in asgn_snaps:
                    aid = asgn_snap.id
                    report = self.assessment.submissions(actor, aid)
                    prob = report.get("problem", {})
                    for s in report.get("students", []):
                        grade = s.get("grade") or {}
                        named = [{"평가요소": r.get("label"), "배점": r.get("max_score"),
                                  "점수": grade.get("scores", {}).get(r.get("id"))} for r in prob.get("rubrics", [])]
                        row_vals = [
                            report.get("assignment", {}).get("title", ""),
                            s.get("number", ""),
                            s.get("name", ""),
                            s.get("submission_status") or "not_started",
                            s.get("submitted_at") or "",
                            (s.get("version") or {}).get("body", ""),
                            s.get("grading_status") or "ungraded",
                            grade.get("total_score"),
                            grade.get("level"),
                            json.dumps(named, ensure_ascii=False),
                            grade.get("feedback", ""),
                            grade.get("public", False),
                        ]
                        writer.writerow([self.sanitize_csv_cell(v) for v in row_vals])

        return "\ufeff" + output.getvalue()
