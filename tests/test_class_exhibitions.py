"""EXHIBIT: yearly class exhibitions. Synthetic data only; no network, accounts or storage."""
from datetime import datetime, timezone
import base64
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT, ROOT / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from cloud.identity import IdentityError  # noqa: E402
from cloud import class_exhibitions as EX  # noqa: E402
from cloud import class_showcase as showcase_module  # noqa: E402
from cloud.learning_extensions import READ_ACTIONS, WRITE_ACTIONS, COLLECTIONS  # noqa: E402
from cloud.learning_routes import dispatch_learning_route  # noqa: E402
import test_class_showcase as T  # noqa: E402
FakeHandler, png_bytes, pptx_bytes = T.FakeHandler, T.png_bytes, T.pptx_bytes


def webp_bytes(size=64):
    return b"RIFF" + (size - 8).to_bytes(4, "little") + b"WEBP" + b"VP8 " + b"\x00" * max(0, size - 16)


def b64(data):
    return base64.b64encode(data).decode()


class ExhibitionBase(unittest.TestCase):
    """Shared setUp and helpers (no tests of its own)."""

    def setUp(self):
        T.TestClassShowcase.setUp(self)
        # The SHOW-era default exhibition and save shim from the shared setUp would interfere; use a plain service.
        self.db.collection("classExhibitions").document(self.default_exhibition_id).delete()
        self.service = showcase_module.ClassShowcaseService(self.identity)
        self.svc = self.service
        self.ex = self.service.exhibitions
        self.le_service.showcase = self.svc
        self.save_item = self.svc.save_showcase_item

    # -- helpers ---------------------------------------------------------------
    def error(self, fn, *args, **kwargs):
        with self.assertRaises(IdentityError) as ctx:
            fn(*args, **kwargs)
        return ctx.exception

    def make(self, title="봄을 그리다", status="draft", **extra):
        row = self.ex.save_exhibition(self.teacher_actor, {"class_id": self.class_id, "title": title,
                                                           "theme": "green", **extra})
        if status != "draft":
            self.ex.update_status(self.teacher_actor, {"class_id": self.class_id, "exhibition_id": row["id"],
                                                       "status": status})
        return row["id"]

    def work(self, exhibition_id, status="published", media_ids=(), **extra):
        return self.save_item(self.teacher_actor, {
            "class_id": self.class_id, "author_kind": "teacher", "title": "선생님 작품", "content_text": "본문",
            "status": status, "exhibition_id": exhibition_id, "upload_media_ids": list(media_ids), **extra})["id"]

    def set_status(self, exhibition_id, value):
        return self.ex.update_status(self.teacher_actor, {"class_id": self.class_id, "exhibition_id": exhibition_id,
                                                          "status": value})

    def ids(self, rows):
        return [row["id"] for row in rows]

    def student_list(self):
        return self.ex.list_exhibitions(self.stu2_actor, self.class_id)


class ExhibitionTests(ExhibitionBase):
    # -- 1: create / validate -----------------------------------------------------
    def test_teacher_creates_draft_and_validates_fields(self):
        row = self.ex.save_exhibition(self.teacher_actor, {
            "class_id": self.class_id, "title": " 봄을 그리다 ", "description": "설명", "starts_on": "2026-03-02",
            "ends_on": "2026-03-31", "theme": "pink"})
        self.assertEqual((row["status"], row["title"], row["month_label"], row["theme"]), ("draft", "봄을 그리다", "3월", "pink"))
        stored = self.db.collection("classExhibitions").document(row["id"]).get().to_dict()
        self.assertEqual((stored["class_id"], stored["created_by"], stored["cover_media_id"]),
                         (self.class_id, self.teacher_id, None))
        base = {"class_id": self.class_id, "title": "제목", "theme": "blue"}
        for bad, code in (({"title": ""}, "INVALID_REQUEST"), ({"title": "가" * 41}, "INVALID_REQUEST"),
                          ({"description": "가" * 301}, "INVALID_REQUEST"), ({"theme": "red"}, "INVALID_THEME"),
                          ({"starts_on": "2026-02-30"}, "INVALID_DATE"), ({"starts_on": "26-3-1"}, "INVALID_DATE"),
                          ({"starts_on": "2026-04-02", "ends_on": "2026-04-01"}, "INVALID_DATE")):
            self.assertEqual(self.error(self.ex.save_exhibition, self.teacher_actor, {**base, **bad}).code, code, bad)
        self.ex.save_exhibition(self.teacher_actor, {**base, "title": "가" * 40, "description": "가" * 300,
                                                     "starts_on": "2026-04-01", "ends_on": "2026-04-01"})
        # a student cannot write; a teacher outside the class cannot either
        self.assertEqual(self.error(self.ex.save_exhibition, self.stu1_actor, base).status, 403)
        self.assertEqual(self.error(self.ex.save_exhibition, self.other_teacher_actor(), base).status, 403)

    def other_teacher_actor(self):
        self.db.collection("teachers").document("teacher_other").set({"uid": "uid_other", "name": "다른교사", "active": True})
        return {"id": "teacher_other", "role": "teacher"}

    def test_edit_keeps_status_and_sorting_uses_start_date(self):
        late = self.make("가을", starts_on="2026-10-01")
        early = self.make("봄", starts_on="2026-03-01")
        none = self.make("언제든")
        updated = self.ex.save_exhibition(self.teacher_actor, {
            "class_id": self.class_id, "exhibition_id": none, "title": "언제든 2", "theme": "teal"})
        self.assertEqual((updated["title"], updated["status"]), ("언제든 2", "draft"))
        rows = self.ex.list_exhibitions(self.teacher_actor, self.class_id)
        self.assertEqual(self.ids(rows), [early, late, none])
        self.assertEqual(self.error(self.ex.save_exhibition, self.teacher_actor, {
            "class_id": self.class_id, "exhibition_id": "nope", "title": "x"}).status, 404)

    # -- 2: student visibility -------------------------------------------------------
    def test_students_see_only_open_and_closed(self):
        draft, opened, closed, archived = self.make("a"), self.make("b", "open"), self.make("c", "closed"), self.make("d", "open")
        self.set_status(archived, "archived")
        self.assertEqual(sorted(self.ids(self.student_list())), sorted([opened, closed]))
        teacher_rows = self.ex.list_exhibitions(self.teacher_actor, self.class_id)
        self.assertEqual(sorted(self.ids(teacher_rows)), sorted([draft, opened, closed]))
        self.assertEqual(self.ids(self.ex.list_exhibitions(self.teacher_actor, self.class_id, "archived")), [archived])
        self.assertEqual(self.error(self.ex.list_exhibitions, self.stu2_actor, self.class_id, "archived").status, 403)
        self.assertEqual(self.error(self.ex.list_exhibitions, self.outsider_actor, self.class_id).status, 403)
        # a work list for a hidden exhibition looks like it does not exist
        for hidden in (draft, archived):
            err = self.error(self.svc.list_showcase_items, self.stu2_actor, self.class_id, "active", hidden)
            self.assertEqual((err.status, err.code), (404, "EXHIBITION_NOT_FOUND"))
        self.assertEqual(self.error(self.svc.list_showcase_items, self.stu2_actor, self.class_id, "active", "nope").status, 404)

    def test_student_paths_404_for_works_in_a_draft_exhibition(self):
        draft = self.make("준비 중")
        media = T.TestShowcaseMedia.upload(self, "그림.png", png_bytes(300))["media_id"]
        pptx = T.TestShowcaseMedia.upload(self, "발표.pptx", pptx_bytes(False))["media_id"]
        sid = self.work(draft, media_ids=[media, pptx])
        read = lambda fn, *a: self.error(fn, self.stu2_actor, self.class_id, sid, *a)
        for err in (read(self.svc.get_showcase_item), read(self.svc.read_showcase_media, media),
                    read(self.svc.read_showcase_slides, pptx), read(self.svc.read_showcase_media, pptx, "bytes=0-9")):
            self.assertEqual((err.status, err.code), (404, "EXHIBITION_NOT_FOUND"))
        self.assertEqual(self.svc.list_showcase_items(self.stu2_actor, self.class_id), [])
        # once the exhibition opens, the same calls work
        self.set_status(draft, "open")
        self.assertEqual(self.svc.get_showcase_item(self.stu2_actor, self.class_id, sid)["exhibition_status"], "open")
        self.assertEqual(self.svc.read_showcase_media(self.stu2_actor, self.class_id, sid, media)["size"], 300)
        self.assertEqual(len(self.svc.read_showcase_slides(self.stu2_actor, self.class_id, sid, pptx)["slides"]), 1)
        # archived again -> hidden again; the teacher still reads everything
        self.set_status(draft, "archived")
        self.assertEqual(read(self.svc.get_showcase_item).code, "EXHIBITION_NOT_FOUND")
        self.assertEqual(self.svc.get_showcase_item(self.teacher_actor, self.class_id, sid)["exhibition_id"], draft)
        self.assertEqual(self.svc.read_showcase_media(self.teacher_actor, self.class_id, sid, media)["size"], 300)

    def test_closed_exhibition_stays_readable(self):
        closed = self.make("끝남", "closed")
        sid = self.work(closed)
        detail = self.svc.get_showcase_item(self.stu2_actor, self.class_id, sid)
        self.assertEqual((detail["exhibition_id"], detail["exhibition_status"]), (closed, "closed"))
        self.assertEqual(self.ids(self.svc.list_showcase_items(self.stu2_actor, self.class_id, "active", closed)), [sid])

    # -- 4: item_count -----------------------------------------------------------------
    def test_item_count_is_per_requester(self):
        opened = self.make("열림", "open")
        self.work(opened)
        self.work(opened, status="draft")
        self.work(opened, status="hidden")
        archived_item = self.work(opened)
        self.svc.update_showcase_status(self.teacher_actor, {"class_id": self.class_id, "showcase_id": archived_item,
                                                             "status": "archived"})
        counts = lambda actor: {r["id"]: r["item_count"] for r in self.ex.list_exhibitions(actor, self.class_id)}
        self.assertEqual(counts(self.stu2_actor)[opened], 1)       # published only
        self.assertEqual(counts(self.teacher_actor)[opened], 3)    # everything not archived
        row = self.student_list()[0]
        for field in ("id", "title", "description", "starts_on", "ends_on", "month_label", "theme", "status",
                      "item_count", "has_cover"):
            self.assertIn(field, row)
        self.assertFalse(row["has_cover"])

    # -- 5: comments ------------------------------------------------------------------
    def test_comments_only_in_open_exhibitions(self):
        opened = self.make("열림", "open")
        sid = self.work(opened)
        comment = {"class_id": self.class_id, "showcase_id": sid, "content": "멋져요"}
        self.assertEqual(self.svc.submit_comment(self.stu2_actor, comment)["status"], "pending")
        self.set_status(opened, "closed")
        err = self.error(self.svc.submit_comment, self.stu2_actor, comment)
        self.assertEqual((err.status, err.code), (409, "EXHIBITION_CLOSED"))
        # the teacher is not limited by it
        self.assertEqual(self.svc.submit_comment(self.teacher_actor, comment)["status"], "approved")
        self.set_status(opened, "archived")
        self.assertEqual(self.error(self.svc.submit_comment, self.stu2_actor, comment).status, 404)

    # -- 6: archive / restore -----------------------------------------------------------
    def test_archive_records_origin_and_restore_returns_there(self):
        for origin in ("draft", "open", "closed"):
            ex = self.make(origin, origin)
            self.set_status(ex, "archived")
            stored = self.db.collection("classExhibitions").document(ex).get().to_dict()
            self.assertEqual((stored["status"], stored["archived_from"]), ("archived", origin))
            self.assertIsNotNone(stored["archived_at"])
            self.assertEqual(self.error(self.set_status, ex, "open").code, "EXHIBITION_ARCHIVED")
            self.assertEqual(self.error(self.ex.save_exhibition, self.teacher_actor, {
                "class_id": self.class_id, "exhibition_id": ex, "title": "x"}).status, 409)
            self.assertEqual(self.error(self.ex.set_cover, self.teacher_actor, {
                "class_id": self.class_id, "exhibition_id": ex, "clear": True}).status, 409)
            self.assertEqual(self.set_status(ex, "restore")["status"], origin)
            self.assertIsNone(self.db.collection("classExhibitions").document(ex).get().to_dict()["archived_from"])
            self.assertEqual(self.error(self.set_status, ex, "restore").code, "EXHIBITION_NOT_ARCHIVED")
        self.assertEqual(self.error(self.set_status, ex, "bogus").code, "INVALID_STATUS")

    # -- 7: limit ----------------------------------------------------------------------
    def test_limit_counts_archived_exhibitions(self):
        for index in range(EX.MAX_EXHIBITIONS_PER_CLASS):
            self.make(f"전시 {index}")
        first = self.ex.list_exhibitions(self.teacher_actor, self.class_id)[0]["id"]
        self.set_status(first, "archived")
        err = self.error(self.make, "스물다섯째")
        self.assertEqual((err.status, err.code), (409, "EXHIBITION_LIMIT"))
        self.assertEqual(EX.MAX_EXHIBITIONS_PER_CLASS, 24)

    # -- 8: delete ----------------------------------------------------------------------
    def test_delete_only_when_empty(self):
        ex = self.make()
        sid = self.work(ex)
        err = self.error(self.ex.delete_exhibition, self.teacher_actor, {"class_id": self.class_id, "exhibition_id": ex})
        self.assertEqual((err.status, err.code), (409, "EXHIBITION_NOT_EMPTY"))
        self.svc.update_showcase_status(self.teacher_actor, {"class_id": self.class_id, "showcase_id": sid, "status": "archived"})
        self.assertEqual(self.error(self.ex.delete_exhibition, self.teacher_actor,
                                    {"class_id": self.class_id, "exhibition_id": ex}).code, "EXHIBITION_NOT_EMPTY")
        other = self.make("빈 전시")
        self.ex.set_cover(self.teacher_actor, {"class_id": self.class_id, "exhibition_id": other, "data_base64": b64(webp_bytes())})
        media_id = self.db.collection("classExhibitions").document(other).get().to_dict()["cover_media_id"]
        self.ex.delete_exhibition(self.teacher_actor, {"class_id": self.class_id, "exhibition_id": other})
        self.assertFalse(self.db.collection("classExhibitions").document(other).get().exists)
        self.assertEqual(self.db.collection("classShowcaseMedia").document(media_id).get().to_dict()["status"], "deleted")
        self.assertNotIn("showcase-media/" + media_id, self.svc.blobs)

    # -- 9: move -----------------------------------------------------------------------
    def test_move_rules(self):
        a, b = self.make("가", "open"), self.make("나", "open")
        archived = self.make("보관", "open")
        self.set_status(archived, "archived")
        sid = self.work(a)
        move = lambda target, **kw: self.svc.move_showcase_item(self.teacher_actor, {
            "class_id": kw.get("class_id", self.class_id), "showcase_id": sid, "exhibition_id": target})
        self.assertEqual(self.error(move, archived).code, "EXHIBITION_ARCHIVED")
        self.assertEqual(self.error(move, "unsorted").code, "EXHIBITION_REQUIRED")
        self.assertEqual(self.error(move, "").code, "EXHIBITION_REQUIRED")
        self.assertEqual(self.error(move, "nope").status, 404)
        foreign = "ex_foreign"
        self.db.collection("classExhibitions").document(foreign).set({
            "id": foreign, "class_id": self.other_class_id, "title": "남의 반", "status": "open", "theme": "gray"})
        self.assertEqual(self.error(move, foreign).status, 404)
        self.assertEqual(self.error(self.svc.move_showcase_item, self.teacher_actor, {
            "class_id": self.other_class_id, "showcase_id": sid, "exhibition_id": b}).status, 403)
        self.assertEqual(move(b)["exhibition_id"], b)
        self.assertEqual(self.ids(self.svc.list_showcase_items(self.teacher_actor, self.class_id, "active", b)), [sid])
        self.assertEqual(self.svc.list_showcase_items(self.teacher_actor, self.class_id, "active", a), [])
        self.svc.update_showcase_status(self.teacher_actor, {"class_id": self.class_id, "showcase_id": sid, "status": "archived"})
        self.assertEqual(self.error(move, a).code, "SHOWCASE_ARCHIVED")

    # -- 10: unsorted -------------------------------------------------------------------
    def test_legacy_works_form_the_virtual_unsorted_exhibition(self):
        self.assertEqual(self.ex.list_exhibitions(self.teacher_actor, self.class_id), [])
        legacy = "legacy_work"
        self.db.collection("classShowcaseItems").document(legacy).set({
            "id": legacy, "class_id": self.class_id, "author_kind": "teacher", "title": "예전 작품", "content_text": "본문",
            "media": [], "status": "published", "published_at": datetime.now(timezone.utc), "revision": 0})
        hidden = "legacy_hidden"
        self.db.collection("classShowcaseItems").document(hidden).set({
            "id": hidden, "class_id": self.class_id, "author_kind": "teacher", "title": "숨김", "content_text": "x",
            "media": [], "status": "hidden", "revision": 0})
        student = self.student_list()
        self.assertEqual([(r["id"], r["title"], r["status"], r["item_count"]) for r in student], [("unsorted", "모아 둔 작품", "open", 1)])
        teacher = self.ex.list_exhibitions(self.teacher_actor, self.class_id)
        self.assertEqual(teacher[-1]["item_count"], 2)
        real = self.make("진짜", "open")
        self.assertEqual(self.ids(self.student_list()), [real, "unsorted"])  # unsorted stays last
        self.assertEqual(self.ids(self.svc.list_showcase_items(self.stu2_actor, self.class_id, "active", "unsorted")), [legacy])
        self.assertEqual(self.svc.get_showcase_item(self.stu2_actor, self.class_id, legacy)["exhibition_id"], "unsorted")
        self.assertEqual(self.svc.list_showcase_items(self.teacher_actor, self.class_id, "active", real), [])
        self.assertEqual(len(self.svc.list_showcase_items(self.teacher_actor, self.class_id, "active", "unsorted")), 2)
        self.assertEqual(self.svc.submit_comment(self.stu2_actor, {
            "class_id": self.class_id, "showcase_id": legacy, "content": "예전 작품이네요"})["status"], "pending")
        # a student with no visible legacy work gets no unsorted row
        self.db.collection("classShowcaseItems").document(legacy).update({"status": "hidden"})
        self.assertEqual(self.ids(self.student_list()), [real])

    # -- 11: covers ---------------------------------------------------------------------
    def cover(self, ex, data=None, **extra):
        return self.ex.set_cover(self.teacher_actor, {"class_id": self.class_id, "exhibition_id": ex,
                                                      "data_base64": b64(data if data is not None else webp_bytes()), **extra})

    def test_cover_validation(self):
        ex = self.make()
        limit = EX.MAX_COVER_BYTES
        self.cover(ex, webp_bytes(limit))  # exactly 300KB is fine
        err = self.error(self.cover, ex, webp_bytes(limit + 1))
        self.assertEqual((err.status, err.code), (413, "REQUEST_TOO_LARGE"))
        self.assertEqual(self.error(self.cover, ex, b"<svg xmlns='http://www.w3.org/2000/svg'></svg>" + b"x" * 40).status, 400)
        self.assertEqual(self.error(self.cover, ex, b"not a webp file at all, definitely broken, ok?").status, 400)
        self.assertEqual(self.error(self.cover, ex, png_bytes(100)).status, 400)
        self.assertEqual(self.error(self.ex.set_cover, self.teacher_actor, {
            "class_id": self.class_id, "exhibition_id": ex, "data_base64": "!!!"}).status, 400)
        self.assertEqual(self.error(self.ex.set_cover, self.teacher_actor, {
            "class_id": self.class_id, "exhibition_id": ex}).status, 413)
        self.assertEqual(self.error(self.ex.set_cover, self.stu1_actor, {
            "class_id": self.class_id, "exhibition_id": ex, "clear": True}).status, 403)

    def test_replacing_a_cover_deletes_the_old_row(self):
        ex = self.make()
        first = self.cover(ex)["media_id"]
        row = self.db.collection("classShowcaseMedia").document(first).get().to_dict()
        self.assertEqual((row["source"], row["kind"], row["exhibition_id"], row["showcase_id"], row["status"]),
                         ("cover", "image", ex, None, "active"))
        self.assertEqual(row["storage_path"], "showcase-media/" + first)
        self.assertIn("showcase-media/" + first, self.svc.blobs)
        second = self.cover(ex, webp_bytes(80))["media_id"]
        self.assertNotEqual(first, second)
        self.assertEqual(self.db.collection("classShowcaseMedia").document(first).get().to_dict()["status"], "deleted")
        self.assertNotIn("showcase-media/" + first, self.svc.blobs)
        self.assertEqual(self.db.collection("classExhibitions").document(ex).get().to_dict()["cover_media_id"], second)
        self.assertTrue(self.ex.list_exhibitions(self.teacher_actor, self.class_id)[0]["has_cover"])
        cleared = self.ex.set_cover(self.teacher_actor, {"class_id": self.class_id, "exhibition_id": ex, "clear": True})
        self.assertFalse(cleared["has_cover"])
        self.assertEqual(self.db.collection("classShowcaseMedia").document(second).get().to_dict()["status"], "deleted")
        self.assertFalse(self.ex.list_exhibitions(self.teacher_actor, self.class_id)[0]["has_cover"])

    def test_cover_bytes_count_toward_the_class_quota(self):
        ex = self.make()
        self.cover(ex, webp_bytes(1000))
        with mock.patch.object(showcase_module, "CLASS_MEDIA_QUOTA_BYTES", 1500):
            err = self.error(self.cover, self.make("둘째"), webp_bytes(600))
            self.assertEqual((err.status, err.code), (413, "SHOWCASE_MEDIA_QUOTA"))
            # swapping the same exhibition's cover releases the old size first
            self.cover(ex, webp_bytes(1400))
        with mock.patch.object(showcase_module, "OWNER_MEDIA_QUOTA_BYTES", 500):
            self.assertEqual(self.error(self.cover, ex, webp_bytes(600)).code, "SHOWCASE_MEDIA_QUOTA")

    def test_cover_read_visibility(self):
        ex = self.make("준비 중")
        data = webp_bytes(120)
        self.cover(ex, data)
        read = lambda actor, exid=ex: self.ex.read_cover(actor, self.class_id, exid)
        self.assertEqual(read(self.teacher_actor)["data"], data)
        err = self.error(read, self.stu2_actor)
        self.assertEqual((err.status, err.code), (404, "EXHIBITION_NOT_FOUND"))
        self.set_status(ex, "open")
        result = read(self.stu2_actor)
        self.assertEqual((result["data"], result["content_type"]), (data, "image/webp"))
        self.set_status(ex, "closed")
        self.assertEqual(read(self.stu2_actor)["data"], data)
        self.assertEqual(self.error(read, self.outsider_actor).status, 403)
        self.assertEqual(self.error(read, self.stu2_actor, "unsorted").status, 404)
        self.assertEqual(self.error(read, self.stu2_actor, "nope").status, 404)
        # a cover row is not attachment media of any work
        sid = self.work(ex)
        media_id = self.db.collection("classExhibitions").document(ex).get().to_dict()["cover_media_id"]
        self.assertEqual(self.error(self.svc.read_showcase_media, self.teacher_actor, self.class_id, sid, media_id).status, 404)
        # tampering is noticed
        self.svc.blobs["showcase-media/" + media_id] = b"RIFF" + b"x" * 200
        self.assertEqual(self.error(read, self.stu2_actor).code, "EXHIBITION_COVER_TAMPERED")
        self.set_status(ex, "archived")
        self.assertEqual(self.error(read, self.stu2_actor).status, 404)
        self.assertEqual(self.error(read, self.teacher_actor).code, "EXHIBITION_COVER_TAMPERED")

    def test_missing_cover_is_404(self):
        ex = self.make("표지 없음", "open")
        self.assertEqual(self.error(self.ex.read_cover, self.stu2_actor, self.class_id, ex).code, "EXHIBITION_COVER_MISSING")

    # -- 12: new work needs an exhibition ---------------------------------------------
    def test_new_work_requires_a_usable_exhibition(self):
        payload = {"class_id": self.class_id, "author_kind": "teacher", "title": "t", "content_text": "c"}
        for bad, code, status in (({}, "EXHIBITION_REQUIRED", 400), ({"exhibition_id": ""}, "EXHIBITION_REQUIRED", 400),
                                  ({"exhibition_id": "unsorted"}, "EXHIBITION_REQUIRED", 400),
                                  ({"exhibition_id": "nope"}, "EXHIBITION_NOT_FOUND", 404)):
            err = self.error(self.save_item, self.teacher_actor, {**payload, **bad})
            self.assertEqual((err.status, err.code), (status, code), bad)
        archived = self.make("보관")
        self.set_status(archived, "archived")
        err = self.error(self.save_item, self.teacher_actor, {**payload, "exhibition_id": archived})
        self.assertEqual((err.status, err.code), (409, "EXHIBITION_ARCHIVED"))
        ok = self.save_item(self.teacher_actor, {**payload, "exhibition_id": self.make()})
        stored = self.db.collection("classShowcaseItems").document(ok["id"]).get().to_dict()
        self.assertTrue(stored["exhibition_id"])
        # editing an existing work never needs (or changes) the exhibition
        edited = self.save_item(self.teacher_actor, {**payload, "showcase_id": ok["id"], "expected_revision": 0, "title": "t2"})
        self.assertEqual(edited["revision"], 1)
        self.assertEqual(self.db.collection("classShowcaseItems").document(ok["id"]).get().to_dict()["exhibition_id"],
                         stored["exhibition_id"])


class DurationTests(ExhibitionBase):
    """Browser-measured video/audio length (display only)."""

    def up(self, name, data, **extra):
        return T.TestShowcaseMedia.upload(self, name, data, **extra)

    def row(self, media_id):
        return self.db.collection("classShowcaseMedia").document(media_id).get().to_dict()

    def start(self, name, data, **extra):
        return self.svc.upload_start(self.teacher_actor, {
            "class_id": self.class_id, "file_name": name, "size": len(data),
            "sha256": __import__("hashlib").sha256(data).hexdigest(), **extra})

    def test_valid_values_are_rounded_and_copied_through(self):
        video = T.mp4_bytes(2000)
        for given, stored in ((42, 42), (42.4, 42), (42.5, 42), (0.2, 1), (21600, 21600), (83.6, 84)):
            done = self.up("영상.mp4", video, duration_seconds=given)
            self.assertEqual(self.row(done["media_id"])["duration_seconds"], stored, given)
        session = self.start("영상.mp4", video, duration_seconds=90)
        self.assertEqual(self.db.collection("classShowcaseUploadSessions").document(session["session_id"]).get()
                         .to_dict()["duration_seconds"], 90)
        audio = self.up("소리.wav", T.wav_bytes(), duration_seconds=7.2)
        self.assertEqual(self.row(audio["media_id"])["duration_seconds"], 7)
        self.assertNotIn("duration_seconds", self.row(self.up("영상.mp4", video)["media_id"]))

    def test_invalid_values_are_400(self):
        video = T.mp4_bytes(2000)
        for bad in (True, False, -1, 0, "5", "nan", 21601, float("nan"), float("inf"), [], {}):
            err = self.error(self.start, "영상.mp4", video, duration_seconds=bad)
            self.assertEqual((err.status, err.code), (400, "INVALID_DURATION"), repr(bad))

    def test_ignored_for_images_and_documents(self):
        done = self.up("그림.png", T.png_bytes(300), duration_seconds=99)
        self.assertNotIn("duration_seconds", self.row(done["media_id"]))
        self.start("그림.png", T.png_bytes(300), duration_seconds="nan")  # not even validated for images

    def test_copied_to_the_work_kept_on_edit_and_listed(self):
        ex = self.make("영상전", "open")
        v1 = self.up("첫.mp4", T.mp4_bytes(2000), duration_seconds=42)["media_id"]
        v2 = self.up("둘.mp4", T.mp4_bytes(2100), duration_seconds=100)["media_id"]
        plain = self.up("길이없음.mp4", T.mp4_bytes(2200))["media_id"]
        img = self.up("그림.png", T.png_bytes(300))["media_id"]
        sid = self.work(ex, media_ids=[v1, v2])
        entry = {m["id"]: m for m in self.db.collection("classShowcaseItems").document(sid).get().to_dict()["media"]}
        self.assertEqual((entry[v1]["duration_seconds"], entry[v2]["duration_seconds"]), (42, 100))
        # edit keeps it
        self.save_item(self.teacher_actor, {"class_id": self.class_id, "author_kind": "teacher", "showcase_id": sid,
                                            "expected_revision": 0, "title": "수정", "content_text": "본문", "status": "published"})
        kept = {m["id"]: m for m in self.db.collection("classShowcaseItems").document(sid).get().to_dict()["media"]}
        self.assertEqual(kept[v1]["duration_seconds"], 42)
        detail = self.svc.get_showcase_item(self.stu2_actor, self.class_id, sid)
        self.assertEqual([m.get("duration_seconds") for m in detail["media"]], [42, 100])
        no_video = self.work(ex, media_ids=[img])
        no_duration = self.work(ex, media_ids=[plain])
        for actor in (self.teacher_actor, self.stu2_actor):
            rows = {r["id"]: r for r in self.svc.list_showcase_items(actor, self.class_id, "active", ex)}
            self.assertEqual(rows[sid]["video_seconds"], 42)          # the first video, not the second
            self.assertIsNone(rows[no_video]["video_seconds"])
            self.assertIsNone(rows[no_duration]["video_seconds"])
        # a public media entry without a duration has no such key
        plain_detail = self.svc.get_showcase_item(self.teacher_actor, self.class_id, no_duration)
        self.assertNotIn("duration_seconds", plain_detail["media"][0])


class ExhibitionRouteTests(unittest.TestCase):
    def setUp(self):
        T.TestClassShowcase.setUp(self)
        self.db.collection("classExhibitions").document(self.default_exhibition_id).delete()
        self.service = showcase_module.ClassShowcaseService(self.identity)
        self.svc = self.service
        self.le_service.showcase = self.svc
        self.actor = self.teacher_actor

    def route(self, path, query="", command="GET"):
        handler = FakeHandler(f"/api/essay/{path}?{query}", command=command)
        provider = type("P", (), {"session": lambda _s, cookie: self.actor})()
        handled = dispatch_learning_route(handler, "/api/essay/" + path, settings=None,
                                          identity_provider=lambda: provider, learning_provider=lambda: self.le_service)
        return handled, handler

    def test_actions_are_registered(self):
        self.assertIn("showcase-exhibitions", READ_ACTIONS)
        for name in ("showcase-exhibition-save", "showcase-exhibition-status", "showcase-exhibition-cover",
                     "showcase-exhibition-delete", "showcase-item-move"):
            self.assertIn(name, WRITE_ACTIONS, name)
        self.assertIn("classExhibitions", COLLECTIONS)
        self.assertNotIn("showcase-exhibition-cover", READ_ACTIONS)  # binary GET has its own branch, like showcase-media

    def test_dispatcher_reads_and_writes(self):
        saved = self.le_service.write(self.teacher_actor, "showcase-exhibition-save", {
            "class_id": self.class_id, "title": "경로 시험", "theme": "amber"})
        self.le_service.write(self.teacher_actor, "showcase-exhibition-status", {
            "class_id": self.class_id, "exhibition_id": saved["id"], "status": "open"})
        rows = self.le_service.read(self.stu2_actor, "showcase-exhibitions", {"class_id": [self.class_id]})
        self.assertEqual([r["title"] for r in rows], ["경로 시험"])
        self.assertEqual(self.le_service.read(self.teacher_actor, "showcase-exhibitions",
                                              {"class_id": [self.class_id], "view": ["archived"]}), [])
        err = None
        try:
            self.le_service.read(self.stu2_actor, "showcase-items", {"class_id": [self.class_id]})
        except IdentityError as caught:
            err = caught
        self.assertEqual((err.status, err.code), (400, "EXHIBITION_REQUIRED"))
        cover = self.le_service.write(self.teacher_actor, "showcase-exhibition-cover", {
            "class_id": self.class_id, "exhibition_id": saved["id"], "data_base64": b64(webp_bytes())})
        self.assertTrue(cover["has_cover"])
        item = self.le_service.write(self.teacher_actor, "showcase-item-save", {
            "class_id": self.class_id, "author_kind": "teacher", "title": "t", "content_text": "c", "status": "published",
            "exhibition_id": saved["id"]})
        listed = self.le_service.read(self.stu2_actor, "showcase-items",
                                      {"class_id": [self.class_id], "exhibition_id": [saved["id"]]})
        self.assertEqual([r["id"] for r in listed], [item["id"]])
        other = self.le_service.write(self.teacher_actor, "showcase-exhibition-save", {"class_id": self.class_id, "title": "둘째"})
        moved = self.le_service.write(self.teacher_actor, "showcase-item-move", {
            "class_id": self.class_id, "showcase_id": item["id"], "exhibition_id": other["id"]})
        self.assertEqual(moved["exhibition_id"], other["id"])
        self.assertEqual(self.le_service.write(self.teacher_actor, "showcase-exhibition-delete", {
            "class_id": self.class_id, "exhibition_id": saved["id"]})["deleted"], True)

    def test_cover_get_headers_and_visibility(self):
        ex = self.svc.exhibitions
        row = ex.save_exhibition(self.teacher_actor, {"class_id": self.class_id, "title": "표지 경로"})
        data = webp_bytes(90)
        ex.set_cover(self.teacher_actor, {"class_id": self.class_id, "exhibition_id": row["id"], "data_base64": b64(data)})
        query = f"class_id={self.class_id}&exhibition_id={row['id']}"
        self.actor = self.stu2_actor
        handled, handler = self.route("showcase-exhibition-cover", query)
        self.assertTrue(handled)
        self.assertEqual([e.status for e in handler.errors], [404])  # draft is invisible to students
        ex.update_status(self.teacher_actor, {"class_id": self.class_id, "exhibition_id": row["id"], "status": "open"})
        handled, handler = self.route("showcase-exhibition-cover", query)
        status, body, ctype, headers = handler.replied
        self.assertEqual((status, body, ctype), (200, data, "image/webp"))
        self.assertEqual(headers["Cache-Control"], "private, max-age=300")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Content-Security-Policy"], "default-src 'none'; sandbox")
        self.assertTrue(headers["Content-Disposition"].startswith("inline"))
        handled, handler = self.route("showcase-exhibition-cover", query, command="HEAD")
        self.assertEqual(handler.replied[0], 200)
        # POST is not the binary route: it is the JSON write action (and needs an Origin, so it is refused here)
        handled, _ = self.route("showcase-exhibition-cover", query, command="PUT")
        self.assertFalse(handled)


if __name__ == "__main__":
    unittest.main()
