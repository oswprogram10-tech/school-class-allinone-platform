"""Offline tests for the QTI 3.0 content-package exporter.

The exporter is intentionally format-level only: these tests verify package
structure, namespace use, answer-key placement, escaping, and explicit
LMS-unverified markers. They do not claim compatibility with any LMS.
"""
import io
import json
import unittest
import zipfile
from xml.etree import ElementTree as ET

from cloud.qti_export import CP_NS, QTI_NS, build_qti3_package


def qti(tag):
    return "{%s}%s" % (QTI_NS, tag)


def cp(tag):
    return "{%s}%s" % (CP_NS, tag)


def read_package(result):
    archive = zipfile.ZipFile(io.BytesIO(result["data"]))
    return archive, {
        name: archive.read(name)
        for name in ("imsmanifest.xml", "assessment.xml", "items/item-1.xml", "export-report.json")
    }


class QtiExportTests(unittest.TestCase):
    def build(self, problem, rubrics=None):
        return build_qti3_package(problem, rubrics or [], problem_id=problem.get("id", "synthetic"))

    def test_all_question_types_build_a_complete_package(self):
        cases = {
            "essay": {},
            "true_false": {"question_config": {"correct_answer": True, "max_score": 3}},
            "multiple_choice": {"question_config": {
                "options": [{"id": "a", "text": "하나"}, {"id": "b", "text": "둘"}],
                "correct_option_id": "b", "max_score": 7,
            }},
            "matching": {"question_config": {
                "left_items": [{"id": "l1", "text": "물"}, {"id": "l2", "text": "수증기"}],
                "right_items": [{"id": "r1", "text": "액체"}, {"id": "r2", "text": "기체"}],
                "pairs": [{"left_id": "l1", "right_id": "r1"}, {"left_id": "l2", "right_id": "r2"}],
                "points_per_pair": 2, "max_score": 4,
            }},
            "ordering": {"question_config": {
                "items": [{"id": "i1", "text": "첫째"}, {"id": "i2", "text": "둘째"}, {"id": "i3", "text": "셋째"}],
                "max_score": 6,
            }},
            "short_answer": {"question_config": {
                "canonical_answer": "수증기", "acceptable_answers": ["수증기다"], "max_score": 4,
            }},
            "fill_in_blank": {
                "body": "물은 [[blank:b1]]이 되고 [[blank:b2]]으로 변한다.",
                "question_config": {"blanks": [
                    {"id": "b1", "canonical_answer": "수증기", "acceptable_answers": [], "max_score": 2},
                    {"id": "b2", "canonical_answer": "구름", "acceptable_answers": ["구름이다"], "max_score": 3},
                ]},
            },
        }
        for question_type, extra in cases.items():
            with self.subTest(question_type=question_type):
                problem = {
                    "id": "prob_" + question_type,
                    "title": "문항 " + question_type,
                    "body": "본문",
                    "question_type": question_type,
                }
                problem.update(extra)
                result = self.build(problem)
                self.assertFalse(result["lms_import_verified"])
                self.assertEqual(result["format"], "QTI 3.0")
                self.assertEqual(result["format_version"], "3.0.0")
                self.assertTrue(result["filename"].startswith("thinkgrow-qti3-"))
                self.assertTrue(result["filename"].endswith(".zip"))

                archive, files = read_package(result)
                self.assertEqual(
                    sorted(archive.namelist()),
                    ["assessment.xml", "export-report.json", "imsmanifest.xml", "items/item-1.xml"],
                )
                item = ET.fromstring(files["items/item-1.xml"])
                test = ET.fromstring(files["assessment.xml"])
                manifest = ET.fromstring(files["imsmanifest.xml"])
                report = json.loads(files["export-report.json"])

                self.assertEqual(item.tag, qti("qti-assessment-item"))
                self.assertEqual(test.tag, qti("qti-assessment-test"))
                self.assertEqual(manifest.tag, cp("manifest"))
                self.assertFalse(report["lms_import_verified"])
                self.assertEqual(report["exported_question_type"], question_type)
                self.assertIn("QTI 3.0 형식 내보내기", report["warnings"][0])

                children = [child.tag.replace("{%s}" % QTI_NS, "") for child in item]
                self.assertEqual(children[-1], "qti-item-body" if question_type == "essay" else "qti-response-processing")
                body_index = children.index("qti-item-body")
                self.assertTrue(all(
                    name in {"qti-response-declaration", "qti-outcome-declaration"}
                    for name in children[:body_index]
                ))

    def test_untrusted_text_is_escaped_and_never_becomes_markup(self):
        problem = {
            "id": "prob_escape", "title": "<b>제목</b>", "question_type": "multiple_choice",
            "body": "본문 <script>alert('x')</script>",
            "question_config": {
                "options": [{"id": "a", "text": "<img src=x onerror=alert(1)>"}, {"id": "b", "text": "안전"}],
                "correct_option_id": "b", "max_score": 5,
            },
        }
        result = self.build(problem)
        _archive, files = read_package(result)
        raw = files["items/item-1.xml"]
        self.assertNotIn(b"<script>", raw)
        self.assertNotIn(b"<img", raw)
        self.assertIn(b"&lt;script&gt;", raw)
        item = ET.fromstring(raw)
        body = item.find(qti("qti-item-body"))
        self.assertIn("<script>alert('x')</script>", "".join(body.itertext()))

    def test_invalid_question_config_falls_back_to_essay_with_warning(self):
        problem = {
            "id": "prob_invalid", "title": "잘못된 선다", "body": "본문",
            "question_type": "multiple_choice",
            "question_config": {"options": [{"id": "a", "text": "하나"}], "correct_option_id": "a"},
        }
        result = self.build(problem)
        self.assertEqual(result["source_question_type"], "multiple_choice")
        self.assertEqual(result["exported_question_type"], "essay")
        self.assertTrue(any("서술형으로 대체" in warning for warning in result["warnings"]))
        _archive, files = read_package(result)
        item = ET.fromstring(files["items/item-1.xml"])
        self.assertIsNotNone(item.find(".//" + qti("qti-extended-text-interaction")))
        self.assertIsNone(item.find(".//" + qti("qti-choice-interaction")))

    def test_essay_rubric_block_is_scorer_only_and_hint_loss_is_reported(self):
        problem = {
            "id": "prob_essay", "title": "서술", "body": "설명하세요.", "question_type": "essay",
            "model_answer": "예시 답안", "explanation": "해설", "hint": "힌트", "show_hint": True,
        }
        rubrics = [{"label": "내용", "max_score": 4, "student_description": "설명",
                    "level_guide": {"4": "상", "2": "중"}}]
        result = self.build(problem, rubrics)
        _archive, files = read_package(result)
        item = ET.fromstring(files["items/item-1.xml"])
        block = item.find(".//" + qti("qti-rubric-block"))
        self.assertEqual(block.get("view"), "scorer")
        text = "".join(block.itertext())
        self.assertIn("예시 답안", text)
        self.assertIn("내용 (4점)", text)
        self.assertIsNone(item.find(".//" + qti("qti-hint")))
        self.assertTrue(any("힌트" in warning for warning in result["warnings"]))

    def test_ordering_uses_exact_match_response_processing(self):
        problem = {
            "id": "prob_order", "title": "배열", "body": "순서대로.", "question_type": "ordering",
            "question_config": {"items": [
                {"id": "i1", "text": "첫째"}, {"id": "i2", "text": "둘째"}, {"id": "i3", "text": "셋째"},
            ], "max_score": 6},
        }
        result = self.build(problem)
        _archive, files = read_package(result)
        item = ET.fromstring(files["items/item-1.xml"])
        processing = item.find(qti("qti-response-processing"))
        self.assertIsNotNone(processing)
        self.assertIsNotNone(processing.find(".//" + qti("qti-match")))
        awarded = processing.find(".//" + qti("qti-set-outcome-value") + "/" + qti("qti-base-value"))
        self.assertEqual(awarded.text, "6")
        correct = [value.text for value in item.findall(
            ".//" + qti("qti-response-declaration") + "/" + qti("qti-correct-response") + "/" + qti("qti-value"))]
        self.assertEqual(correct, ["ORD_1", "ORD_2", "ORD_3"])

    def test_matching_uses_directed_pairs_with_partial_credit_mapping(self):
        problem = {
            "id": "prob_match", "title": "연결", "body": "연결하세요.", "question_type": "matching",
            "question_config": {
                "left_items": [{"id": "l1", "text": "물"}, {"id": "l2", "text": "수증기"}],
                "right_items": [{"id": "r1", "text": "액체"}, {"id": "r2", "text": "기체"}],
                "pairs": [{"left_id": "l1", "right_id": "r1"}, {"left_id": "l2", "right_id": "r2"}],
                "points_per_pair": 2, "max_score": 4,
            },
        }
        result = self.build(problem)
        _archive, files = read_package(result)
        item = ET.fromstring(files["items/item-1.xml"])
        declaration = item.find(qti("qti-response-declaration"))
        self.assertEqual(declaration.get("base-type"), "directedPair")
        self.assertEqual(declaration.get("cardinality"), "multiple")
        values = [value.text for value in declaration.findall(".//" + qti("qti-value"))]
        self.assertEqual(values, ["L1 R1", "L2 R2"])
        mapped = {entry.get("map-key"): entry.get("mapped-value") for entry in declaration.findall(
            ".//" + qti("qti-map-entry"))}
        self.assertEqual(mapped, {"L1 R1": "2", "L2 R2": "2"})
        self.assertIsNotNone(item.find(".//" + qti("qti-match-interaction")))

    def test_fill_in_blank_creates_one_entry_per_blank_and_sums_scores(self):
        problem = {
            "id": "prob_blank", "title": "빈칸", "question_type": "fill_in_blank",
            "body": "물은 [[blank:b1]]이 되고 [[blank:b2]]으로 변한다.",
            "question_config": {"blanks": [
                {"id": "b1", "canonical_answer": "수증기", "acceptable_answers": [], "max_score": 2},
                {"id": "b2", "canonical_answer": "구름", "acceptable_answers": ["구름이다"], "max_score": 3},
            ]},
        }
        result = self.build(problem)
        _archive, files = read_package(result)
        item = ET.fromstring(files["items/item-1.xml"])
        declarations = item.findall(qti("qti-response-declaration"))
        self.assertEqual([row.get("identifier") for row in declarations], ["BLANK_1", "BLANK_2"])
        interactions = item.findall(".//" + qti("qti-text-entry-interaction"))
        self.assertEqual([row.get("response-identifier") for row in interactions], ["BLANK_1", "BLANK_2"])
        summed = [row.get("identifier") for row in item.findall(
            ".//" + qti("qti-response-processing") + "/" + qti("qti-set-outcome-value")
            + "/" + qti("qti-sum") + "/" + qti("qti-map-response"))]
        self.assertEqual(summed, ["BLANK_1", "BLANK_2"])
        self.assertNotIn("[[blank:", "".join(item.itertext()))

    def test_manifest_and_test_declare_qti3_resources_and_dependency(self):
        problem = {"id": "prob_manifest", "title": "문항", "body": "본문", "question_type": "essay"}
        result = self.build(problem)
        _archive, files = read_package(result)
        manifest = ET.fromstring(files["imsmanifest.xml"])
        resources = manifest.find(cp("resources"))
        by_type = {row.get("type"): row for row in resources.findall(cp("resource"))}
        self.assertIn("imsqti_item_xmlv3p0", by_type)
        self.assertIn("imsqti_test_xmlv3p0", by_type)
        test_resource = by_type["imsqti_test_xmlv3p0"]
        self.assertEqual(test_resource.find(cp("dependency")).get("identifierref"), "TG_ITEM_1")
        test = ET.fromstring(files["assessment.xml"])
        ref = test.find(".//" + qti("qti-assessment-item-ref"))
        self.assertEqual(ref.get("href"), "items/item-1.xml")


if __name__ == "__main__":
    unittest.main()
