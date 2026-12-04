"""Retention deletion preview vs. execution: answer versions without an answer id or answer document.

EvaluationMaterialsService.preview_retention_deletion must pick the answers to delete the way
execute_retention_deletion does (cloud/evaluation_materials.py, _retention_expired_versions and
_retention_related_records):

* an expired version whose ``answer_id`` is missing or empty links to no answer;
* an answer with no surviving version is a target only when its ``answers`` document exists
  (surviving version query first, then the answer document get).

Otherwise the preview fails with TypeError (None in the sorted answer ids of the preview hash),
or its hash never matches the execution and every deletion is refused with 409 PREVIEW_MISMATCH.

The worlds, in-memory Firestore/Storage fakes, recording wrappers, clock and payload come from
tests/golden_retention_deletion_cloud.py and are used unchanged (WORLDS and LOOP_HEADERS are only
extended for the duration of a call with mock.patch).

Normal worlds stay the same. tests/fixtures/retention_preview_o10.json holds, for each normal world,
the whole preview result and the list of storage reads the preview made, recorded from the code
before the fix (commit e4b9cb3b). After the fix the result must be identical, and the read list
must be the recorded one plus exactly one ``answers`` document get per orphan candidate, right
after that answer's surviving version query. Set iteration order is removed the same way as in
the golden harness (each pass of a set-ordered loop is a group of sorted iterations).

O26 (2026-12-04): the preview counts only media whose ``answerMedia`` document exists, as the
deletion does. So the read list also gains one ``answerMedia`` get per unshared expired media,
right before that media's transcript query, and ``expired_media_count`` differs from the
recording in the worlds of MEDIA_COUNT_AFTER_O26 (every other key, the hash included, is unchanged).

Regenerate the fixture ONLY from the pre-fix source, from the repository root, with one line
(record() loads ``git show e4b9cb3b:cloud/evaluation_materials.py`` into the module in memory):

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from test_retention_preview_orphans import record; record()"

Synthetic data only; no emulator, network or real account. The clock is fixed only inside the calls.
"""
import ast
import json
import linecache
import os
import re
import subprocess
import sys
import unittest
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
for _path in (ROOT, TESTS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import golden_retention_deletion_cloud as golden  # noqa: E402
from cloud import evaluation_materials as em  # noqa: E402

FIXTURE = Path(TESTS) / "fixtures" / "retention_preview_o10.json"
PRE_FIX_REV = "e4b9cb3b"
OLD = golden.OLD
RECENT = golden.RECENT

PREVIEW_LOOP_HEADERS = golden.LOOP_HEADERS + (
    "for mid in expired_media:",
    "for mid in truly_expired_media:",
    "for ans_id in distinct_answers:",
)
ORPHAN_LOOP = "for ans_id in distinct_answers:"
SURVIVING_QUERY = re.compile(r"^fs\.stream answerVersions \[answer_id==(.*)\] -> \[(.*)\]$")
MEDIA_LOOP = "for mid in truly_expired_media:"
MEDIA_TRANSCRIPT_QUERY = re.compile(r"^fs\.stream answerTranscripts \[media_id==(.*)\] -> \[.*\]$")

# O26 (2026-12-04): the preview counts only media whose answerMedia document exists, as the
# deletion does. The recording (pre-fix code) counted every unshared media id. Worlds whose
# count therefore differs from the recording, with the corrected value:
MEDIA_COUNT_AFTER_O26 = {"full_without_orphans": 1}   # m3 is linked by avm4 (v4) but has no answerMedia document

# Preview count -> execution result count, for the targets both sides count the same way.
COUNT_PAIRS = (
    ("expired_versions_count", "deleted_versions_count"),
    ("expired_answers_count", "deleted_answers_count"),
    ("expired_transcripts_count", "deleted_transcripts_count"),
    ("expired_gradings_count", "deleted_gradings_count"),
    ("expired_deliberations_count", "deleted_deliberations_count"),
    ("expired_version_media_count", "deleted_version_media_count"),
    ("expired_ai_authoring_jobs_count", "deleted_ai_authoring_jobs_count"),
)


# ---------------------------------------------------------------- worlds
def _put(db, collection, doc_id, data):
    db.collection(collection).document(doc_id).set(data)


def _version(db, vid, answer_id, saved_at, assignment="a1", key=True):
    row = {"id": vid, "assignment_id": assignment, "saved_at": saved_at, "text": "합성 버전 " + vid}
    if key:
        row["answer_id"] = answer_id
    _put(db, "answerVersions", vid, row)


def seed_missing_only(db, media):
    """One expired version, no answer_id key at all."""
    _put(db, "assignments", "a1", {"class_id": "c1"})
    _version(db, "v1", None, OLD, key=False)
    _put(db, "gradingResults", "g1", {"answer_version_id": "v1"})


def seed_missing_mixed(db, media):
    """Normal answers plus expired versions whose answer_id is missing or empty.

    Expired: v1 (ans1), v2 (ans2), v4 (no key), v5 (""). ans2 keeps v3. Targets: versions 4,
    answers 1 (ans1), gradings 3 (g1, g4, g5), version media 2, transcripts 1.
    """
    _put(db, "assignments", "a1", {"class_id": "c1"})
    for ans in ("ans1", "ans2"):
        _put(db, "answers", ans, {"assignment_id": "a1", "text": "합성 답안"})
    _version(db, "v1", "ans1", OLD)
    _version(db, "v2", "ans2", OLD)
    _version(db, "v3", "ans2", RECENT)
    _version(db, "v4", None, OLD, key=False)
    _version(db, "v5", "", OLD)
    for gid, vid in (("g1", "v1"), ("g3", "v3"), ("g4", "v4"), ("g5", "v5")):
        _put(db, "gradingResults", gid, {"answer_version_id": vid})
    _put(db, "answerVersionMedia", "avm4", {"version_id": "v4"})
    _put(db, "answerVersionMedia", "avm5", {"version_id": "v5"})
    _put(db, "answerTranscripts", "tr4", {"version_id": "v4", "media_id": None})


def seed_orphan_version(db, media):
    """An expired version whose answers document is missing (ans-gone), next to a normal answer.

    Expired: v1 (ans1, its only version), v2 (ans-gone), v3 (ans-gone). Targets: versions 3,
    answers 1 (ans1), gradings 2 (g1, g2). ans3 keeps its recent version.
    """
    _put(db, "assignments", "a1", {"class_id": "c1"})
    _put(db, "answers", "ans1", {"assignment_id": "a1"})
    _put(db, "answers", "ans3", {"assignment_id": "a1"})
    _version(db, "v1", "ans1", OLD)
    _version(db, "v2", "ans-gone", OLD)
    _version(db, "v3", "ans-gone", OLD)
    _version(db, "v4", "ans3", RECENT)
    _put(db, "gradingResults", "g1", {"answer_version_id": "v1"})
    _put(db, "gradingResults", "g2", {"answer_version_id": "v2"})


def seed_orphan_surviving(db, media):
    """Answer document missing, but the same answer_id still has a recent version: not a target.

    ans1 is kept by its recent version, so no answer is an orphan candidate here and the
    preview reads exactly the same before and after the fix.
    """
    _put(db, "assignments", "a1", {"class_id": "c1"})
    _put(db, "answers", "ans1", {"assignment_id": "a1"})
    _version(db, "v1", "ans1", OLD)
    _version(db, "v4", "ans1", RECENT)
    _version(db, "v2", "ans-gone", OLD)
    _version(db, "v3", "ans-gone", RECENT)


def seed_full_without_orphans(db, media):
    """The golden ``full`` world without its two broken versions (v5: answer missing, v6: no answer id)."""
    golden.seed_full(db, media)
    for path in ("answerVersions/v5", "answerVersions/v6"):
        db.data.pop(path)


def seed_empty_answer_doc(db, media):
    """The answers document exists but is empty ({}); its only version is expired: still a target."""
    _put(db, "assignments", "a1", {"class_id": "c1"})
    _put(db, "answers", "ans-empty", {})
    _version(db, "v1", "ans-empty", OLD)


# The cutoff exactly as preview_retention_deletion and _retention_deletion_approval compute it
# (cloud/evaluation_materials.py: cutoff_sec = time.time() - (days * 86400); cutoff_iso = ...isoformat()),
# with the golden fixed clock and the 30 day policy of golden.seed_base.
CUTOFF_DAYS = 30
CUTOFF_SEC = golden.FIXED_TS - (CUTOFF_DAYS * 86400)
CUTOFF_ISO = datetime.fromtimestamp(CUTOFF_SEC, timezone.utc).isoformat()
JUST_BEFORE_CUTOFF_ISO = datetime.fromtimestamp(CUTOFF_SEC - 1, timezone.utc).isoformat()


def seed_cutoff_boundary(db, media):
    """v-edge saved exactly at the cutoff (kept: the rule is saved_at < cutoff); v-early one second before."""
    _put(db, "assignments", "a1", {"class_id": "c1"})
    _put(db, "answers", "ans-edge", {"assignment_id": "a1"})
    _put(db, "answers", "ans-early", {"assignment_id": "a1"})
    _version(db, "v-edge", "ans-edge", CUTOFF_ISO)
    _version(db, "v-early", "ans-early", JUST_BEFORE_CUTOFF_ISO)


def seed_orphan_only(db, media):
    """Only expired versions whose answers documents are missing; no normal answer at all."""
    _put(db, "assignments", "a1", {"class_id": "c1"})
    _version(db, "v1", "ans-gone", OLD)
    _version(db, "v2", "ans-gone-2", OLD)
    _put(db, "gradingResults", "g1", {"answer_version_id": "v1"})


def seed_multi_expired_one_answer(db, media):
    """One answer document with two expired versions and no surviving one."""
    _put(db, "assignments", "a1", {"class_id": "c1"})
    _put(db, "answers", "ans1", {"assignment_id": "a1"})
    _version(db, "v1", "ans1", OLD)
    _version(db, "v2", "ans1", OLD)


EXTRA_WORLDS = {
    "o10_empty_answer_doc": seed_empty_answer_doc,
    "o10_cutoff_boundary": seed_cutoff_boundary,
    "o10_orphan_only": seed_orphan_only,
    "o10_multi_expired_one_answer": seed_multi_expired_one_answer,
    "o10_missing_only": seed_missing_only,
    "o10_missing_mixed": seed_missing_mixed,
    "o10_orphan_version": seed_orphan_version,
    "o10_orphan_surviving": seed_orphan_surviving,
    "o10_full_without_orphans": seed_full_without_orphans,
}

# Normal worlds of the invariant test (golden worlds and base settings, reused).
NORMAL_WORLDS = {
    "distinct": dict(world="distinct"),
    "full_without_orphans": dict(world="o10_full_without_orphans"),
    "single": dict(world="single"),
    "held": dict(world="held"),
    "nothing": dict(world="nothing"),
    "policy_not_approved": dict(world="single", base=dict(policy_status="confirmed")),
    "policy_missing": dict(world="single", base=dict(policy_status=None)),
    "days_zero": dict(world="single", base=dict(days=0)),
    "days_negative": dict(world="single", base=dict(days=-5)),
    "days_absent": dict(world="single", base=dict(days="absent")),
}
# Recorded too, compared exactly (no orphan candidate, so no extra read either).
UNCHANGED_WORLDS = dict(NORMAL_WORLDS, orphan_with_surviving_version=dict(world="o10_orphan_surviving"))


@contextmanager
def harness():
    with mock.patch.dict(golden.WORLDS, EXTRA_WORLDS), \
            mock.patch.object(golden, "LOOP_HEADERS", PREVIEW_LOOP_HEADERS):
        yield


def run_preview(spec, recorded=False):
    """Preview in a fresh world. Returns (normalized result, normalized read list or None)."""
    with harness():
        rec = golden.Recorder()
        service, _db, _media, _buckets = golden.build(spec, rec)
        with golden.patched_module(golden._Uuid()):
            if not recorded:
                return golden.normalize(service.preview_retention_deletion(golden.TEACHER, "c1")), None
            rec.active = True
            previous = sys.gettrace()
            sys.settrace(golden._make_tracer(rec))
            try:
                result = service.preview_retention_deletion(golden.TEACHER, "c1")
            finally:
                sys.settrace(previous)
                rec.active = False
        return golden.normalize(result), golden.normalize_log(rec.log)


def run_execute(spec, preview_hash):
    """Execute once in a fresh world with the given hash (approval values as in the golden cases)."""
    spec = dict(spec, payload=golden._payload(preview_hash=preview_hash))
    with harness():
        record, _rec = golden.run_case(spec)
    return record


def removed_docs(record):
    """Ids (collection/doc) of every Firestore document the execution removed."""
    return sorted(key[len("doc:"):] for key in record["diff"]["removed"] if key.startswith("doc:"))


def seeded_media_docs(spec):
    """Ids of the answerMedia documents the world of ``spec`` is seeded with."""
    with harness():
        _service, db, _media, _buckets = golden.build(spec, golden.Recorder())
    prefix = "answerMedia/"
    return {path[len(prefix):] for path in db.data if path.startswith(prefix)}


def expected_reads_after_fix(result, calls, media_docs=frozenset()):
    """Recorded reads plus one answers get per orphan candidate, right after its surviving query,
    and (O26) one answerMedia get per unshared expired media, right before its transcript query
    (``media_docs``: the answerMedia document ids the world holds)."""
    v_ids = {row["version_id"] for row in result.get("details", [])}
    out = []
    for item in calls:
        if isinstance(item, dict) and item["loop"] == MEDIA_LOOP:
            iterations = []
            for iteration in item["iterations"]:
                match = MEDIA_TRANSCRIPT_QUERY.match(iteration[0]) if iteration else None
                if match is None or len(iteration) != 1:
                    raise AssertionError(f"unexpected media loop iteration {iteration!r}")
                mid = ast.literal_eval(match.group(1))
                state = "exists" if mid in media_docs else "missing"
                iterations.append([f"fs.get answerMedia/{mid} -> {state}"] + list(iteration))
            out.append(dict(item, iterations=sorted(iterations, key=golden._canon)))
        elif isinstance(item, dict) and item["loop"] == ORPHAN_LOOP:
            iterations = []
            for iteration in item["iterations"]:
                iteration = list(iteration)
                match = SURVIVING_QUERY.match(iteration[0]) if iteration else None
                if match is None or len(iteration) != 1:
                    raise AssertionError(f"unexpected orphan loop iteration {iteration!r}")
                ans_id = ast.literal_eval(match.group(1))
                returned = [vid for vid in match.group(2).split(",") if vid]
                if all(vid in v_ids for vid in returned):
                    iteration.append(f"fs.get answers/{ans_id} -> exists")
                iterations.append(iteration)
            group = dict(item, iterations=sorted(iterations, key=golden._canon))
            out.append(group)
        else:
            out.append(item)
    return out


# ---------------------------------------------------------------- recording (pre-fix code only)
@contextmanager
def source_loaded(source, filename):
    """Run cloud.evaluation_materials from ``source`` (in memory) inside the block, then restore it."""
    saved = dict(em.__dict__)
    lines = source.splitlines(True)
    linecache.cache[filename] = (len(source), None, lines, filename)
    golden.TARGET_FILES.add(filename)
    try:
        exec(compile(source, filename, "exec"), em.__dict__)
        yield
    finally:
        em.__dict__.clear()
        em.__dict__.update(saved)
        golden.TARGET_FILES.discard(filename)


def build_recording():
    worlds = {}
    for name, spec in UNCHANGED_WORLDS.items():
        result, calls = run_preview(spec, recorded=True)
        worlds[name] = {"spec": spec, "result": result, "calls": calls}
    return {"source": f"{PRE_FIX_REV}:cloud/evaluation_materials.py", "worlds": worlds}


def record():
    source = subprocess.run(["git", "show", f"{PRE_FIX_REV}:cloud/evaluation_materials.py"], cwd=ROOT,
                            check=True, capture_output=True).stdout.decode("utf-8")
    with source_loaded(source, f"<{PRE_FIX_REV}>/cloud/evaluation_materials.py"):
        data = build_recording()
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {FIXTURE} ({FIXTURE.stat().st_size} bytes); worlds={sorted(data['worlds'])}")


def load_fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- tests
class PreviewMissingAnswerIdTests(unittest.TestCase):
    maxDiff = None

    def assertNoBlankAnswerReads(self, calls, answer_gets):
        """No version query or answer get for a missing or empty answer id; only the expected answer gets."""
        entries = golden.flatten(calls)
        blank = [entry for entry in entries if "[answer_id==None]" in entry or "[answer_id=='']" in entry]
        self.assertEqual(blank, [])
        self.assertEqual(sorted(entry for entry in entries if entry.startswith("fs.get answers/")), answer_gets)

    def test_preview_missing_answer_id_only(self):
        result, calls = run_preview(dict(world="o10_missing_only"), recorded=True)
        self.assertTrue(result["can_execute"])
        self.assertEqual(result["expired_versions_count"], 1)
        self.assertEqual(result["expired_answers_count"], 0)
        self.assertEqual(result["expired_gradings_count"], 1)
        self.assertNoBlankAnswerReads(calls, [])

    def test_preview_missing_answer_id_mixed(self):
        result, calls = run_preview(dict(world="o10_missing_mixed"), recorded=True)
        self.assertTrue(result["can_execute"])
        self.assertEqual(sorted(row["version_id"] for row in result["details"]), ["v1", "v2", "v4", "v5"])
        self.assertEqual(result["expired_versions_count"], 4)
        self.assertEqual(result["expired_answers_count"], 1)
        self.assertEqual(result["expired_gradings_count"], 3)
        self.assertEqual(result["expired_version_media_count"], 2)
        self.assertEqual(result["expired_transcripts_count"], 1)
        self.assertNoBlankAnswerReads(calls, ["fs.get answers/ans1 -> exists"])

    def test_roundtrip_missing_answer_id(self):
        spec = dict(world="o10_missing_mixed")
        preview, _ = run_preview(spec)
        record = run_execute(spec, preview["preview_hash"])
        self.assertIn("result", record["outcome"], record["outcome"])
        result = record["outcome"]["result"]
        self.assertEqual(result["status"], "executed")
        for preview_key, result_key in COUNT_PAIRS:
            with self.subTest(count=preview_key):
                self.assertEqual(result[result_key], preview[preview_key])
        self.assertEqual(result["deleted_answers_count"], 1)
        self.assertIn("doc:answers/ans1", record["diff"]["removed"])
        self.assertNotIn("doc:answers/ans2", record["diff"]["removed"])
        self.assertEqual(removed_docs(record), sorted([
            "answerVersions/v1", "answerVersions/v2", "answerVersions/v4", "answerVersions/v5", "answers/ans1",
            "gradingResults/g1", "gradingResults/g4", "gradingResults/g5",
            "answerVersionMedia/avm4", "answerVersionMedia/avm5", "answerTranscripts/tr4"]))


class PreviewOrphanVersionTests(unittest.TestCase):
    maxDiff = None

    def test_roundtrip_orphan_version(self):
        spec = dict(world="o10_orphan_version")
        preview, _ = run_preview(spec)
        record = run_execute(spec, preview["preview_hash"])
        self.assertIn("result", record["outcome"], record["outcome"])
        result = record["outcome"]["result"]
        self.assertEqual(result["status"], "executed")
        removed_answers = sorted(key for key in record["diff"]["removed"] if key.startswith("doc:answers/"))
        self.assertEqual(removed_answers, ["doc:answers/ans1"])
        self.assertEqual(preview["expired_answers_count"], len(removed_answers))
        for preview_key, result_key in COUNT_PAIRS:
            with self.subTest(count=preview_key):
                self.assertEqual(result[result_key], preview[preview_key])
        self.assertEqual(preview["expired_versions_count"], 3)
        self.assertEqual(removed_docs(record), sorted([
            "answerVersions/v1", "answerVersions/v2", "answerVersions/v3", "answers/ans1",
            "gradingResults/g1", "gradingResults/g2"]))

    def test_orphan_with_surviving_version(self):
        expected = load_fixture()["worlds"]["orphan_with_surviving_version"]
        spec = dict(world="o10_orphan_surviving")
        result, calls = run_preview(spec, recorded=True)
        self.assertEqual(result, expected["result"])
        self.assertEqual(calls, expected["calls"])
        self.assertEqual(result["expired_versions_count"], 2)
        self.assertEqual(result["expired_answers_count"], 0)
        self.assertFalse(any(entry.startswith("fs.get answers/") for entry in golden.flatten(calls)))
        record = run_execute(spec, result["preview_hash"])
        self.assertIn("result", record["outcome"], record["outcome"])
        self.assertEqual(record["outcome"]["result"]["deleted_versions_count"], 2)
        self.assertEqual(record["outcome"]["result"]["deleted_answers_count"], 0)
        self.assertNotIn("doc:answerVersions/v3", record["diff"]["removed"])
        self.assertNotIn("doc:answers/ans1", record["diff"]["removed"])
        self.assertEqual(removed_docs(record), ["answerVersions/v1", "answerVersions/v2"])

    def roundtrip(self, world):
        """Preview, then execute with its hash. Returns (preview, read list, execution record)."""
        spec = dict(world=world)
        preview, calls = run_preview(spec, recorded=True)
        record = run_execute(spec, preview["preview_hash"])
        self.assertIn("result", record["outcome"], record["outcome"])
        self.assertEqual(record["outcome"]["result"]["status"], "executed")
        for preview_key, result_key in COUNT_PAIRS:
            with self.subTest(count=preview_key):
                self.assertEqual(record["outcome"]["result"][result_key], preview[preview_key])
        return preview, calls, record

    def test_empty_answer_doc(self):
        preview, calls, record = self.roundtrip("o10_empty_answer_doc")
        self.assertEqual(preview["expired_answers_count"], 1)
        self.assertEqual(preview["expired_versions_count"], 1)
        self.assertEqual(removed_docs(record), ["answerVersions/v1", "answers/ans-empty"])

    def test_cutoff_boundary(self):
        preview, calls, record = self.roundtrip("o10_cutoff_boundary")
        self.assertEqual(preview["cutoff_date"], CUTOFF_ISO)
        self.assertEqual([row["version_id"] for row in preview["details"]], ["v-early"])
        self.assertEqual(preview["expired_versions_count"], 1)
        self.assertEqual(preview["expired_answers_count"], 1)
        self.assertEqual(removed_docs(record), ["answerVersions/v-early", "answers/ans-early"])

    def test_orphan_only(self):
        preview, calls, record = self.roundtrip("o10_orphan_only")
        self.assertEqual(preview["expired_answers_count"], 0)
        self.assertEqual(preview["expired_versions_count"], 2)
        self.assertEqual(record["outcome"]["result"]["deleted_answers_count"], 0)
        self.assertEqual(removed_docs(record), ["answerVersions/v1", "answerVersions/v2", "gradingResults/g1"])

    def test_multi_expired_one_answer(self):
        preview, calls, record = self.roundtrip("o10_multi_expired_one_answer")
        self.assertEqual(preview["expired_answers_count"], 1)
        self.assertEqual(preview["expired_versions_count"], 2)
        gets = [entry for entry in golden.flatten(calls) if entry.startswith("fs.get answers/")]
        self.assertEqual(gets, ["fs.get answers/ans1 -> exists"])
        self.assertEqual(removed_docs(record), ["answerVersions/v1", "answerVersions/v2", "answers/ans1"])


class NormalWorldsUnchangedTests(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.expected = load_fixture()["worlds"]
        cls.actual = {name: run_preview(spec, recorded=True) for name, spec in NORMAL_WORLDS.items()}

    def test_world_names_match(self):
        self.assertEqual(sorted(self.expected), sorted(UNCHANGED_WORLDS))
        for name, spec in NORMAL_WORLDS.items():
            self.assertEqual(self.expected[name]["spec"], golden.jsonable(spec))

    def test_normal_worlds_unchanged(self):
        """The whole preview result (hash included) is identical to the pre-fix recording,
        except expired_media_count in the worlds of MEDIA_COUNT_AFTER_O26."""
        for name in NORMAL_WORLDS:
            with self.subTest(world=name):
                want = dict(self.expected[name]["result"])
                if name in MEDIA_COUNT_AFTER_O26:
                    want["expired_media_count"] = MEDIA_COUNT_AFTER_O26[name]
                self.assertEqual(self.actual[name][0], want)

    def test_media_count_table_differs_from_recording(self):
        """Every corrected world is a normal world whose recorded count differs (else drop it)."""
        for name, count in MEDIA_COUNT_AFTER_O26.items():
            with self.subTest(world=name):
                self.assertIn(name, NORMAL_WORLDS)
                self.assertNotEqual(self.expected[name]["result"]["expired_media_count"], count)

    def test_normal_worlds_media_count_matches_execution(self):
        """In every executable normal world the preview media count is what the deletion deletes,
        and the corrected values of MEDIA_COUNT_AFTER_O26 are those execution counts."""
        executed = 0
        for name, spec in NORMAL_WORLDS.items():
            preview = self.actual[name][0]
            if not preview.get("can_execute"):
                continue
            with self.subTest(world=name):
                record = run_execute(spec, preview["preview_hash"])
                self.assertIn("result", record["outcome"], record["outcome"])
                deleted = record["outcome"]["result"]["deleted_media_count"]
                self.assertEqual(preview["expired_media_count"], deleted)
                if name in MEDIA_COUNT_AFTER_O26:
                    self.assertEqual(MEDIA_COUNT_AFTER_O26[name], deleted)
                executed += 1
        self.assertGreater(executed, 0)

    def test_normal_worlds_reads_gain_only_answer_gets(self):
        """Reads are the pre-fix ones plus one answers get per orphan candidate, after its version query,
        and (O26) one answerMedia get per unshared expired media, before its transcript query."""
        added = 0
        for name, spec in NORMAL_WORLDS.items():
            with self.subTest(world=name):
                want = expected_reads_after_fix(self.expected[name]["result"], self.expected[name]["calls"],
                                                seeded_media_docs(spec))
                added += len(golden.flatten(want)) - len(golden.flatten(self.expected[name]["calls"]))
                self.assertEqual(self.actual[name][1], want)
        self.assertGreater(added, 0)


if __name__ == "__main__":
    unittest.main()
