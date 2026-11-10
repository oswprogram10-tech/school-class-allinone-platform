"""Synthetic cases and a replay harness for the problem share/package/rubric golden (W3 step 2).

The same builders and harness recorded tests/fixtures/problem_packages_golden_w3.json
from the service before the pure transforms moved, and replay it afterwards.
Every case runs through the public LearningExtensionsService methods with
in-memory fakes for storage, attachments, audit and the clock. Synthetic data
only; no Firestore, network or real records are touched.
"""
import copy
import hashlib
import json
from contextlib import contextmanager
from datetime import datetime, timezone
from unittest import mock

from cloud import learning_extensions as le
from cloud.identity import IdentityError
from cloud.learning_extensions import LearningExtensionsService

FIXED_NOW = datetime(2026, 11, 10, 0, 30, tzinfo=timezone.utc)
TEACHER = {"id": "t_golden", "role": "teacher"}
OTHER_TEACHER = {"id": "t_other", "role": "teacher"}
STUDENT = {"id": "s_golden", "role": "student"}
BUNDLE = "think-grow-problem-bundle/v1"


class FixedDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return FIXED_NOW if tz is not None else FIXED_NOW.replace(tzinfo=None)


def _default(value):
    if isinstance(value, datetime):
        return {"$datetime": value.isoformat()}
    raise TypeError(type(value).__name__)


def jsonable(value):
    return json.loads(json.dumps(value, ensure_ascii=False, default=_default))


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sign(unsigned, schema_version=7):
    package = copy.deepcopy(unsigned)
    package["manifest"] = {"sha256": hashlib.sha256(canonical(unsigned).encode("utf-8")).hexdigest(),
                           "schema_version": schema_version}
    return package


def capture(function):
    try:
        return {"result": jsonable(function())}
    except IdentityError as error:
        return {"error": {"status": error.status, "code": error.code, "message": str(error)}}
    except Exception as error:  # Record non-contract exceptions too, so moves keep them.
        return {"exception": type(error).__name__, "message": str(error)}


class _Snap:
    def __init__(self, doc_id, data):
        self.id, self._data = doc_id, data
        self.exists = data is not None

    def to_dict(self):
        return copy.deepcopy(self._data)


class _Ref:
    def __init__(self, db, collection, doc_id):
        self.db, self.collection, self.id = db, collection, doc_id

    def get(self):
        return _Snap(self.id, self.db.docs.get((self.collection, self.id)))

    def create(self, record):
        key = (self.collection, self.id)
        if key in self.db.docs:
            raise RuntimeError("already exists")
        self.db.docs[key] = copy.deepcopy(record)
        self.db.writes.append(["create", self.collection, self.id, copy.deepcopy(record)])

    def update(self, fields):
        self.db.docs.setdefault((self.collection, self.id), {}).update(copy.deepcopy(fields))
        self.db.writes.append(["update", self.collection, self.id, copy.deepcopy(fields)])


class _Collection:
    def __init__(self, db, name):
        self.db, self.name = db, name

    def document(self, doc_id):
        return _Ref(self.db, self.name, doc_id)


class FakeDB:
    """Only problemShares is reachable; any other collection is a contract break."""

    def __init__(self, existing_share=None):
        self.docs, self.writes, self.existing_share = {}, [], existing_share

    def collection(self, name):
        if name != "problemShares":
            raise AssertionError("unexpected collection " + name)
        return _Collection(self, name)


class _ExistingShareDB(FakeDB):
    def collection(self, name):
        collection = super().collection(name)
        original = collection.document

        def document(doc_id):
            if self.existing_share is not None and (name, doc_id) not in self.docs:
                self.docs[(name, doc_id)] = copy.deepcopy(self.existing_share)
            return original(doc_id)
        collection.document = document
        return collection


class NoDB:
    def collection(self, name):
        raise AssertionError("storage must not be touched: " + name)


class FakeAssessment:
    def __init__(self):
        self.saved = []

    def save_problem(self, actor, payload):
        self.saved.append(copy.deepcopy(payload))
        return {"id": "p_imported", "title": payload["problem"].get("title", "")}


def new_service(db=None):
    service = object.__new__(LearningExtensionsService)
    service.db = db if db is not None else NoDB()
    service.audits = []
    service._create_audit = lambda *args, **kwargs: service.audits.append(jsonable([args, kwargs]))
    return service


@contextmanager
def fixed_clock():
    with mock.patch.object(le, "datetime", FixedDatetime):
        yield


def _attachment_reader(store):
    def read(owner_id, problem_id, attachment_id):
        row = store.get(attachment_id)
        if row is None:
            raise IdentityError("문제 첨부의 소유권을 확인할 수 없습니다.", 409, "PROBLEM_ATTACHMENT_INVALID")
        content = (row.get("fill", "x") * row["size"]).encode("ascii")
        meta = {"name": row["name"], "mime": row["mime"], "sha256": hashlib.sha256(content).hexdigest()}
        return meta, content
    return read


def run_case(kind, args):
    if kind == "author_metadata":
        payload, = args
        service = new_service()
        return capture(lambda: service._publish_author_metadata(payload, TEACHER["id"], FIXED_NOW))
    if kind == "export":
        problem, include_attachments, store = args
        service = new_service()
        service._owned_problem = lambda actor, problem_id: (service._teacher(actor), problem_id, copy.deepcopy(problem))
        service._read_problem_attachment = _attachment_reader(store)
        return capture(lambda: service.export_problem_package(
            TEACHER, "p_source", include_attachments=include_attachments))
    if kind == "preview":
        actor, package = args
        service = new_service()
        return capture(lambda: service.preview_problem_package(actor, copy.deepcopy(package)))
    if kind == "share_groups":
        share, count = args
        return capture(lambda: LearningExtensionsService._share_attachment_groups(copy.deepcopy(share), count))
    if kind == "import":
        payload, = args
        service = new_service()
        service.assessment = FakeAssessment()
        outcome = capture(lambda: service.import_problem_package(TEACHER, copy.deepcopy(payload)))
        outcome["saved"] = jsonable(service.assessment.saved)
        outcome["audits"] = service.audits
        return outcome
    if kind == "publish":
        payload, packages, existing = args
        db = _ExistingShareDB(existing)
        service = new_service(db)
        service.export_problem_package = (
            lambda actor, problem_id, include_attachments=False: copy.deepcopy(packages[problem_id]))
        service._snapshot_problem_attachments = lambda teacher_id, problem_id, share_id, rows: []
        with fixed_clock():
            outcome = capture(lambda: service.publish_problem_share(TEACHER, copy.deepcopy(payload)))
        outcome["writes"] = jsonable(db.writes)
        outcome["audits"] = service.audits
        return outcome
    if kind == "rubric_templates":
        return capture(lambda: new_service().get_rubric_templates())
    raise ValueError(kind)


# ---------------------------------------------------------------- case builders

MC_CONFIG = {"options": [{"id": "a", "text": "증발"}, {"id": "b", "text": "응결"}, {"id": "c", "text": "강수"}],
             "correct_option_id": "b", "explanation": "수증기가 물방울로 바뀝니다.", "max_score": 4}
TF_CONFIG = {"correct_answer": False, "explanation": "거짓입니다."}
ORDER_CONFIG = {"items": [{"id": "i1", "text": "씨앗"}, {"id": "i2", "text": "새싹"}, {"id": "i3", "text": "꽃"}]}
MATCH_CONFIG = {"left_items": [{"id": "l1", "text": "뿌리"}, {"id": "l2", "text": "잎"}],
                "right_items": [{"id": "r1", "text": "물 흡수"}, {"id": "r2", "text": "광합성"}],
                "pairs": [{"left_id": "l1", "right_id": "r1"}, {"left_id": "l2", "right_id": "r2"}]}
SHORT_CONFIG = {"canonical_answer": "광합성", "acceptable_answers": ["photosynthesis"]}
BLANK_CONFIG = {"blanks": [{"id": "b1", "canonical_answer": "수증기", "acceptable_answers": []}]}
RUBRICS = [
    {"label": "내용", "max_score": 6, "description": "근거를 들어 설명", "level_guide": {"상": "근거 둘", "하": "근거 없음"},
     "student_description": ""},
    {"label": "표현", "max_score": 4, "description": "문장 정확성", "level_guide": "{\"상\": \"정확\"}"},
]


def _problem(**extra):
    base = {"title": "물의 순환 설명하기", "subject": "과학", "unit": "물의 순환", "grade_band": "5-6",
            "body": "증발과 응결을 넣어 물의 순환을 설명하세요.", "char_limit": 400, "model_answer": "모범 답안",
            "hint": "그림을 떠올려 보세요.", "show_hint": 1, "evaluation_mode": "score",
            "created_at": "2026-11-01T09:00:00+09:00", "rubrics": copy.deepcopy(RUBRICS)}
    base.update(extra)
    return base


def _export_cases():
    store = {"a1": {"name": "그림.png", "mime": "image/png", "size": 1200},
             "a2": {"name": "설명.pdf", "mime": "application/pdf", "size": 3000, "fill": "y"},
             "big1": {"name": "큰1.pdf", "mime": "application/pdf", "size": 6 * 1024 * 1024},
             "big2": {"name": "큰2.pdf", "mime": "application/pdf", "size": 5 * 1024 * 1024}}
    problems = {
        "essay": _problem(),
        "essay_type_none": _problem(question_type=None),
        "unknown_type": _problem(question_type="drawing", question_config={"x": 1}),
        "mc_dict": _problem(question_type="multiple_choice", question_config=MC_CONFIG),
        "mc_json_string": _problem(question_type="multiple_choice", question_config=json.dumps(MC_CONFIG, ensure_ascii=False)),
        "mc_bad_json": _problem(question_type="multiple_choice", question_config="{broken"),
        "essay_with_config": _problem(question_type="essay", question_config={"ignored": True}),
        "tf": _problem(question_type="true_false", question_config=TF_CONFIG),
        "grade_only": {k: v for k, v in _problem(grade="4").items() if k != "grade_band"},
        "no_dates": {k: v for k, v in _problem().items() if k != "created_at"},
        "updated_only": {**{k: v for k, v in _problem().items() if k != "created_at"}, "updated_at": "2026-11-02T10:00:00Z"},
        "numeric_date": _problem(created_at=12345),
        "rubric_bad_guide": _problem(rubrics=[{"label": "a", "max_score": 3, "level_guide": "{bad"},
                                              {"label": "b", "level_guide": ["list"]}, {}]),
        "learning_spec": _problem(learning={"standard_ids": ["[6과01-01]"], "scaffold": {"steps": ["생각", "쓰기"]}}),
        "minimal": {},
    }
    for name, problem in problems.items():
        yield "export", name, [problem, False, store]
    yield "export", "attachments_two", [_problem(attachments=[{"id": "a1"}, {"id": "a2"}]), True, store]
    yield "export", "attachments_none_listed", [_problem(), True, store]
    yield "export", "attachments_not_list", [_problem(attachments={"id": "a1"}), True, store]
    yield "export", "attachments_six", [_problem(attachments=[{"id": "a1"}] * 6), True, store]
    yield "export", "attachments_row_not_dict", [_problem(attachments=["a1"]), True, store]
    yield "export", "attachments_missing", [_problem(attachments=[{"id": "zz"}]), True, store]
    yield "export", "attachments_too_large", [_problem(attachments=[{"id": "big1"}, {"id": "big2"}]), True, store]
    yield "export", "attachments_ignored_without_flag", [_problem(attachments=[{"id": "a1"}]), False, store]


def _single(problem_fields=None, rubrics=None, learning_spec=None, schema_version=7, exported_at="2026-11-01T00:00:00+00:00"):
    problem = {"title": "물의 순환", "subject": "과학", "unit": "물", "grade_band": "5-6", "grade": "5-6",
               "char_limit": None, "model_answer": "", "body": "물의 순환을 설명하세요.", "hint": "",
               "show_hint": False, "evaluation_mode": "score", "question_type": "essay", "question_config": {}}
    problem.update(problem_fields or {})
    unsigned = {"format": "think-grow-package/v1", "exported_at": exported_at, "problem": problem,
                "rubrics": copy.deepcopy(RUBRICS[:1]) if rubrics is None else rubrics, "learning_spec": learning_spec}
    return sign(unsigned, schema_version)


def _bundle(items, title="과학 묶음"):
    return sign({"format": BUNDLE, "title": title, "problems": items}, 1)


GOOD_ATTACHMENT = {"name": "그림.png", "mime": "image/png", "sha256": "a" * 64, "bytes": 1200}


def _preview_cases():
    essay = _single()
    mc = _single({"question_type": "multiple_choice", "question_config": MC_CONFIG}, rubrics=[])
    yield "preview", "essay", [TEACHER, essay]
    yield "preview", "other_teacher_hash", [OTHER_TEACHER, essay]
    yield "preview", "student_denied", [STUDENT, essay]
    yield "preview", "not_teacher_dict", [None, essay]
    yield "preview", "multiple_choice", [TEACHER, mc]
    yield "preview", "mc_points_alias", [TEACHER, _single({"question_type": "multiple_choice",
                                                           "question_config": {**MC_CONFIG, "max_score": None, "points": 7}}, rubrics=[])]
    yield "preview", "true_false", [TEACHER, _single({"question_type": "true_false", "question_config": TF_CONFIG}, rubrics=[])]
    yield "preview", "ordering", [TEACHER, _single({"question_type": "ordering", "question_config": ORDER_CONFIG}, rubrics=[])]
    yield "preview", "matching", [TEACHER, _single({"question_type": "matching", "question_config": MATCH_CONFIG}, rubrics=[])]
    yield "preview", "short_answer", [TEACHER, _single({"question_type": "short_answer", "question_config": SHORT_CONFIG})]
    yield "preview", "fill_in_blank", [TEACHER, _single({"question_type": "fill_in_blank", "question_config": BLANK_CONFIG,
                                                        "body": "물이 ( ) 상태로 올라갑니다."}, rubrics=[])]
    yield "preview", "type_missing", [TEACHER, _single({"question_type": None, "question_config": {"x": 1}})]
    yield "preview", "type_empty_no_rubrics", [TEACHER, _single({"question_type": ""}, rubrics=[])]
    yield "preview", "essay_no_rubrics", [TEACHER, _single(rubrics=[])]
    yield "preview", "unsupported_type", [TEACHER, _single({"question_type": "drawing"})]
    yield "preview", "type_not_string", [TEACHER, _single({"question_type": 3})]
    yield "preview", "config_not_dict", [TEACHER, _single({"question_type": "multiple_choice", "question_config": "x"})]
    yield "preview", "config_invalid", [TEACHER, _single({"question_type": "multiple_choice", "question_config": {"options": []}})]
    yield "preview", "config_script", [TEACHER, _single({"question_type": "multiple_choice", "question_config": {
        **MC_CONFIG, "explanation": "<script>alert(1)</script>"}}, rubrics=[])]
    yield "preview", "config_javascript_option", [TEACHER, _single({"question_type": "multiple_choice", "question_config": {
        **MC_CONFIG, "options": [{"id": "a", "text": "javascript:x"}, {"id": "b", "text": "응결"}]}}, rubrics=[])]
    yield "preview", "title_script", [TEACHER, _single({"title": "<SCRIPT>x"})]
    yield "preview", "body_javascript", [TEACHER, _single({"body": "링크 JavaScript:void(0)"})]
    yield "preview", "title_blank", [TEACHER, _single({"title": "  "})]
    yield "preview", "title_too_long", [TEACHER, _single({"title": "가" * 201})]
    yield "preview", "subject_not_string", [TEACHER, _single({"subject": 5})]
    yield "preview", "learning_spec", [TEACHER, _single(learning_spec={"standard_ids": ["x"]})]
    yield "preview", "rubric_score_string", [TEACHER, _single(rubrics=[{"label": "a", "max_score": "3"}])]
    yield "preview", "rubric_score_bad", [TEACHER, _single(rubrics=[{"label": "a", "max_score": "많이"}])]
    yield "preview", "rubrics_not_list", [TEACHER, _single(rubrics={"label": "a"})]
    yield "preview", "attachments_ok", [TEACHER, _single({"attachments": [GOOD_ATTACHMENT, {**GOOD_ATTACHMENT, "name": "b.pdf", "mime": "application/pdf"}]})]
    for label, change in (("name_slash", {"name": "a/b.png"}), ("name_blank", {"name": " "}), ("mime", {"mime": "image/gif"}),
                          ("sha_upper", {"sha256": "A" * 64}), ("bytes_zero", {"bytes": 0}),
                          ("bytes_float", {"bytes": 12.0}), ("bytes_big", {"bytes": 2 * 1024 * 1024 + 1})):
        yield "preview", "attachment_" + label, [TEACHER, _single({"attachments": [{**GOOD_ATTACHMENT, **change}]})]
    yield "preview", "attachments_six", [TEACHER, _single({"attachments": [GOOD_ATTACHMENT] * 6})]
    yield "preview", "attachments_total_big", [TEACHER, _single({"attachments": [{**GOOD_ATTACHMENT, "bytes": 2 * 1024 * 1024}] * 5 + []})]
    yield "preview", "not_dict", [TEACHER, ["x"]]
    yield "preview", "wrong_format", [TEACHER, {**essay, "format": "other/v1"}]
    yield "preview", "manifest_missing", [TEACHER, {k: v for k, v in essay.items() if k != "manifest"}]
    yield "preview", "manifest_no_hash", [TEACHER, {**essay, "manifest": {"schema_version": 7}}]
    yield "preview", "schema_zero", [TEACHER, _single(schema_version=0)]
    yield "preview", "schema_eight", [TEACHER, _single(schema_version=8)]
    yield "preview", "schema_string", [TEACHER, _single(schema_version="7")]
    yield "preview", "schema_none", [TEACHER, {**essay, "manifest": {"sha256": essay["manifest"]["sha256"]}}]
    yield "preview", "digest_upper", [TEACHER, {**essay, "manifest": {**essay["manifest"], "sha256": essay["manifest"]["sha256"].upper()}}]
    tampered = copy.deepcopy(essay)
    tampered["problem"]["title"] = "바뀐 제목"
    yield "preview", "tampered", [TEACHER, tampered]
    yield "preview", "problem_not_dict", [TEACHER, sign({"format": "think-grow-package/v1", "problem": "x", "rubrics": []})]
    yield "preview", "bundle_two", [TEACHER, _bundle([essay, mc])]
    yield "preview", "bundle_with_attachments", [TEACHER, _bundle([_single({"attachments": [GOOD_ATTACHMENT]}), mc])]
    yield "preview", "bundle_attachments_over_20mb", [TEACHER, _bundle(
        [_single({"attachments": [{**GOOD_ATTACHMENT, "bytes": 2 * 1024 * 1024}] * 5}, exported_at=str(i)) for i in range(3)])]
    yield "preview", "bundle_one_item", [TEACHER, _bundle([essay])]
    yield "preview", "bundle_not_list", [TEACHER, _bundle({"a": essay})]
    yield "preview", "bundle_title_blank", [TEACHER, _bundle([essay, mc], title=" ")]
    yield "preview", "bundle_child_tampered", [TEACHER, _bundle([essay, tampered])]
    yield "preview", "bundle_learning_spec", [TEACHER, _bundle([essay, _single(learning_spec={"a": 1})])]


def _share_group_cases():
    ref = {"id": "a1", "owner_id": "t", "problem_id": "p", "share_id": "s"}
    for name, share, count in (
            ("empty_single", {}, 1), ("empty_list_single", {"attachment_source_refs": []}, 1),
            ("empty_bundle", {"attachment_source_refs": []}, 2), ("flat_single", {"attachment_source_refs": [ref, ref]}, 1),
            ("flat_bundle_count", {"attachment_source_refs": [ref]}, 2),
            ("wrapped", {"attachment_source_refs": [{"attachments": [ref]}, {"attachments": []}]}, 2),
            ("legacy_arrays", {"attachment_source_refs": [[ref], []]}, 2),
            ("mixed", {"attachment_source_refs": [{"attachments": [ref]}, [ref]]}, 2),
            ("wrapped_not_list", {"attachment_source_refs": [{"attachments": "x"}]}, 1),
            ("wrapped_missing_key", {"attachment_source_refs": [{"other": 1}]}, 1),
            ("not_list", {"attachment_source_refs": {"a": 1}}, 1), ("none_value", {"attachment_source_refs": None}, 1),
            ("count_mismatch", {"attachment_source_refs": [{"attachments": []}]}, 3)):
        yield "share_groups", name, [share, count]


def _import_cases():
    essay = _single(rubrics=[{"label": "내용", "max_score": 5, "student_description": "근거를 써요"}])
    plain = _single(rubrics=[{"label": "내용", "max_score": 5}])

    def payload(package, actor=TEACHER, **extra):
        service = new_service()
        preview = service.preview_problem_package(actor, copy.deepcopy(package))
        return {"package": package, "preview_hash": preview["preview_hash"], "reviewed": True, **extra}
    yield "import", "essay_student_description", [payload(essay)]
    yield "import", "plain_essay", [payload(plain)]
    yield "import", "migration_key", [payload(plain, _migration_key="mk-1")]
    yield "import", "migration_key_not_string", [payload(plain, _migration_key=5)]
    yield "import", "strips_id_author", [payload(_single({"id": "p_old", "author_id": "t_old", "extra": [1]}))]
    yield "import", "grade_kept", [payload(_single({"grade": "4", "grade_band": "3-4"}))]
    yield "import", "grade_missing", [payload(sign({**{k: v for k, v in _single().items() if k != "manifest"},
                                                    "problem": {k: v for k, v in _single()["problem"].items() if k != "grade"}}))]
    yield "import", "multiple_choice", [payload(_single({"question_type": "multiple_choice", "question_config": MC_CONFIG}, rubrics=[]))]
    yield "import", "true_false", [payload(_single({"question_type": "true_false", "question_config": TF_CONFIG}, rubrics=[]))]
    yield "import", "type_missing", [payload(_single({"question_type": None}))]
    yield "import", "spec_scaffold", [payload(_single(learning_spec={"standard_ids": ["x"], "scaffold": {"steps": ["a"], "approved": True}}))]
    yield "import", "spec_without_scaffold", [payload(_single(learning_spec={"standard_ids": ["x"]}))]
    yield "import", "spec_scaffold_not_dict", [payload(_single(learning_spec={"scaffold": ["a"]}))]
    yield "import", "spec_list", [payload(_single(learning_spec=["a"]))]
    yield "import", "spec_empty_dict", [payload(_single(learning_spec={}))]
    yield "import", "not_reviewed", [{**payload(plain), "reviewed": "yes"}]
    yield "import", "hash_mismatch", [{**payload(plain), "preview_hash": "0" * 64}]
    yield "import", "hash_of_other_teacher", [payload(plain, actor=OTHER_TEACHER)]
    yield "import", "attachments_without_share", [payload(_single({"attachments": [GOOD_ATTACHMENT]}))]
    yield "import", "invalid_package", [{"package": {"format": "x"}, "preview_hash": "", "reviewed": True}]


def _publish_cases():
    one = _single()
    two = _single({"question_type": "multiple_choice", "question_config": MC_CONFIG, "unit": "", "grade_band": "",
                   "grade": "6"}, rubrics=[])
    three = _single({"title": "증발 실험", "body": "증발 실험을 계획하세요."}, exported_at="2026-11-03T00:00:00+00:00")
    packages = {"p1": one, "p2": two, "p3": three}
    base = {"rights_confirmed": True, "privacy_reviewed": True}
    yield "publish", "single", [{**base, "problem_id": "p1"}, packages, None]
    yield "publish", "single_list", [{**base, "problem_ids": ["p2"]}, packages, None]
    yield "publish", "bundle_default_title", [{**base, "problem_ids": ["p1", "p2"]}, packages, None]
    yield "publish", "bundle_titled_meta", [{**base, "problem_ids": ["p3", "p1", "p2"], "title": "  과학 묶음  ",
                                             "description": "  설명  ", "tags": [" 물 ", "순환"], "estimated_minutes": "40",
                                             "standard_ids": ["[6과01-01]", " [6과01-01] "], "required_devices": []},
                                            packages, None]
    yield "publish", "bundle_title_too_long", [{**base, "problem_ids": ["p1", "p2"], "title": "가" * 201}, packages, None]
    yield "publish", "bundle_title_blank_string", [{**base, "problem_ids": ["p1", "p2"], "title": "   "}, packages, None]
    yield "publish", "rights_missing", [{"privacy_reviewed": True, "problem_id": "p1"}, packages, None]
    yield "publish", "reviewer_metadata", [{**base, "problem_id": "p1", "reviewed_by": "x"}, packages, None]
    yield "publish", "duplicate_ids", [{**base, "problem_ids": ["p1", "p1"]}, packages, None]
    yield "publish", "empty_ids", [{**base, "problem_ids": []}, packages, None]
    yield "publish", "unsafe_id", [{**base, "problem_ids": ["p/1"]}, packages, None]
    yield "publish", "too_many_ids", [{**base, "problem_ids": [f"p{i}" for i in range(31)]}, packages, None]
    yield "publish", "tags_invalid", [{**base, "problem_id": "p1", "tags": ["a" * 31]}, packages, None]
    yield "publish", "minutes_invalid", [{**base, "problem_id": "p1", "estimated_minutes": 0}, packages, None]
    yield "publish", "other_owner", [{**base, "problem_id": "p1"}, packages, {"owner_id": "t_other", "status": "published"}]
    yield "publish", "content_changed", [{**base, "problem_id": "p1"}, packages,
                                         {"owner_id": TEACHER["id"], "status": "published", "content_sha256": "0" * 64}]


def _author_metadata_cases():
    for name, payload in (
            ("empty", {}), ("minutes_int", {"estimated_minutes": 45}), ("minutes_string", {"estimated_minutes": " 30 "}),
            ("minutes_empty", {"estimated_minutes": ""}), ("minutes_none", {"estimated_minutes": None}),
            ("minutes_zero", {"estimated_minutes": 0}), ("minutes_601", {"estimated_minutes": 601}),
            ("minutes_600", {"estimated_minutes": 600}), ("minutes_bool", {"estimated_minutes": True}),
            ("minutes_text", {"estimated_minutes": "삼십"}), ("minutes_float_string", {"estimated_minutes": "1.5"}),
            ("minutes_float", {"estimated_minutes": 2.9}), ("minutes_list", {"estimated_minutes": [5]}),
            ("standards", {"standard_ids": ["[6과01-01]", "  [6과01-01] ", "[6과01-02]", "a  b\tc"]}),
            ("standards_case_dupes", {"standard_ids": ["ABC", "abc", "Abc "]}), ("standards_empty", {"standard_ids": []}),
            ("standards_not_list", {"standard_ids": "[6과01-01]"}), ("standards_51", {"standard_ids": [f"s{i}" for i in range(51)]}),
            ("standards_50", {"standard_ids": [f"s{i}" for i in range(50)]}), ("standards_blank", {"standard_ids": [" "]}),
            ("standards_number", {"standard_ids": [3]}), ("standards_101", {"standard_ids": ["x" * 101]}),
            ("standards_100_after_collapse", {"standard_ids": ["x" * 50 + "   " + "y" * 49]}),
            ("devices", {"required_devices": ["태블릿", " 태블릿", "펜"]}), ("devices_empty", {"required_devices": []}),
            ("devices_31", {"required_devices": [f"d{i}" for i in range(31)]}), ("devices_not_list", {"required_devices": "펜"}),
            ("devices_blank", {"required_devices": [""]}), ("materials", {"required_materials": ["색연필", "자"]}),
            ("materials_long", {"required_materials": ["가" * 101]}),
            ("all_fields", {"estimated_minutes": 40, "standard_ids": ["a"], "required_devices": ["b"], "required_materials": ["c"]}),
            ("first_error_wins", {"estimated_minutes": 0, "standard_ids": "x"}),
            ("ignores_reviewer_fields", {"confirmed_metadata": {"a": 1}, "reviewer_id": "x"})):
        yield "author_metadata", name, [payload]


def CASE_BUILDERS():
    yield from _author_metadata_cases()
    yield from _export_cases()
    yield from _preview_cases()
    yield from _share_group_cases()
    yield from _import_cases()
    yield from _publish_cases()
    yield "rubric_templates", "all", []
