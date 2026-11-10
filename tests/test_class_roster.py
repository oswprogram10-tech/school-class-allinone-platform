"""Active class roster shared by class points and the seating chart (W4).

ClassPointStoreService._roster and SeatingChartService._roster were identical.
These cases were checked against both before the shared helper existed and keep
both services on the same result: only active memberships of active students,
numbered students first in number order, then the rest by name. Synthetic data
only.
"""
import ast
import unittest
from pathlib import Path

from cloud import class_roster
from cloud.class_point_store import ClassPointStoreService
from cloud.seating_chart import SeatingChartService
from test_firebase_learning_extensions import MockFirestore


def world():
    db = MockFirestore()

    def put(collection, doc_id, data):
        db.collection(collection).document(doc_id).set(data)

    members = [
        ("m1", "class_1", "s_b", 2, True), ("m2", "class_1", "s_a", 10, True),
        ("m3", "class_1", "s_c", "3", True), ("m4", "class_1", "s_d", "", True),
        ("m5", "class_1", "s_e", None, True), ("m6", "class_1", "s_f", 1, False),
        ("m7", "class_1", "s_inactive", 4, True), ("m8", "class_1", "s_missing", 5, True),
        ("m9", "class_1", "", 6, True), ("m10", "class_1", 123, 7, True),
        ("m11", "class_2", "s_g", 1, True), ("m12", "class_1", "s_h", "x", "yes"),
        ("m13", "class_1", "s_noname", "2", True),
    ]
    for doc_id, class_id, student_id, number, active in members:
        data = {"class_id": class_id, "student_id": student_id, "active": active}
        if number is not None:
            data["number"] = number
        put("classMemberships", doc_id, data)
    for student_id, name, active in (("s_a", "가람", True), ("s_b", "나래", True), ("s_c", "다솜", True),
                                     ("s_d", "라온", True), ("s_e", "마루", True), ("s_f", "바다", True),
                                     ("s_inactive", "사랑", False), ("s_g", "아라", True), ("s_h", "자람", True)):
        put("students", student_id, {"id": student_id, "name": name, "active": active})
    put("students", "s_noname", {"id": "s_noname", "active": True})
    return db


EXPECTED = [
    {"student_id": "s_b", "name": "나래", "number": 2},
    {"student_id": "s_noname", "name": "학생", "number": "2"},
    {"student_id": "s_c", "name": "다솜", "number": "3"},
    {"student_id": "s_a", "name": "가람", "number": 10},
    {"student_id": "s_d", "name": "라온", "number": ""},
    {"student_id": "s_e", "name": "마루", "number": ""},
]


def service(cls, db):
    instance = object.__new__(cls)
    instance.db = db
    return instance


class ClassRosterTests(unittest.TestCase):
    def test_both_services_return_the_same_ordered_active_roster(self):
        for cls in (ClassPointStoreService, SeatingChartService):
            with self.subTest(service=cls.__name__):
                self.assertEqual(service(cls, world())._roster("class_1"), EXPECTED)
                self.assertEqual(service(cls, world())._roster("class_2"),
                                 [{"student_id": "s_g", "name": "아라", "number": 1}])
                self.assertEqual(service(cls, world())._roster("class_none"), [])

    def test_shared_helper_matches_and_services_delegate(self):
        self.assertEqual(class_roster.active_roster(world(), "class_1"), EXPECTED)
        calls = []
        original = class_roster.active_roster
        class_roster.active_roster = lambda db, class_id: calls.append(class_id) or ["shared"]
        try:
            for cls in (ClassPointStoreService, SeatingChartService):
                self.assertEqual(service(cls, world())._roster("class_1"), ["shared"])
        finally:
            class_roster.active_roster = original
        self.assertEqual(calls, ["class_1", "class_1"])

    def test_module_reads_storage_only_through_the_given_client(self):
        tree = ast.parse(Path(class_roster.__file__).read_text(encoding="utf-8"))
        self.assertFalse([node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))])


if __name__ == "__main__":
    unittest.main()
