"""Active class roster shared by class points and the seating chart (W4).

Moved unchanged from ClassPointStoreService._roster and
SeatingChartService._roster, which were identical. Callers authorize the
teacher for the class (roster access) before calling; this only reads
classMemberships and students. The roster helpers in wellbeing.py and
classroom_toolkit.py return a different shape and are deliberately separate.
"""


def active_roster(db, class_id):
    """Active members of active students: numbered first by number, then by name."""
    members = []
    for snap in db.collection("classMemberships").where("class_id", "==", class_id).stream():
        data = snap.to_dict() or {}
        if data.get("active") is not True:
            continue
        student_id = data.get("student_id")
        if not isinstance(student_id, str) or not student_id:
            continue
        student_snap = db.collection("students").document(student_id).get()
        student = student_snap.to_dict() if student_snap.exists else {}
        if (student or {}).get("active") is not True:
            continue
        members.append({"student_id": student_id, "name": student.get("name", "학생"),
                        "number": data.get("number", "")})

    def order(item):
        try:
            return (0, int(item["number"]), item["name"])
        except (TypeError, ValueError):
            return (1, 0, item["name"])

    members.sort(key=order)
    return members
