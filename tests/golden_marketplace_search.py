"""Synthetic cases and a replay harness for the marketplace search golden (plan 4-5, step a4).

tests/fixtures/marketplace_search_golden_4_5.json was recorded from
MarketplaceSearchMixin._search (cloud/marketplace_search.py) BEFORE that method was split
into smaller private methods, and is replayed afterwards. Each case seeds one small synthetic
marketplace (problem shares, static and server games, game content shares, class materials,
a built-in game library, entitlements, popularity counts) in the in-memory Firestore fake used
by the existing marketplace tests, then calls the public ``MarketplaceService.search(actor,
query)`` for a list of (actor, query, follow) steps; ``follow`` keeps asking with the returned
``next_cursor`` until it is empty (the follow-up steps carry ``page``). For every step it records the result (or the error kind,
status, code and message), the ordered list of every storage call the service made
(collection(name), where(...), order_by, limit, stream, document(id), get, and each snapshot a
stream yielded; runs of identical calls are written ``call*N``) and every document write. Result
rows are stored once in a shared ``rows`` table and the steps refer to them by a short content
hash, which loses nothing: the replay rebuilds the table and compares it as well. A move that
changes a result, the cursor, the order of rows, the order of storage reads, or which error
comes first fails the replay. The clock is fixed; the per-type scan bound
(``MAX_SCAN_PER_REQUEST``) is lowered inside cloud.marketplace_search for some cases so that a
small data set exercises the batch-refill paths. Synthetic data only; no emulator, network or
real account.

Regenerate the fixture ONLY from the pre-split code (never from the split code),
from the repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_marketplace_search import record; record()"

``record()`` is never called while the tests run; the tests only replay.
"""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from cloud import marketplace_search as search_module
from cloud.class_materials import ClassMaterialsService
from cloud.game_service import GameService, builtin_market_id
from cloud.identity import IdentityError
from cloud.learning_extensions import LearningExtensionsService
from cloud.marketplace import MarketplaceService, search_blob_from_fields
from cloud.server_game_service import ServerGameService

try:
    from test_firebase_learning_extensions import (
        MockAssessmentService, MockFirestore, MockIdentityService, MockMaterialsService)
except ImportError:
    from tests.test_firebase_learning_extensions import (
        MockAssessmentService, MockFirestore, MockIdentityService, MockMaterialsService)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "marketplace_search_golden_4_5.json"
T0 = datetime(2026, 11, 20, 0, 0, tzinfo=timezone.utc)
FIXED_NOW = datetime(2026, 11, 21, 0, 0, tzinfo=timezone.utc)
ACTORS = {
    "A": {"id": "t_cloud_1", "role": "teacher", "name": "합성 교사 A"},
    "B": {"id": "t_cloud_2", "role": "teacher", "name": "합성 교사 B"},
    "student": {"id": "s_cloud_1", "role": "student", "name": "합성 학생"},
    "nobody": None,
}
MAX_PAGES = 60


def _default(value):
    if isinstance(value, datetime):
        return {"$dt": value.isoformat()}
    raise TypeError(type(value).__name__)


def jsonable(value):
    return json.loads(json.dumps(value, ensure_ascii=False, default=_default))


def decode(value):
    """Case data spells datetimes as {"$dt": iso}."""
    if isinstance(value, dict):
        if set(value) == {"$dt"}:
            return datetime.fromisoformat(value["$dt"])
        return {key: decode(item) for key, item in value.items()}
    if isinstance(value, list):
        return [decode(item) for item in value]
    return value


# ---------------------------------------------------------------- call recording
class _LogStream:
    def __init__(self, inner, log):
        self._inner = inner
        self._log = log

    def __iter__(self):
        for snap in self._inner:
            self._log.append(f"row:{snap.id}")
            yield snap


class _LogQuery:
    def __init__(self, inner, log, writes):
        self._inner = inner
        self._log = log
        self._writes = writes

    def where(self, field, op, value):
        self._log.append(f"where:{field}{op}{value!r}")
        return _LogQuery(self._inner.where(field, op, value), self._log, self._writes)

    def order_by(self, field, direction="ASCENDING"):
        self._log.append(f"order_by:{field} {direction}")
        return _LogQuery(self._inner.order_by(field, direction), self._log, self._writes)

    def limit(self, count):
        self._log.append(f"limit:{count}")
        return _LogQuery(self._inner.limit(count), self._log, self._writes)

    def stream(self, *args, **kwargs):
        self._log.append("stream")
        return _LogStream(self._inner.stream(*args, **kwargs), self._log)


class _LogDocument:
    def __init__(self, inner, log, writes, name, doc_id):
        self._inner = inner
        self._log = log
        self._writes = writes
        self._name = name
        self._doc_id = doc_id

    def get(self, *args, **kwargs):
        self._log.append("get")
        return self._inner.get(*args, **kwargs)

    def _write(self, op, data):
        self._writes.append({"op": op, "path": f"{self._name}/{self._doc_id}", "data": jsonable(data)})

    def set(self, data):
        self._write("set", data)
        return self._inner.set(data)

    def update(self, data):
        self._write("update", data)
        return self._inner.update(data)

    def delete(self):
        self._write("delete", None)
        return self._inner.delete()


class _LogCollection(_LogQuery):
    def __init__(self, inner, log, writes, name):
        super().__init__(inner, log, writes)
        self._name = name

    def document(self, doc_id=None):
        self._log.append(f"doc:{doc_id}")
        return _LogDocument(self._inner.document(doc_id), self._log, self._writes, self._name, doc_id)


class RecordingFirestore:
    """Wraps a seeded MockFirestore so reads and writes are logged. Seeding goes to the inner fake."""

    def __init__(self, inner):
        self._inner = inner
        self.calls = []
        self.writes = []

    def collection(self, name):
        if name == "marketplaceCovers":
            # Cover lookups belong to the search() wrapper (one batched read per page), not to
            # _search; they are neither logged nor part of what this golden pins.
            return self._inner.collection(name)
        self.calls.append(f"collection:{name}")
        return _LogCollection(self._inner.collection(name), self.calls, self.writes, name)

    def __getattr__(self, name):
        return getattr(self._inner, name)


def squeeze(calls):
    out, last, count = [], None, 0
    for call in calls + [None]:
        if call == last:
            count += 1
            continue
        if last is not None:
            out.append(last if count == 1 else f"{last}*{count}")
        last, count = call, 1
    return out


# ---------------------------------------------------------------- synthetic world
def ago(minutes):
    return T0 - timedelta(minutes=minutes)


def problem_doc(share_id, minutes, owner="t_cloud_2", **extra):
    title = extra.pop("title", f"합성 문항 {share_id}")
    description = extra.pop("description", "")
    subject = extra.pop("subject", "과학")
    grade = extra.pop("grade_band", "5학년")
    tags = extra.pop("tags", [])
    blob = extra.pop("search_blob", True)
    doc = {"id": share_id, "owner_id": owner, "status": "published", "title": title,
           "description": description, "tags": tags, "subject": subject, "unit": "단원",
           "grade_band": grade, "problem_count": 1, "version": "v" + share_id,
           "package": {"format": "think-grow-package/v1", "problem": {"question_type": "essay"}},
           "content_sha256": "h" + share_id, "published_at": ago(minutes), "updated_at": ago(minutes)}
    if blob:
        doc["search_blob"] = search_blob_from_fields(title, description, subject, grade, "단원",
                                                     tags if isinstance(tags, list) else [])
    doc.update(extra)
    return doc


def game_doc(share_id, minutes, owner="t_cloud_2", **extra):
    title = extra.pop("title", f"합성 게임 {share_id}")
    description = extra.pop("description", "")
    subject = extra.pop("subject", "수학")
    grade = extra.pop("grade_band", "4학년")
    category = extra.pop("category", "수학 게임")
    doc = {"id": share_id, "owner_id": owner, "status": "published", "title": title,
           "description": description, "category": category, "subject": subject,
           "grade_band": grade, "tags": ["곱셈"], "version": "1.0." + share_id,
           "package_hash": "h" + share_id, "package_bytes": 10, "file_count": 2,
           "source_type": "approved_catalog", "published_at": ago(minutes),
           "updated_at": ago(minutes),
           "search_blob": search_blob_from_fields(title, description, subject, grade, "", ["곱셈"], category)}
    doc.update(extra)
    return doc


def server_doc(share_id, minutes, owner="t_cloud_2", share_status="published", **extra):
    title = extra.pop("title", f"합성 서버 {share_id}")
    subject = extra.pop("subject", "과학")
    digest = "reg/game@sha256:" + "c" * 64
    doc = {"id": share_id, "owner_id": owner, "status": "deployed", "title": title,
           "category": "서버형 게임", "version": "1.0.0", "package_hash": "a" * 64,
           "content_hash": "b" * 64, "package_bytes": 128, "file_count": 2,
           "source_module_id": "mod-" + share_id,
           "approval": {"submission_id": share_id, "package_hash": "a" * 64, "content_hash": "b" * 64,
                        "version": "1.0.0", "source_module_id": "mod-" + share_id,
                        "build_artifact_digest": digest},
           "deployment": {"runtime_boundary": "isolated-cloud-run", "image_digest": digest},
           "marketplace_shared": True, "marketplace_published_at": ago(minutes),
           "marketplace_share": {"status": share_status, "package_hash": "a" * 64,
                                 "content_hash": "b" * 64, "version": "1.0.0",
                                 "description": "서버 설명", "subject": subject,
                                 "grade_band": "5학년", "tags": ["협력"],
                                 "search_blob": search_blob_from_fields(title, "서버 설명", subject, "5학년",
                                                                        "", ["협력"])}}
    doc.update(extra)
    return doc


def content_doc(share_id, minutes, owner="t_cloud_2", **extra):
    title = extra.pop("title", f"합성 콘텐츠 {share_id}")
    subject = extra.pop("subject", "과학")
    grade = extra.pop("grade_band", "5학년")
    doc = {"id": share_id, "owner_id": owner, "status": "published", "title": title,
           "description": "콘텐츠 설명", "subject": subject, "grade_band": grade, "tags": ["퀴즈"],
           "game_id": "question-quiz", "kind": "question_set", "bytes": 300,
           "published_at": ago(minutes),
           "search_blob": search_blob_from_fields(title, "콘텐츠 설명", subject, grade, "", ["퀴즈"], "question_set")}
    doc.update(extra)
    return doc


def material_doc(material_id, minutes, **extra):
    doc = {"id": material_id, "owner_id": "t_cloud_2", "review_status": "approved",
           "title": f"합성 자료 {material_id}", "subtype": "document", "subject": "과학",
           "grade_band": "5학년", "unit": "", "tags": [], "version": "v1", "filename": "a.pdf",
           "size": 10, "sha256": "d" * 64, "created_at": ago(minutes + 1).isoformat(),
           "published_at": ago(minutes).isoformat()}
    doc.update(extra)
    return doc


def world():
    """The shared synthetic marketplace. Cases add or replace documents through ``setup``."""
    problems = [
        problem_doc("p01", 10, title="상태 변화 관찰", tags=["증발"], estimated_minutes=15,
                    required_devices=["태블릿"], required_materials=["색연필"],
                    standard_ids=["2과03-01"], rights_confirmed=True, privacy_reviewed=True),
        problem_doc("p09", 10, title="상태 변화 정리", grade_band="6학년"),
        problem_doc("p02", 20, title="묶음 문항", problem_count=4, review_status="reviewed",
                    package={"format": "think-grow-problem-bundle/v1", "problems": []}),
        problem_doc("p03", 30, title="선택형 문항", subject="수학", grade_band="4학년",
                    question_type="choice", rights_confirmed=True, privacy_reviewed=True,
                    tags=["분수"], description="분수의 덧셈"),
        problem_doc("p04", 40, owner="t_cloud_1", title="내 유료 문항", estimated_minutes=30,
                    required_devices=[], test_price_krw=500),
        problem_doc("p05", 50, title="타인 유료 문항", estimated_minutes=50, test_price_krw=300,
                    rights_confirmed=True),
        problem_doc("p06", 60, title="구매한 문항", test_price_krw=200, review_status="rejected",
                    confirmed_metadata={"estimated_minutes": 25, "required_materials": ["가위"]}),
        problem_doc("p07", 70, title="오래된 문항", tags="not-a-list"),
        problem_doc("p10", 80, title="블롭 없는 문항", subject="사회", search_blob=False,
                    description="옛 문서"),
        problem_doc("p08", 15, title="철회된 문항", status="withdrawn"),
    ]
    games = [
        game_doc("g01", 10, title="곱셈 게임"),
        game_doc("g02", 25, title="분수 게임", subject="수학",
                 author_metadata={"estimated_minutes": 25, "required_devices": ["PC"]}),
        game_doc("g03", 35, title="승인 없는 게임", source_type="approved_submission"),
        game_doc("g04", 45, title="직접 올린 게임", source_type="uploaded", category="과학 게임",
                 subject="과학"),
        game_doc("g05", 55, title="서명 게임", source_type="trusted_signature", grade_band="6학년"),
    ]
    servers = [
        server_doc("s01", 12, title="서버 협력 게임"),
        server_doc("s02", 33, title="서버 과학 게임", subject="수학"),
        server_doc("s03", 44, title="철회된 서버 게임", share_status="withdrawn"),
    ]
    contents = [
        content_doc("c01", 18, title="분수 퀴즈 세트"),
        content_doc("c02", 28, title="과학 퀴즈 세트"),
        content_doc("c03", 38, title="수학 퀴즈 세트", subject="수학", grade_band="4학년"),
        content_doc("c04", 75, title="오래된 퀴즈 세트"),
        content_doc("c05", 5, title="철회된 퀴즈 세트", status="withdrawn"),
    ]
    materials = [material_doc("m01", 22), material_doc("m02", 48, title="분수 학습지", subject="수학"),
                 material_doc("m03", 52, review_status="withdrawn")]
    docs = ([["problemShares", d["id"], d] for d in problems]
            + [["gameShares", d["id"], d] for d in games]
            + [["serverGameSubmissions", d["id"], d] for d in servers]
            + [["gameContentShares", d["id"], d] for d in contents]
            + [["classMaterials", d["id"], d] for d in materials])
    docs.append(["marketplaceEntitlements", "ent-p06", {
        "buyer_id": "t_cloud_1", "type": "problem", "share_id": "p06", "status": "active"}])
    docs.append(["teacherGameLibrary", "t_cloud_2", {"builtin_ids": ["drawer-sort", "word_match"]}])
    return docs


def entitlement_id_for(teacher_id, kind, share_id):
    from cloud.marketplace_payments import entitlement_id
    return entitlement_id(teacher_id, kind, share_id)


def popular_counts():
    def entry(kind, share_id, teachers):
        return {"kind": kind, "share_id": share_id, "teachers": teachers}
    return [
        entry("problem", "p01", 5), entry("game", "g01", 4), entry("game", "s01", 4),
        entry("game", builtin_market_id("drawer-sort"), 4),
        entry("game", builtin_market_id("question-quiz"), 3),
        entry("game_content", "c01", 3), entry("class_material", "m01", 3),
        entry("class_material", "m02", 3), entry("problem", "p03", 3), entry("problem", "p04", 2),
        entry("problem", "p05", 2), entry("game", "g02", 2), entry("game_content", "c03", 2),
        entry("game", "g03", 2), entry("problem", "missing", 2), entry("bogus", "x1", 2),
        entry("problem", "p06", 0), entry("problem", "p07", True), entry("game", "g04", 1),
        entry("problem", "p02", 1), entry("game", "g05", 1), entry("game", "s02", 1),
        entry("game", "s03", 1), entry("problem", "p10", 1), entry("game_content", "c02", 1),
    ]


def seed(base, options, setup):
    def put(collection, doc_id, data):
        base.collection(collection).document(doc_id).set(data)

    for collection, doc_id, data in world():
        if collection == "marketplaceEntitlements":
            doc_id = entitlement_id_for("t_cloud_1", "problem", "p06")
        if collection == "classMaterials" and not options.get("materials", True):
            continue
        put(collection, doc_id, data)
    for doc_id, uid in (("t_cloud_1", "uid_t_1"), ("t_cloud_2", "uid_t_2")):
        put("teachers", doc_id, {"id": doc_id, "uid": uid, "active": True})
    if options.get("popular", False):
        put("marketplacePopular", "current", {"computed_at": FIXED_NOW, "window_days": 30,
                                              "counts": popular_counts()})
    for collection, doc_id, data in setup:
        put(collection, doc_id, decode(data))


# ---------------------------------------------------------------- harness
def build_service(options, db):
    identity = MockIdentityService(db)
    assessment = MockAssessmentService(identity)
    materials = MockMaterialsService(db)
    learning = LearningExtensionsService(identity, assessment, materials, None, None)
    games = GameService(identity)
    games.blobs = {}
    server_games = ServerGameService(db, bucket=None) if options.get("server", True) else None
    class_materials = ClassMaterialsService(db, None) if options.get("materials", True) else None
    market = MarketplaceService(learning, games, server_games, class_materials_service=class_materials)
    market._clock = lambda: FIXED_NOW
    return market


class Pool:
    """Deduplicating tables: rows, item lists, call segments and call sequences, by short hash."""

    def __init__(self):
        self.tables = {"rows": {}, "lists": {}, "segments": {}, "calls": {}}

    def put(self, kind, value):
        text = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        key = hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
        self.tables[kind][key] = value
        return key

    def row(self, row):
        """Store a compact summary; the key and ``sha256`` cover the whole row, so any change shows."""
        text = json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        summary = {"type": row.get("type"), "id": row.get("id"), "title": row.get("title"),
                   "published_at": row.get("published_at"), "sha256": digest[:24]}
        key = digest[:10]
        self.tables["rows"][key] = summary
        return key

    def calls(self, calls):
        segments, current = [], []
        for call in calls:
            if call.startswith("collection:") and current:
                segments.append(current)
                current = []
            current.append(call)
        if current:
            segments.append(current)
        return self.put("calls", [self.put("segments", segment) for segment in segments])


def encode_result(result, pool):
    """Rows go to the shared table, the row list and the cursor are written in a short form."""
    result = jsonable(result)
    result["items"] = pool.put("lists", [pool.row(row) for row in result.get("items", [])])
    cursor = result.get("next_cursor")
    if isinstance(cursor, str):
        try:
            parsed = json.loads(cursor)
        except ValueError:
            pass  # the popular sort uses a plain "p:<offset>" cursor
        else:
            result["next_cursor"] = parsed
            if json.dumps(parsed, ensure_ascii=False) != cursor:
                result["cursor_not_canonical"] = cursor
    return result


def run_case(case_args, pool):
    options = case_args.get("options", {})
    scan = options.get("scan")
    with mock.patch.object(search_module, "MAX_SCAN_PER_REQUEST",
                           scan if scan else search_module.MAX_SCAN_PER_REQUEST):
        base = MockFirestore()
        seed(base, options, case_args.get("setup", []))
        db = RecordingFirestore(base)
        market = build_service(options, db)
        steps = []
        for call_index, (actor_key, query, follow) in enumerate(case_args["calls"]):
            query = dict(query)
            for page in range(MAX_PAGES if follow else 1):
                del db.calls[:]
                del db.writes[:]
                # "call" indexes args["calls"]; "page" counts the follow-ups that carry the previous cursor.
                step = {"call": call_index} if page == 0 else {"call": call_index, "page": page}
                try:
                    raw = market.search(ACTORS[actor_key], {k: [v] for k, v in query.items()})
                    step["result"] = encode_result(raw, pool)
                except IdentityError as error:
                    raw = None
                    step["error"] = {"status": error.status, "code": error.code, "message": str(error)}
                except Exception as error:  # recorded, so a changed failure mode is caught too
                    raw = None
                    step["exception"] = {"type": type(error).__name__, "message": str(error)}
                step["db_calls"] = pool.calls(squeeze(list(db.calls)))
                if db.writes:
                    step["writes"] = list(db.writes)
                steps.append(step)
                cursor = raw.get("next_cursor") if isinstance(raw, dict) else None
                if not (follow and cursor):
                    break
                query["cursor"] = cursor
            else:
                raise AssertionError("pagination did not end")
        return steps


def run_all(cases):
    pool = Pool()
    out = [{"name": case["name"], "args": case["args"], "expected": run_case(case["args"], pool)}
           for case in cases]
    return out, pool.tables


def write_fixture(path, cases, tables):
    lines = ["{"]
    for name, table in tables.items():
        lines.append(" " + json.dumps(name) + ": {")
        keys = sorted(table)
        for index, key in enumerate(keys):
            comma = "," if index < len(keys) - 1 else ""
            lines.append("  " + json.dumps(key) + ": " + json.dumps(
                table[key], ensure_ascii=False, separators=(",", ":")) + comma)
        lines.append(" },")
    lines.append(' "cases": [')
    for index, case in enumerate(cases):
        comma = "," if index < len(cases) - 1 else ""
        lines.append("  " + json.dumps(case, ensure_ascii=False, separators=(",", ":")) + comma)
    lines.append(" ]")
    lines.append("}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def record():
    """Write the fixture from the CURRENT code. Run it only on the pre-split code."""
    cases, tables = run_all(CASES())
    write_fixture(FIXTURE, cases, tables)


# ---------------------------------------------------------------- case builders
def c(actor="A", follow=False, **query):
    return [actor, {key: str(value) for key, value in query.items()}, follow]


def CASES():
    cases = []

    def add(name, calls, options=None, setup=()):
        args = {"calls": [list(call) for call in calls]}
        if options:
            args["options"] = options
        if setup:
            args["setup"] = jsonable(list(setup))
        cases.append({"name": name, "args": jsonable(args)})

    long100 = "가" * 101
    # ---- input checks: every error, and which one wins when several are wrong
    add("validation_errors", [
        c("nobody"), c("student"),
        c(type="bogus"), c(ready="bogus"), c(standard=long100), c(duration="bogus"),
        c(device=long100), c(material=long100), c(review="bogus"), c(sort="bogus"),
        c(page_size="abc"), c(page_size=""),
        c(cursor="not json"), c(cursor="[1]"), c(cursor='{"x":1}'), c(cursor='{"p":"a"}'),
        c(cursor='{"p":["a"]}'), c(cursor='{"p":[1,2]}'), c(cursor='{"done":"p"}'),
        c(cursor='{"done":["z"]}'), c(cursor="null"),
        # several wrong at once: the first check in the function wins
        c(type="bogus", ready="bogus", sort="bogus", page_size="x", cursor="x"),
        c(ready="bogus", standard=long100, duration="bogus"),
        c(standard=long100, duration="bogus", review="bogus"),
        c(duration="bogus", device=long100, review="bogus"),
        c(device="ok", material=long100, review="bogus"),
        c(review="bogus", sort="bogus", page_size="x"),
        c(sort="bogus", page_size="x", cursor="x"),
        c(page_size="x", cursor="x"),
        # popular sort does not parse the cursor as JSON; it has its own check
        c(sort="popular", cursor="not-p"), c(sort="popular", cursor="p:abc"),
        c(sort="popular", type="bogus", cursor="zz"),
        # a cursor is checked after a class_material shortcut and not for it
        c(type="class_material", cursor="not json"), c(type="class_material", page_size="x"),
    ], {"popular": True})
    add("page_size_clamp", [
        c(type="problem", page_size=0), c(type="problem", page_size=-5), c(type="problem", page_size=1),
        c(type="problem", page_size=2), c(type="problem", page_size=999),
        c(type="problem", page_size=50), c(type="problem"), c(type="problem", page_size=10),
        c(type="class_material", page_size=0), c(type="class_material", page_size=1),
        c(type="class_material", page_size=500),
    ])
    # ---- types and runtimes
    add("types_and_runtimes", [
        c(page_size=50), c(type="all", page_size=50), c("B", page_size=50),
        c(type="problem", page_size=50), c(type="game", page_size=50),
        c(type="game", runtime="static", page_size=50), c(type="game", runtime="server", page_size=50),
        c(type="game", runtime="", page_size=50), c(type="game", runtime="builtin", page_size=50),
        c(type="game_content", page_size=50), c(type="game_content", runtime="static", page_size=50),
        c(type="all", runtime="static", page_size=50), c(type="all", runtime="server", page_size=50),
        c(type="class_material", page_size=50), c(type="class_material", q="분수"),
        c(type="class_material", subject="수학", page_size=1),
        c(type="problem", runtime="server", page_size=50),
    ])
    add("class_material_shortcut_without_service", [
        c(type="class_material"), c(type="class_material", page_size=1),
        c(type="all", page_size=50),
    ], {"materials": False})
    add("no_server_service", [
        c(type="game", page_size=50), c(type="game", runtime="server", page_size=50),
        c(type="all", page_size=50), c(type="game", page_size=4),
    ], {"server": False})
    # ---- filters
    add("filters_text", [
        c(q="상태 변화", page_size=50), c(q="분수", page_size=50), c(q="곱셈", page_size=50),
        c(q="증발", page_size=50), c(q="없는말", page_size=50), c(q="퀴즈", page_size=50),
        c(q="옛 문서", page_size=50), c(q="서버", page_size=50),
        c(subject="수학", page_size=50), c(subject="과학", page_size=50), c(subject="사회", page_size=50),
        c(grade="4학년", page_size=50), c(grade="6학년", page_size=50), c(grade="5", page_size=50),
        c(subject="수학", grade="4학년", q="분수", page_size=50),
        c(type="game_content", q="분수"), c(type="game_content", subject="수학"),
        c(type="game_content", grade="4학년"), c(type="game_content", q="없는말"),
        c(type="game", subject="과학", page_size=50), c(type="problem", subject="과학", page_size=50),
    ])
    add("filters_kind_specific", [
        c(category="수학", page_size=50), c(category="과학", page_size=50),
        c(category="서버", page_size=50), c(category="없음", page_size=50),
        c(type="game", category="게임", page_size=50), c(type="game_content", category="게임"),
        c(bundle="single", page_size=50), c(bundle="bundle", page_size=50),
        c(bundle="other", page_size=50), c(type="problem", bundle="bundle", page_size=50),
        c(qtype="essay", page_size=50), c(qtype="choice", page_size=50),
        c(qtype="bundle-mixed", page_size=50), c(type="problem", qtype="essay", page_size=50),
        c(type="game", qtype="essay", page_size=50), c(type="game", bundle="single", page_size=50),
        c(ready="ready", page_size=50), c(ready="source", page_size=50),
        c(type="game", ready="ready", page_size=50), c(type="game", ready="source", page_size=50),
        c(type="game", runtime="server", ready="ready", page_size=50),
        c(type="game", runtime="server", ready="source", page_size=50),
        c(type="game_content", ready="ready"), c(type="game_content", ready="source"),
        c(runtime="static", q="게임", page_size=50), c(runtime="server", q="서버", page_size=50),
        c(type="game", runtime="static", category="수학", subject="수학", page_size=50),
    ])
    add("filters_classroom_fit", [
        c(standard="2과03-01", page_size=50), c(standard="  2과03-01  ", page_size=50),
        c(standard="2과99", page_size=50), c(standard="2" + "과" * 98, page_size=50),
        c(duration="unknown", page_size=50), c(duration="under20", page_size=50),
        c(duration="20to40", page_size=50), c(duration="over40", page_size=50),
        c(device="태블릿", page_size=50), c(device="pc", page_size=50), c(device="unknown", page_size=50),
        c(device="없는기기", page_size=50), c(device="가" * 100, page_size=50),
        c(material="색연필", page_size=50), c(material="가위", page_size=50),
        c(material="unknown", page_size=50),
        c(review="reviewed", page_size=50), c(review="not_reviewed", page_size=50),
        c(review="unknown", page_size=50), c(review="pending_review", page_size=50),
        c(type="game", duration="under20", page_size=50), c(type="game", duration="20to40", page_size=50),
        c(type="game", device="PC", page_size=50), c(type="game", review="reviewed", page_size=50),
        c(type="game", review="unknown", page_size=50), c(type="game", runtime="server", review="unknown"),
        c(type="game_content", duration="unknown"), c(type="game_content", standard="x"),
        c(type="game_content", device="x"), c(type="game_content", review="reviewed"),
        c(type="problem", duration="under20", device="태블릿", material="색연필", standard="2과03-01",
          review="reviewed", page_size=50),
        c(type="problem", duration="under20", device="태블릿", review="reviewed", standard="2과03-01",
          material="가위", page_size=50),
        c(duration="over40", bundle="single", page_size=50), c(duration="under20", qtype="essay", page_size=50),
    ])
    # ---- the price/entitlement path of a row (payment info)
    add("priced_rows", [
        c("A", type="problem", page_size=50), c("B", type="problem", page_size=50),
        c("A", type="game", page_size=50),
    ], None, [
        ["problemShares", "p11", jsonable(problem_doc("p11", 5, title="가격 있는 문항",
                                                      test_price_krw=100000))],
        ["serverGameSubmissions", "s04", jsonable(server_doc(
            "s04", 6, title="가격 있는 서버 게임", marketplace_share={
                "status": "published", "package_hash": "a" * 64, "content_hash": "b" * 64,
                "version": "1.0.0", "description": "", "subject": "", "grade_band": "",
                "tags": [], "test_price_krw": 700, "search_blob": "가격있는서버게임"}))],
    ])
    # ---- paging to the end, mixing the four kinds
    add("paging_all_kinds", [
        c(follow=True, page_size=3), c(follow=True, page_size=1, type="problem"),
        c(follow=True, page_size=4, type="game"), c(follow=True, page_size=1, type="game_content"),
        c(follow=True, page_size=2, type="game", runtime="server"),
        c("B", follow=True, page_size=5), c(follow=True, page_size=2, subject="과학"),
        c(follow=True, page_size=3, ready="source"),
    ])
    add("paging_small_scan_batches", [
        c(follow=True, page_size=3), c(follow=True, page_size=2),
        c(follow=True, page_size=4, type="problem"), c(follow=True, page_size=3, type="game"),
        c(follow=True, page_size=3, type="game_content"),
        c(follow=True, page_size=5, q="합성"), c(follow=True, page_size=3, q="오래된"),
        c(follow=True, page_size=3, subject="사회"),
        c(follow=True, page_size=3, review="reviewed"), c(follow=True, page_size=3, duration="under20"),
        c(follow=True, page_size=3, q="없는말"),
    ], {"scan": 3})
    add("paging_scan_of_two_and_one", [
        c(follow=True, page_size=2), c(follow=True, page_size=1, type="problem"),
        c(follow=True, page_size=3, q="합성"), c(follow=True, page_size=1, q="오래된"),
    ], {"scan": 2})
    add("paging_scan_of_one", [
        c(follow=True, page_size=1), c(follow=True, page_size=2, q="오래된"),
    ], {"scan": 1})
    add("paging_scan_just_fits", [
        c(follow=True, page_size=5), c(follow=True, page_size=9, type="problem"),
        c(follow=True, page_size=4, type="game"),
    ], {"scan": 9})
    add("paging_ties_and_done", [
        # p01, p09, g01 and c02 share one published_at: the id decides the order; the game
        # content kind has two rows and runs out first
        c(follow=True, page_size=1, type="problem"), c(follow=True, page_size=1, runtime="static"),
        c(follow=True, page_size=2),
    ], None, [
        ["gameContentShares", "c03", jsonable(content_doc("c03", 38, status="withdrawn"))],
        ["gameContentShares", "c04", jsonable(content_doc("c04", 75, status="withdrawn"))],
        ["gameContentShares", "c02", jsonable(content_doc("c02", 10, title="타이 콘텐츠"))],
    ])
    add("paging_empty_world_and_all_filtered", [
        c(), c(type="problem"), c(type="game_content"), c(type="game"), c(follow=True, q="없는말"),
        c(follow=True, q="없는말", type="game"), c(follow=True, type="game_content", q="없는말"),
    ], {"scan": 2, "materials": False, "server": False})
    # ---- cursors: made by hand
    add("cursors_by_hand", [
        c(cursor='{"p":["2026-11-19T23:30:00+00:00","p03"]}', page_size=50),
        c(cursor='{"p":["2026-11-19T23:30:00+00:00","p03"],"g":["2026-11-19T23:30:00+00:00","g02"]}',
          page_size=50),
        c(cursor='{"s":["2026-11-19T23:30:00+00:00","s02"]}', page_size=50),
        c(cursor='{"c":["2026-11-19T23:30:00+00:00","c02"]}', page_size=50),
        c(cursor='{"p":null,"g":null,"s":null,"c":null}', page_size=50),
        c(cursor='{"c":null}', page_size=50),
        c(cursor='{"done":["p","g"]}', page_size=50),
        c(cursor='{"done":["p","g","s","c"]}', page_size=50),
        c(cursor='{"done":["p","g","s"],"c":["2026-11-19T23:30:00+00:00","c02"]}', page_size=50),
        c(cursor='{"done":["c"]}', page_size=50, type="game_content"),
        c(cursor='{"p":["2026-11-19T23:30:00+00:00","p03"]}', type="game_content", page_size=50),
        c(cursor='{"p":["2026-11-19T23:30:00+00:00","p03"]}', type="problem", page_size=2),
        c(cursor='{"p":["2026-11-19T23:30:00+00:00","p03"]}', type="all", qtype="essay", page_size=50),
        c(cursor='{"g":["2026-11-19T23:30:00+00:00","g02"]}', type="game", page_size=3),
        c(cursor='{"s":["2026-11-19T23:30:00+00:00","s02"]}', type="game", runtime="server"),
        c(cursor='{"s":["2026-11-19T23:30:00+00:00","s02"],"done":["g"]}', type="game"),
        c(cursor='{"done":["g"]}', type="game", runtime="static"),
        c(cursor='{"p":["2026-11-19T20:00:00+00:00","p10"]}', page_size=2, type="problem"),
        c(follow=True, page_size=2, cursor='{"done":["p"]}'),
        c(follow=True, page_size=2, cursor='{"done":["p","c"],"g":["2026-11-19T23:30:00+00:00","g02"]}'),
        # the same cursor with the no-content slot: stays without content rows
        c(follow=True, page_size=2, cursor='{"p":["2026-11-19T23:59:00+00:00","p00"]}', type="all"),
        c(follow=True, page_size=2, cursor='{"p":["2026-11-19T23:59:00+00:00","p00"]}',
          type="game_content"),
    ])
    # ---- the first page: built-in games and class materials
    add("builtin_games_first_page", [
        c(type="game"), c(type="game", page_size=1), c("B", type="game", page_size=50),
        c(type="all", page_size=50), c(type="problem"), c(type="game_content"),
        c(type="game", cursor='{"g":["2026-11-19T23:30:00+00:00","g02"]}'),
        c(type="game", cursor='{"done":["g"]}'), c(type="game", qtype="essay"),
        c(type="game", bundle="single"), c(type="game", standard="x"), c(type="game", duration="unknown"),
        c(type="game", device="x"), c(type="game", material="x"), c(type="game", review="unknown"),
        c(type="game", runtime="static"), c(type="game", runtime="server"),
        c(type="game", category="게임"), c(type="game", category="수학"), c(type="game", q="서랍"),
        c(type="game", q="기본 제공"), c(type="game", subject="수학"), c(type="game", grade="4학년"),
        c(type="game", ready="ready"), c(type="game", ready="source"),
        c(type="all", q="분수"), c(type="all", q="퀴즈"), c(type="all", runtime="static", q="서랍"),
        c(type="game", sort="popular"),
    ], {"popular": True})
    add("class_materials_in_all", [
        c(), c(page_size=50), c(page_size=2), c(page_size=1), c("B", page_size=50),
        c(q="분수", page_size=50), c(subject="수학", page_size=50), c(type="all", q="합성 자료"),
        c(type="all", cursor='{"p":["2026-11-19T23:30:00+00:00","p03"]}', page_size=50),
        c(type="all", cursor='{"g":["2026-11-19T23:30:00+00:00","g02"]}', page_size=50),
        c(type="all", cursor='{"s":["2026-11-19T23:30:00+00:00","s02"]}', page_size=50),
        c(type="all", cursor='{"c":["2026-11-19T23:30:00+00:00","c02"]}', page_size=50),
        c(type="all", cursor='{"done":["p","g"]}', page_size=50),
        c(type="all", cursor='{"p":null,"g":null}', page_size=50),
        c(type="problem", page_size=50), c(type="game", page_size=50), c(type="game_content", page_size=50),
        c(type="all", runtime="static", page_size=50), c(type="all", qtype="essay", page_size=50),
        c(follow=True, page_size=3), c(follow=True, page_size=2, q="분수"),
    ])
    # ---- popular sort: what popular_accepts takes and drops
    add("popular_accepts", [
        c(sort="popular"), c(sort="popular", page_size=3), c("B", sort="popular", page_size=50),
        c(sort="popular", page_size=50, type="problem"), c(sort="popular", page_size=50, type="game"),
        c(sort="popular", page_size=50, type="game", runtime="static"),
        c(sort="popular", page_size=50, type="game", runtime="server"),
        c(sort="popular", page_size=50, type="game_content"),
        c(sort="popular", page_size=50, type="class_material"),
        c(sort="popular", page_size=50, type="all", runtime="static"),
        c(sort="popular", page_size=50, type="all", runtime="server"),
        c(sort="popular", page_size=50, qtype="essay"), c(sort="popular", page_size=50, bundle="single"),
        c(sort="popular", page_size=50, bundle="bundle"),
        c(sort="popular", page_size=50, duration="under20"), c(sort="popular", page_size=50, review="reviewed"),
        c(sort="popular", page_size=50, standard="2과03-01"), c(sort="popular", page_size=50, device="x"),
        c(sort="popular", page_size=50, category="수학"), c(sort="popular", page_size=50, ready="ready"),
        c(sort="popular", page_size=50, ready="source"), c(sort="popular", page_size=50, subject="수학"),
        c(sort="popular", page_size=50, grade="4학년"), c(sort="popular", page_size=50, q="분수"),
        c(sort="popular", page_size=50, q="합성"), c(sort="popular", page_size=50, q="없는말"),
        c(sort="popular", page_size=50, type="class_material", q="분수"),
        c(sort="popular", page_size=50, type="game_content", q="퀴즈"),
        c(sort="popular", page_size=50, type="game_content", category="x"),
        c(sort="popular", page_size=50, type="game_content", runtime="static"),
        c(sort="popular", page_size=50, type="game_content", ready="ready"),
        c(sort="popular", page_size=50, type="game_content", duration="unknown"),
        c(sort="popular", page_size=50, type="game_content", qtype="x"),
        c(sort="popular", page_size=50, type="game_content", bundle="single"),
        c(sort="popular", follow=True, page_size=2), c(sort="popular", follow=True, page_size=4, type="game"),
        c(sort="popular", cursor="p:3", page_size=2), c(sort="popular", cursor="p:99", page_size=2),
    ], {"popular": True})
    add("popular_accepts_without_optional_services", [
        c(sort="popular", page_size=50), c(sort="popular", type="class_material", page_size=50),
        c(sort="popular", type="game", runtime="server", page_size=50),
        c(sort="popular", type="game", page_size=50),
    ], {"popular": True, "materials": False, "server": False})
    add("popular_counts_recomputed", [
        c(sort="popular", page_size=50), c(sort="popular", page_size=50, type="game"),
    ], None, [
        ["marketplaceUsage", "u1", {"kind": "problem", "share_id": "p01", "teacher_id": "t_a",
                                    "last_used_at": {"$dt": "2026-11-20T00:00:00+00:00"}}],
        ["marketplaceUsage", "u2", {"kind": "problem", "share_id": "p01", "teacher_id": "t_b",
                                    "last_used_at": {"$dt": "2026-11-20T01:00:00+00:00"}}],
        ["marketplaceUsage", "u3", {"kind": "game", "share_id": "g01", "teacher_id": "t_a",
                                    "last_used_at": {"$dt": "2026-11-19T01:00:00+00:00"}}],
        ["marketplaceUsage", "u4", {"kind": "class_material", "share_id": "m01", "teacher_id": "t_c",
                                    "last_used_at": {"$dt": "2026-11-19T02:00:00+00:00"}}],
    ])
    return cases
