"""CSV export workflows for evaluation materials."""
import csv
import io
import json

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
