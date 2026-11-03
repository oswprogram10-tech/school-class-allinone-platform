"""Resumable, teacher-approved local transfers. No authentication state is imported."""
import base64
import copy
import hashlib
import hmac
import json
import re
import secrets
from datetime import datetime, timedelta, timezone

from .identity import IdentityError
from .migration import MIGRATION_RECORD_CATEGORIES, _contains_forbidden_record_key
from .evaluation_media import MAX_ATTACHMENT_BYTES, MAX_MEDIA_FILE_BYTES, MAX_MEDIA_TOTAL_BYTES, validate_media_content


def now():
    return datetime.now(timezone.utc)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), default=lambda x: x.isoformat()).encode()).hexdigest()


def fail(message, code="MIGRATION_INVALID", status=400):
    raise IdentityError(message, status, code)


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        fail("자료 식별자를 확인해 주세요.")
    return value


def row(ref, tx=None):
    snap = ref.get(transaction=tx) if tx else ref.get()
    return snap.to_dict() if snap.exists else None


CORE = ("students", "problems", "assignments", "answers", "answer_versions",
        "grading_results", "grading_scores", "feedback", "files", "answer_version_media")


class ItemCategory:
    """Point reads for a worker; a step never downloads the whole transfer."""
    def __init__(self, service, job_id, category):
        self.service, self.job_id, self.category = service, job_id, category

    def __getitem__(self, source):
        item = row(self.service.items(self.job_id).document(digest([self.category, source])))
        if not item:
            fail("자료 연결을 찾을 수 없습니다.", "MIGRATION_REFERENCE_MISSING", 409)
        return item["data"]

    def __iter__(self):
        for snap in self.service.items(self.job_id).where("category", "==", self.category).stream():
            yield snap.to_dict()["source_id"]


class ItemView:
    def __init__(self, service, job_id):
        self.service, self.job_id = service, job_id

    def __getitem__(self, category):
        return ItemCategory(self.service, self.job_id, category)

    def get(self, category, default=None):
        return self[category]


class DirectMigrationService:
    def __init__(self, identity, classroom, assessment, materials):
        self.identity, self.db = identity, identity.db
        self.classroom, self.assessment, self.materials = classroom, assessment, materials

    def ref(self, collection, key):
        return self.db.collection(collection).document(identifier(key))

    def teacher(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher":
            fail("교사 계정으로 로그인해 주세요.", "ACCESS_DENIED", 403)
        uid = self.classroom._teacher_uid(actor)
        self.identity._teacher_profile(uid)
        if self.identity.auth.get_user(uid, app=self.identity.app).disabled:
            fail("비활성화된 교사 계정입니다.", "ACCOUNT_INACTIVE", 403)
        return uid

    def authorize_job(self, actor, job_id):
        uid = self.teacher(actor)
        job = row(self.ref("migrationV3Jobs", job_id))
        if not job or job.get("owner_id") != actor["id"]:
            fail("이관 작업 접근 권한이 없습니다.", "ACCESS_DENIED", 403)
        target = job.get("target_class_id")
        if target and row(self.ref("classes", target)):
            room = self.identity.authorize_teacher_class(uid, target, "assign", roster=True)
            if room.get("owner_id") != actor["id"]:
                fail("담당 학급에만 이관할 수 있습니다.", "ACCESS_DENIED", 403)
            for source, sid in job.get("student_map", {}).items():
                student = row(self.ref("students", sid))
                if student or job.get("student_choices", {}).get(source) is not None:
                    member = row(self.ref("classMemberships", target+"__"+sid))
                    if not student or student.get("active") is not True or not member or member.get("active") is not True:
                        fail("학생의 학급 연결이 변경되었습니다. 다시 확인해 주세요.", "STUDENT_MAPPING_INVALID", 409)
        return job

    def rate(self, address):
        key = digest([address, now().strftime("%Y%m%d%H")])
        ref = self.ref("migrationV3Rates", key)
        @self.identity._transactional
        def reserve(tx):
            current = row(ref, tx) or {}
            if current.get("count", 0) >= 30:
                fail("연결 요청이 많습니다. 잠시 후 다시 시도해 주세요.", "RATE_LIMITED", 429)
            tx.set(ref, {"count": current.get("count", 0) + 1,
                         "delete_after": now() + timedelta(days=1)})
        reserve(self.db.transaction())

    def pair_start(self, payload, address):
        self.rate(address)
        challenge = payload.get("challenge")
        if not isinstance(challenge, str) or not re.fullmatch(r"[0-9a-f]{64}", challenge):
            fail("연결 확인값을 확인해 주세요.")
        source_key = identifier(payload.get("source_key"))
        fingerprint = identifier(payload.get("fingerprint"))
        pair_id = secrets.token_hex(24)
        self.ref("migrationV3Pairs", pair_id).create({
            "challenge": challenge, "source_key": source_key, "fingerprint": fingerprint,
            "resume_job": identifier(payload["resume_job"]) if payload.get("resume_job") else None,
            "expires_at": now() + timedelta(minutes=10), "status": "pending"})
        return {"pair_id": pair_id, "expires_in": 600, "interval": 5}

    def approve(self, actor, payload):
        self.teacher(actor)
        if payload.get("confirmed") is not True:
            fail("본인이 시작한 로컬 이관인지 확인해 주세요.")
        ref = self.ref("migrationV3Pairs", payload.get("pair_id"))
        @self.identity._transactional
        def approve(tx):
            data = row(ref, tx)
            if not data or data["expires_at"] <= now() or data["status"] != "pending":
                fail("연결 요청이 만료되었거나 이미 처리되었습니다.", "PAIR_EXPIRED", 409)
            job_id = data.get("resume_job") or secrets.token_hex(24)
            job_ref = self.ref("migrationV3Jobs", job_id)
            job = row(job_ref, tx)
            if data.get("resume_job") and (not job or job.get("owner_id") != actor["id"]
                    or job.get("source_key") != data["source_key"] or job.get("fingerprint") != data["fingerprint"]):
                fail("같은 계정과 원본으로만 재개할 수 있습니다.", "MIGRATION_CONFLICT", 409)
            if not job:
                tx.create(job_ref, {"owner_id": actor["id"], "source_key": data["source_key"],
                                    "fingerprint": data["fingerprint"], "status": "uploading", "created_at": now()})
            tx.update(ref, {"status": "approved", "owner_id": actor["id"], "job_id": job_id})
        approve(self.db.transaction())
        return {"status": "approved"}

    def exchange(self, payload):
        ref = self.ref("migrationV3Pairs", payload.get("pair_id"))
        verifier = payload.get("verifier")
        if not isinstance(verifier, str) or not 43 <= len(verifier) <= 128:
            fail("연결 확인값이 올바르지 않습니다.", "ACCESS_DENIED", 403)
        token = secrets.token_urlsafe(48)
        result = {}
        @self.identity._transactional
        def exchange(tx):
            data = row(ref, tx)
            if not data or data["expires_at"] <= now() or not hmac.compare_digest(
                    data["challenge"], hashlib.sha256(verifier.encode()).hexdigest()):
                fail("연결 요청이 만료되었거나 일치하지 않습니다.", "PAIR_EXPIRED", 403)
            if data["status"] == "pending":
                result.update(status="pending")
                return
            if data["status"] != "approved":
                fail("이미 사용한 연결 요청입니다.", "PAIR_CONSUMED", 409)
            tx.create(self.ref("migrationV3Tokens", hashlib.sha256(token.encode()).hexdigest()), {
                "owner_id": data["owner_id"], "job_id": data["job_id"], "expires_at": now() + timedelta(minutes=15)})
            tx.update(ref, {"status": "consumed"})
            result.update(status="connected", access_token=token, job_id=data["job_id"], expires_in=900)
        exchange(self.db.transaction())
        return result

    def token_actor(self, authorization, job_id):
        if not isinstance(authorization, str) or not authorization.startswith("Bearer "):
            fail("이관 연결을 다시 확인해 주세요.", "AUTH_REQUIRED", 401)
        token = row(self.ref("migrationV3Tokens", hashlib.sha256(authorization[7:].encode()).hexdigest()))
        if not token or token["expires_at"] <= now() or token["job_id"] != job_id:
            fail("이관 연결이 만료되었습니다. 다시 연결해 주세요.", "AUTH_REQUIRED", 401)
        actor = {"id": token["owner_id"], "role": "teacher"}
        self.authorize_job(actor, job_id)
        return actor

    def items(self, job_id):
        return self.ref("migrationV3Jobs", job_id).collection("items")

    def upload(self, actor, payload):
        job_id = identifier(payload.get("job_id"))
        job = self.authorize_job(actor, job_id)
        if job["status"] != "uploading":
            fail("전송 단계가 끝났습니다.", "MIGRATION_STATE", 409)
        items = payload.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= 100:
            fail("전송할 자료 묶음을 확인해 주세요.")
        for item in items:
            category, source = item.get("category"), item.get("source_id")
            if category not in CORE and category not in MIGRATION_RECORD_CATEGORIES and category != "source":
                fail("지원하지 않는 자료 종류입니다.")
            identifier(source)
            if not isinstance(item.get("data"), dict) or _contains_forbidden_record_key(item["data"]):
                fail("이관 자료에 허용되지 않는 정보가 있습니다.")
            if len(json.dumps(item, ensure_ascii=False).encode()) > 400 * 1024:
                fail("개별 자료의 크기가 허용 범위를 넘었습니다.", status=413)
            ref = self.items(job_id).document(digest([category, source]))
            value = {**item, "hash": digest(item), "job_id": job_id}
            @self.identity._transactional
            def persist(tx):
                latest = row(self.ref("migrationV3Jobs", job_id), tx)
                if latest["status"] != "uploading":
                    fail("전송 단계가 끝났습니다.", "MIGRATION_STATE", 409)
                existing = row(ref, tx)
                if existing and existing["hash"] != value["hash"]:
                    fail("전송 중 원본 자료가 변경되었습니다.", "MIGRATION_CONFLICT", 409)
                if not existing:
                    tx.create(ref, value)
            persist(self.db.transaction())
        return {"accepted": len(items)}

    def file_chunk(self, actor, job_id, file_id, offset, content):
        job = self.authorize_job(actor, job_id)
        if job["status"] != "uploading" or type(offset) is not int or offset < 0 or offset % (1024*1024):
            fail("파일 전송 위치를 확인해 주세요.")
        item = row(self.items(job_id).document(digest(["files", identifier(file_id)])))
        if not item or not 0 < len(content) <= 1024*1024:
            fail("첨부 정보 또는 파일 크기를 확인해 주세요.")
        meta = item["data"]
        if (offset + len(content) > meta["byte_size"] or meta["byte_size"] > MAX_MEDIA_FILE_BYTES
                or len(content) != min(1024*1024, meta["byte_size"]-offset)):
            fail("첨부 파일 크기가 허용 범위를 넘었습니다.", status=413)
        path = f"migration-v3/{job_id}/{digest(file_id)}/{offset}"
        blob = self.materials.bucket.blob(path)
        sha = hashlib.sha256(content).hexdigest()
        chunk_ref = self.ref("migrationV3Jobs", job_id).collection("chunks").document(digest([file_id, offset]))
        existing = row(chunk_ref)
        if existing and existing["sha256"] != sha:
            fail("첨부 전송 내용이 달라졌습니다.", "MIGRATION_CONFLICT", 409)
        # Object generation preconditions prevent concurrent chunk replacement.
        try:
            blob.upload_from_string(content, content_type="application/octet-stream", if_generation_match=0)
        except Exception:
            if not blob.exists() or hashlib.sha256(blob.download_as_bytes()).hexdigest() != sha:
                raise
        chunk_ref.set({"file_id": file_id, "offset": offset, "sha256": sha, "size": len(content)})
        if offset + len(content) == meta["byte_size"]:
            self.file_bytes(job_id, file_id, meta)
            self.items(job_id).document(digest(["files", file_id])).update({"file_verified": meta["sha256"]})
        return {"next_offset": offset + len(content)}

    def data(self, job_id):
        output = {}
        for snap in self.items(job_id).stream():
            item = snap.to_dict()
            output.setdefault(item["category"], {})[item["source_id"]] = item["data"]
        return output

    def file_bytes(self, job_id, file_id, meta):
        size = meta.get("byte_size")
        if type(size) is not int or not 0 < size <= MAX_MEDIA_FILE_BYTES:
            fail("첨부 크기를 확인해 주세요.")
        output = bytearray()
        for offset in range(0, size, 1024*1024):
            blob = self.materials.bucket.blob(f"migration-v3/{job_id}/{digest(file_id)}/{offset}")
            if not blob.exists():
                fail("전송되지 않은 첨부가 있습니다.", "ATTACHMENT_MISSING", 409)
            chunk = blob.download_as_bytes()
            if len(chunk) != min(1024*1024, size-offset):
                fail("첨부 청크 크기가 다릅니다.", "ATTACHMENT_CORRUPTED", 409)
            output.extend(chunk)
        content = bytes(output)
        if hashlib.sha256(content).hexdigest() != meta.get("sha256"):
            fail("첨부 파일 검증에 실패했습니다.", "ATTACHMENT_CORRUPTED", 409)
        if meta.get("kind") == "attachment":
            # Use the same validator as the ordinary attachment route.
            from .evaluation_media import validate_attachment_content
            validate_attachment_content(content, meta.get("name"), meta.get("mime"))
        else:
            validate_media_content(content, meta.get("name"), meta.get("mime"), meta.get("media_type"))
        return content

    def preview(self, actor, payload):
        job_id = identifier(payload.get("job_id"))
        job = self.authorize_job(actor, job_id)
        if job["status"] not in {"uploading", "previewed"}:
            fail("미리보기 단계가 아닙니다.", "MIGRATION_STATE", 409)
        data = self.data(job_id)
        if not data.get("source") or not data.get("problems"):
            fail("원본 학급과 문항 자료를 전송해 주세요.")
        hashes = sorted(s.to_dict()["hash"] for s in self.items(job_id).stream())
        if digest(hashes) != job["fingerprint"]:
            fail("원본 목록과 전송 자료가 다릅니다. 누락·변경 항목을 확인해 주세요.", "MIGRATION_CONFLICT", 409)
        target = payload.get("target")
        mapping = payload.get("student_map")
        if not isinstance(target, dict) or not isinstance(mapping, dict) or set(mapping) != set(data.get("students", {})):
            fail("학급과 모든 학생의 연결을 확인해 주세요.")
        if payload.get("mapping_confirmed") is not True:
            fail("학생 연결을 직접 확인해 주세요.")
        class_id = target.get("id") or digest([actor["id"], job["source_key"], "class"])[:32]
        target = {"id": identifier(class_id), "new": not bool(target.get("id")),
                  "name": target.get("name", "이관 학급"), "grade": target.get("grade", ""), "section": target.get("section", "")}
        if not target["new"]:
            room = self.identity.authorize_teacher_class(self.teacher(actor), class_id, "assign", roster=True)
            if room.get("owner_id") != actor["id"]:
                fail("담당 학급만 선택해 주세요.", "ACCESS_DENIED", 403)
            members = {x["id"] for x in self.classroom.list_students(actor, class_id)}
        else:
            members = set()
        resolved = {}
        for sid, selected in mapping.items():
            if selected is None:
                resolved[sid] = digest([actor["id"], job["source_key"], class_id, "student", sid])[:32]
            elif selected in members:
                resolved[sid] = selected
            else:
                fail("선택한 학급의 학생만 연결할 수 있습니다.", "STUDENT_MAPPING_INVALID", 403)
        if len(set(resolved.values())) != len(resolved):
            fail("여러 원본 학생을 한 학생에게 연결할 수 없습니다.", "STUDENT_MAPPING_INVALID", 409)
        self.validate_links(data)
        from .classroom_data import _text
        if target["new"]:
            _text(target["name"], "학급 이름", 100)
            _text(target["grade"], "학년", 30, False)
            _text(target["section"], "반", 30, False)
        for student in data.get("students", {}).values():
            _text(student.get("name"), "학생 이름", 80)
            _text(str(student.get("number") or ""), "번호", 30, False)
        validation_job = {**job, "id": job_id, "target_class_id": class_id}
        for sid, problem in data.get("problems", {}).items():
            self.make_problem(actor, validation_job, problem["problem"] | {"rubrics":problem["rubrics"]}, sid, validate_only=True)
        for sid, assignment in data.get("assignments", {}).items():
            self.make_problem(actor, validation_job, assignment["snapshot"], "snapshot-"+sid, validate_only=True)
        for file_id, meta in data.get("files", {}).items():
            item = row(self.items(job_id).document(digest(["files", file_id])))
            if item.get("file_verified") != meta.get("sha256"):
                fail("첨부 전송과 검증을 완료해 주세요.", "ATTACHMENT_MISSING", 409)
        phases = ["roster"]
        for category in ("students", "problems", "files_attachment", "assignments", "answers",
                         "answer_versions", "grading_results", "files_media", "answer_version_media"):
            if data.get("files" if category.startswith("files_") else category):
                phases.append(category)
        phases.extend("archive:"+category for category in sorted(set(data)-set(CORE)-{"source"}))
        total = 1 + sum(len(data.get("files" if c.startswith("files_") else c.removeprefix("archive:"), {})) for c in phases[1:])
        preview_hash = digest([job["fingerprint"], target, mapping, resolved])
        ref = self.ref("migrationV3Jobs", job_id)
        @self.identity._transactional
        def seal(tx):
            current = row(ref, tx)
            if current["status"] not in {"uploading", "previewed"}:
                fail("이미 확정한 작업은 미리보기를 변경할 수 없습니다.", "MIGRATION_STATE", 409)
            tx.update(ref, {"status": "previewed", "target": target,
                "target_class_id": class_id, "student_map": resolved, "student_choices": mapping,
                "preview_hash": preview_hash, "phases": phases, "total": total,
                "counts": {k:len(v) for k,v in data.items()}})
        seal(self.db.transaction())
        return {"preview_hash": preview_hash, "counts": {k: len(v) for k, v in data.items()},
                "attachment_bytes": sum(f["byte_size"] for f in data.get("files", {}).values()),
                "warnings": ["교사 확인 전 학생·보호자에게 공개되지 않습니다.",
                             "투표·탐구·게임 등 추가 기록은 조회용 보존입니다.",
                             "학교 승인·계정 비밀값·실행 중인 게임 상태는 복원하지 않습니다."]}

    @staticmethod
    def validate_links(data):
        def require(category, key):
            if key not in data.get(category, {}):
                fail("자료의 연결 대상을 찾을 수 없습니다.", "MIGRATION_REFERENCE_MISSING", 409)
        for a in data.get("assignments", {}).values():
            require("problems", a.get("problem_source_id"))
            if a.get("student_source_id"):
                require("students", a["student_source_id"])
        for a in data.get("answers", {}).values():
            require("assignments", a.get("assignment_id")); require("students", a.get("student_id"))
            target = data["assignments"][a["assignment_id"]].get("student_source_id")
            if target and target != a["student_id"]:
                fail("과제 배정과 답안 학생이 다릅니다.", "STUDENT_MAPPING_INVALID", 409)
            versions = [v for v in data.get("answer_versions", {}).values() if v.get("answer_id") == a.get("id", a.get("source_id"))]
            numbers = [v.get("version") for v in versions]
            if (any(type(n) is not int or n < 1 for n in numbers) or len(numbers) != len(set(numbers))
                    or (a.get("current_version", 0) and a["current_version"] not in numbers)):
                fail("답안 판본 연결을 확인해 주세요.", "MIGRATION_REFERENCE_MISSING", 409)
        for v in data.get("answer_versions", {}).values():
            require("answers", v.get("answer_id"))
        for g in data.get("grading_results", {}).values():
            require("answer_versions", g.get("answer_version_id"))
        for category in ("grading_scores", "feedback"):
            for item in data.get(category, {}).values():
                require("grading_results", item.get("grading_id"))
                if category == "grading_scores":
                    grade = data["grading_results"][item["grading_id"]]
                    version = data["answer_versions"][grade["answer_version_id"]]
                    answer = data["answers"][version["answer_id"]]
                    rubrics = data["assignments"][answer["assignment_id"]]["snapshot"].get("rubrics", [])
                    limits = {r["id"]: r["max_score"] for r in rubrics}
                    if item.get("rubric_id") not in limits or type(item.get("score")) is not int or not 0 <= item["score"] <= limits[item["rubric_id"]]:
                        fail("원본 채점 기준과 점수를 확인해 주세요.", "MIGRATION_SCORE_INVALID", 409)
        media_sizes = {}
        attachment_counts = {}
        for f in data.get("files", {}).values():
            if f.get("kind") == "attachment":
                require("problems", f.get("problem_id"))
                attachment_counts[f["problem_id"]] = attachment_counts.get(f["problem_id"], 0) + 1
                if attachment_counts[f["problem_id"]] > 5:
                    fail("문제당 첨부는 5개까지입니다.", status=413)
            else:
                require("assignments", f.get("assignment_id")); require("students", f.get("student_id"))
                if f.get("answer_version_id"):
                    require("answer_versions", f["answer_version_id"])
                    answer = data["answers"][data["answer_versions"][f["answer_version_id"]]["answer_id"]]
                    if (answer["student_id"], answer["assignment_id"]) != (f["student_id"], f["assignment_id"]):
                        fail("미디어와 답안의 학생 연결이 다릅니다.", "STUDENT_MAPPING_INVALID", 409)
                key = (f["assignment_id"], f["student_id"])
                if type(f.get("byte_size")) is not int or f["byte_size"] <= 0:
                    fail("미디어 파일 크기를 확인해 주세요.")
                media_sizes[key] = media_sizes.get(key, 0) + f["byte_size"]
                if media_sizes[key] > MAX_MEDIA_TOTAL_BYTES:
                    fail("과제·학생별 미디어 합계가 15MB를 넘습니다.", status=413)
        for link in data.get("answer_version_media", {}).values():
            require("answer_versions", link.get("version_id")); require("files", link.get("media_id"))
            answer = data["answers"][data["answer_versions"][link["version_id"]]["answer_id"]]
            media = data["files"][link["media_id"]]
            if (media.get("student_id"), media.get("assignment_id")) != (answer["student_id"], answer["assignment_id"]):
                fail("다른 학생의 미디어를 연결할 수 없습니다.", "STUDENT_MAPPING_INVALID", 409)

    def confirm(self, actor, payload):
        job_id = payload.get("job_id")
        job = self.authorize_job(actor, job_id)
        if payload.get("confirmed") is not True or payload.get("preview_hash") != job.get("preview_hash"):
            fail("최신 미리보기를 확인해 주세요.", "MIGRATION_PREVIEW_CHANGED", 409)
        ref = self.ref("migrationV3Jobs", job_id)
        lock = self.ref("migrationV3Sources", digest([actor["id"], job["source_key"], job["target_class_id"]]))
        @self.identity._transactional
        def confirm(tx):
            current = row(ref, tx)
            existing = row(lock, tx)
            if current.get("preview_hash") != payload.get("preview_hash"):
                fail("학생 연결이 변경되었습니다. 미리보기를 다시 확인해 주세요.", "MIGRATION_PREVIEW_CHANGED", 409)
            if current["status"] not in {"previewed", "running", "review", "completed"}:
                fail("이관 작업 상태를 확인해 주세요.", "MIGRATION_STATE", 409)
            if existing and existing["job_id"] != job_id:
                fail("이미 이관한 원본입니다. 기존 작업에서 재개해 주세요.", "MIGRATION_ALREADY_EXISTS", 409)
            tx.set(lock, {"job_id": job_id, "fingerprint": job["fingerprint"]})
            if current["status"] == "previewed":
                tx.update(ref, {"status": "running", "confirmed_at": now(), "cursor": 0})
                tx.create(self.ref("auditLogs", digest([job_id, "confirm"])), {
                    "actor_id": actor["id"], "action": "migration_v3_confirm", "target_type": "migration",
                    "target_id": job_id, "details": {"class_id": job["target_class_id"]}, "created_at": now()})
        confirm(self.db.transaction())
        return self.status(actor, job_id)

    def status(self, actor, job_id, after=None):
        job = self.authorize_job(actor, job_id)
        result = {k: v.isoformat() if isinstance(v, datetime) else v for k, v in job.items()
                  if k not in {"owner_id", "lease_until", "lease"}}
        if job["status"] in {"review", "completed"}:
            query = self.db.collection("assignments").where("migration_job_id", "==", job_id).order_by("id")
            if after:
                query = query.start_after({"id": identifier(after)})
            found = list(query.limit(51).stream())
            result["assignments"] = [{"id": snap.id, "title": (snap.to_dict().get("snapshot") or {}).get("title", "이관 과제")}
                                     for snap in found[:50]]
            result["next_cursor"] = found[49].id if len(found) > 50 else None
        return result

    def cancel(self, actor, payload):
        self.authorize_job(actor, payload.get("job_id"))
        ref = self.ref("migrationV3Jobs", payload["job_id"])
        @self.identity._transactional
        def cancel(tx):
            job = row(ref, tx)
            if job["status"] == "completed":
                fail("완료된 자료는 기존 관리 화면에서 관리해 주세요.", "MIGRATION_STATE", 409)
            tx.update(ref, {"status": "cancelled", "cancelled_at": now()})
        cancel(self.db.transaction())
        return {"status": "cancelled", "note": "추가 처리를 중단했습니다. 생성된 자료는 교사 전용 초안으로 보존합니다."}

    def key(self, job, category, source):
        return digest([job["owner_id"], job["source_key"], job["target_class_id"], category, source])[:32]

    def record_mapping(self, job_id, category, source_id, target_id, target_field=None):
        raw_category = {"classes": "source", "answerVersions": "answer_versions",
                        "gradingResults": "grading_results", "attachments": "files",
                        "answerMedia": "files", "answerVersionMedia": "answer_version_media"}.get(category, category)
        original = row(self.items(job_id).document(digest(["assignments" if category == "assignment_snapshots" else raw_category, source_id])))
        source_hash = original.get("hash") if original else None
        if category == "problems" and source_id.startswith("snapshot-"):
            assignment = row(self.items(job_id).document(digest(["assignments", source_id[len("snapshot-"):]])))
            source_hash = digest(assignment["data"]["snapshot"]) if assignment else None
        self.ref("migrationV3Jobs", job_id).collection("mappings").document(digest([category, source_id])).set({
            "category": category, "source_id": source_id, "target_id": target_id,
            "source_hash": source_hash, "target_field": target_field})

    def related(self, job_id, category, field, value):
        return {snap.to_dict()["source_id"]: snap.to_dict()["data"] for snap in self.items(job_id)
                .where("category", "==", category).where("data."+field, "==", value).stream()}

    def put(self, collection, key, document, job_id, *, source_id=None):
        ref = self.ref(collection, key)
        document = {**document, "id": key, "migration_job_id": job_id,
                    "migration_origin": "local_unverified_history",
                    "migration_imported_at": row(self.ref("migrationV3Jobs", job_id))["created_at"].isoformat()}
        expected = digest(document)
        @self.identity._transactional
        def put(tx):
            existing = row(ref, tx)
            if existing:
                current = dict(existing)
                current.pop("migration_hash", None)
                if existing.get("migration_hash") != expected or digest(current) != expected:
                    fail("이관 중 온라인 자료가 변경되었습니다.", "MIGRATION_CONFLICT", 409)
            else:
                tx.create(ref, {**document, "migration_hash": expected})
        put(self.db.transaction())
        self.record_mapping(job_id, document.get("category", collection), source_id or key, key)

    def make_problem(self, actor, job, raw, source, *, validate_only=False):
        original = copy.deepcopy(raw)
        original.pop("id", None)
        if "show_hint" in original and original["show_hint"] in (0, 1):
            original["show_hint"] = bool(original["show_hint"])
        if original.get("char_limit") == 0:
            original["char_limit"] = None
        if isinstance(original.get("question_config"), str):
            original["question_config"] = json.loads(original["question_config"] or "{}")
        rubrics = original.pop("rubrics", [])
        clean = []
        for rubric in rubrics:
            guide = rubric.get("level_guide") or {}
            if isinstance(guide, str):
                guide = json.loads(guide)
            clean.append({**rubric, "level_guide": guide, "student_description": ""})
        # Curriculum approval is deliberately not imported; retain original
        # descriptions in the historical provenance rather than forge review.
        key = digest([job["owner_id"], job["source_key"], job["target_class_id"], "problem", source])
        created = self.assessment.save_problem(actor, {"problem": original, "rubrics": clean,
                                                       "_migration_key": key}, validate_only=validate_only)
        if validate_only:
            created["created_at"] = raw.get("created_at") or job["created_at"].isoformat()
            created["updated_at"] = raw.get("updated_at") or created["created_at"]
            for index, rubric in enumerate(created["rubrics"]):
                rubric["id"] = digest([key, "rubric", index])[:32]
                if index < len(rubrics):
                    description = rubrics[index].get("student_description", "")
                    if not isinstance(description, str) or len(description)>2000:
                        fail("원본 학생용 기준을 확인해 주세요.")
                    rubric["student_description"] = description
            return created
        ref = self.ref("problems", created["id"])
        document = copy.deepcopy(row(ref))
        if not document.get("migration_descriptions_restored"):
            for index, original_rubric in enumerate(rubrics):
                description = original_rubric.get("student_description", "")
                if not isinstance(description, str) or len(description) > 2000:
                    fail("원본 학생용 평가 기준을 확인해 주세요.")
                document["rubrics"][index]["student_description"] = description
            origin = {"rubrics": document["rubrics"], "migration_descriptions_restored": True,
                      "source_created_at": raw.get("created_at"), "source_updated_at": raw.get("updated_at"),
                      "migration_job_id": job["id"], "migration_origin": "local_unverified_history",
                      "migration_imported_at": job["created_at"].isoformat()}
            ref.update(origin)
            document.update(origin)
        self.record_mapping(job["id"], "problems", source, created["id"])
        return document | {"id": created["id"]}

    def step(self, actor, payload):
        job_id = identifier(payload.get("job_id"))
        self.authorize_job(actor, job_id)
        ref = self.ref("migrationV3Jobs", job_id)
        lease = secrets.token_hex(16)
        @self.identity._transactional
        def claim(tx):
            job = row(ref, tx)
            if job["status"] != "running":
                fail("진행 중인 작업만 처리할 수 있습니다.", "MIGRATION_STATE", 409)
            if job.get("lease_until") and job["lease_until"] > now():
                fail("같은 이관 작업을 처리하고 있습니다.", "MIGRATION_BUSY", 409)
            tx.update(ref, {"lease": lease, "lease_until": now() + timedelta(seconds=90)})
        claim(self.db.transaction())
        try:
            job = row(ref)
            job["id"] = job_id
            data = ItemView(self, job_id)
            phase = job.get("phase", 0)
            category = job["phases"][phase]
            source = "class"
            has_next = False
            if category != "roster":
                kind = "files" if category.startswith("files_") else category.removeprefix("archive:")
                query = self.items(job_id).where("category", "==", kind).order_by("source_id")
                if job.get("after_source"):
                    query = query.start_after({"source_id": job["after_source"]})
                candidates = list(query.limit(2).stream())
                if not candidates:
                    fail("작업 순서의 원본 자료가 누락되었습니다.", "MIGRATION_REFERENCE_MISSING", 409)
                source = candidates[0].to_dict()["source_id"]
                has_next = len(candidates) > 1
            cursor = job.get("cursor", 0)
            # One operation per request bounds write transactions and allows
            # a lost response to be safely repeated using deterministic IDs.
            should_restore = True
            if category.startswith("files_"):
                attachment = data["files"][source]["kind"] == "attachment"
                should_restore = attachment if category == "files_attachment" else not attachment
            if should_restore:
                self.restore(actor, job_id, job, data, category, source)
            @self.identity._transactional
            def advance(tx):
                current = row(ref, tx)
                if current.get("lease") != lease:
                    fail("이관 작업의 처리 권한이 변경되었습니다.", "MIGRATION_CONFLICT", 409)
                next_phase = phase if has_next else phase+1
                updates = {"lease_until": None, "cursor": cursor+1,
                           "phase": next_phase, "after_source": source if has_next else None,
                           "last_error": None}
                if current["status"] == "running" and next_phase >= len(job["phases"]):
                    updates["status"] = "review"
                tx.update(ref, updates)
            advance(self.db.transaction())
        except Exception as error:
            # Keep the cursor, never put student content in diagnostic fields.
            ref.update({"lease_until": None, "last_error": getattr(error, "code", "MIGRATION_STEP_FAILED")})
            raise
        return self.status(actor, job_id)

    def restore(self, actor, job_id, job, data, category, source):
        key = lambda kind, sid: self.key(job, kind, sid)
        stamp = job["created_at"].isoformat()
        class_id = job["target_class_id"]
        if category == "roster":
            if job["target"]["new"]:
                self.classroom.create_class(actor, job["target"], migration_id=class_id)
            self.record_mapping(job_id, "classes", next(iter(data["source"])), class_id)
            return
        item = data[category][source] if not category.startswith(("files_", "archive:")) else {}
        if category == "students":
            if job["student_choices"][source] is None:
                self.classroom.save_student(actor, {"class_id": class_id, "name": item["name"],
                    "number": str(item.get("number") or "")}, migration_id=job["student_map"][source])
            self.record_mapping(job_id, "students", source, job["student_map"][source])
            return
        if category == "problems":
            self.make_problem(actor, job, item["problem"] | {"rubrics": item["rubrics"]}, source)
            return
        if category.startswith("files_"):
            meta = data["files"][source]
            content = self.file_bytes(job_id, source, meta)
            file_id = key("file", source)
            if meta["kind"] == "attachment":
                pid = key("problem", meta["problem_id"])
                att = {"owner_id": actor["id"], "problem_id": pid, "name": meta["name"],
                       "mime": meta["mime"], "sha256": meta["sha256"], "byte_size": len(content),
                       "storage_path": "attachments/"+file_id, "created_at": meta.get("created_at") or stamp}
                self.materials.bucket.blob(att["storage_path"]).upload_from_string(content, content_type=meta["mime"])
                self.put("attachments", file_id, att, job_id, source_id=source)
                p_ref = self.ref("problems", pid)
                problem = row(p_ref)
                attachments = [x for x in problem.get("attachments", []) if x["id"] != file_id]
                attachments.append({"id": file_id, "name": meta["name"], "mime": meta["mime"],
                                    "sha256": meta["sha256"], "bytes": len(content)})
                if len(attachments) > 5:
                    fail("문제당 첨부는 5개까지입니다.", status=413)
                p_ref.update({"attachments": attachments})
            else:
                aid = key("assignment", meta["assignment_id"])
                sid = job["student_map"][meta["student_id"]]
                att = {"assignment_id": aid, "student_id": sid, "answer_version_id": None,
                       "media_type": meta["media_type"], "file_name": meta["name"], "mime_type": meta["mime"],
                       "sha256": meta["sha256"], "byte_size": len(content), "metadata": {},
                       "storage_path": "media/"+file_id, "created_at": meta.get("created_at") or stamp}
                if meta.get("answer_version_id"):
                    att["answer_version_id"] = key("version", meta["answer_version_id"])
                self.materials.bucket.blob(att["storage_path"]).upload_from_string(content, content_type=meta["mime"])
                self.put("answerMedia", file_id, att, job_id, source_id=source)
            return
        if category == "assignments":
            pid = key("problem", item["problem_source_id"])
            snapshot = self.make_problem(actor, job, item["snapshot"], "snapshot-"+source, validate_only=True)
            snapshot["attachments"] = (row(self.ref("problems", pid)) or {}).get("attachments", [])
            snapshot.pop("_migration_key", None)
            snapshot["id"] = pid
            self.record_mapping(job_id, "assignment_snapshots", source, key("assignment", source), "snapshot")
            self.put("assignments", key("assignment", source), {
                "problem_id": pid, "class_id": class_id, "author_id": actor["id"],
                "student_id": job["student_map"].get(item.get("student_source_id")),
                "snapshot": snapshot, "status": "draft", "allow_late": False,
                "starts_at": item.get("starts_at"), "due_at": item.get("due_at"),
                "source_status": item.get("status"), "created_at": item.get("created_at") or stamp,
                "updated_at": stamp, "migration_reviewed": False}, job_id, source_id=source)
            return
        def answer_id(sid):
            answer = data["answers"][sid]
            return key("assignment", answer["assignment_id"]) + "__" + job["student_map"][answer["student_id"]]
        if category == "answers":
            self.put("answers", answer_id(source), {"assignment_id": key("assignment", item["assignment_id"]),
                "student_id": job["student_map"][item["student_id"]], "current_version": item["current_version"],
                "submission_status": item.get("submission_status", "draft"),
                "grading_status": "graded" if item.get("grading_status") == "published" else item.get("grading_status", "ungraded"),
                "submitted_at": item.get("submitted_at"), "created_at": item.get("created_at") or stamp,
                "updated_at": stamp}, job_id, source_id=source)
        elif category == "answer_versions":
            parent = data["answers"][item["answer_id"]]
            structured = item.get("structured_answer") or {}
            if isinstance(structured, str):
                structured = json.loads(structured)
            self.put("answerVersions", key("version", source), {"answer_id": answer_id(item["answer_id"]),
                "assignment_id": key("assignment", parent["assignment_id"]), "version": item["version"],
                "body": item.get("body", ""), "structured_answer": structured,
                "saved_at": item.get("saved_at"), "submitted_at": item.get("submitted_at"),
                "input_mode": "historical_import", "recorder_id": actor["id"], "transcribed_at": None}, job_id, source_id=source)
        elif category == "grading_results":
            version = data["answer_versions"][item["answer_version_id"]]
            parent = data["answers"][version["answer_id"]]
            assignment = row(self.ref("assignments", key("assignment", parent["assignment_id"])))
            local_rubrics = data["assignments"][parent["assignment_id"]]["snapshot"].get("rubrics", [])
            remote_rubrics = assignment["snapshot"].get("rubrics", [])
            rubric_map = {r["id"]: remote_rubrics[i]["id"] for i, r in enumerate(local_rubrics)}
            scores = {}
            related_scores = self.related(job_id, "grading_scores", "grading_id", source)
            for score in related_scores.values():
                if score["grading_id"] == source:
                    if score["rubric_id"] not in rubric_map:
                        fail("채점 기준 연결을 확인해 주세요.", "MIGRATION_REFERENCE_MISSING", 409)
                    scores[rubric_map[score["rubric_id"]]] = score["score"]
            related_feedbacks = self.related(job_id, "feedback", "grading_id", source)
            feedbacks = list(related_feedbacks.values())
            if len(feedbacks) > 1:
                fail("중복 피드백 원본을 확인해 주세요.", "MIGRATION_CONFLICT", 409)
            feedback = feedbacks[0] if feedbacks else {}
            self.put("gradingResults", key("grade", source), {"answer_id": answer_id(version["answer_id"]),
                "answer_version_id": key("version", item["answer_version_id"]), "grader_id": actor["id"],
                "confirmed": bool(item.get("confirmed")), "total_score": item.get("total_score"),
                "level": item.get("level"), "scores": scores, "feedback": feedback.get("body", ""),
                "public": False, "source_public": bool(feedback.get("public")), "auto_graded": False,
                "migration_order": item.get("migration_order", 0),
                "created_at": item.get("created_at") or stamp, "updated_at": item.get("updated_at") or stamp}, job_id, source_id=source)
            for score_id, score in related_scores.items():
                if score["grading_id"] == source:
                    self.record_mapping(job_id, "grading_scores", score_id, key("grade", source),
                                        "scores."+rubric_map[score["rubric_id"]])
            for feedback_id, feedback_row in related_feedbacks.items():
                if feedback_row["grading_id"] == source:
                    self.record_mapping(job_id, "feedback", feedback_id, key("grade", source), "feedback")
        elif category == "answer_version_media":
            self.put("answerVersionMedia", key("media-link", source), {
                "version_id": key("version", item["version_id"]), "media_id": key("file", item["media_id"])}, job_id, source_id=source)
        elif category.startswith("archive:"):
            kind = category.split(":", 1)[1]
            self.put("migrationRecords", key("archive:"+kind, source), {"owner_id": actor["id"],
                "target_class_id": class_id, "category": kind, "source_record_id": source,
                "record": data[kind][source], "review_state": "archived_not_activated",
                "imported_at": stamp}, job_id, source_id=source)

    def review(self, actor, payload):
        job_id = payload.get("job_id")
        job = self.authorize_job(actor, job_id)
        if job["status"] not in {"review", "completed"} or payload.get("confirmed") is not True:
            fail("이관 완료 후 결과를 확인해 주세요.", "MIGRATION_STATE", 409)
        selected = payload.get("assignment_ids")
        if not isinstance(selected, list) or not 1 <= len(selected) <= 50 or len(set(selected)) != len(selected):
            fail("한 번에 50개 이하의 과제를 선택해 주세요.")
        job_ref = self.ref("migrationV3Jobs", job_id)
        audit_ref = self.ref("auditLogs", secrets.token_hex(24))
        refs = [self.ref("assignments", aid) for aid in selected]
        @self.identity._transactional
        def publish_review(tx):
            current = row(job_ref, tx)
            assignments = [row(ref, tx) for ref in refs]
            if current["status"] not in {"review", "completed"}:
                fail("이관 상태가 변경되었습니다.", "MIGRATION_STATE", 409)
            if any(not a or a.get("migration_job_id") != job_id for a in assignments):
                fail("이관 작업의 과제만 선택할 수 있습니다.", "ACCESS_DENIED", 403)
            tx.update(job_ref, {"status": "completed", "reviewed_at": now()})
            for ref in refs:
                tx.update(ref, {"status": "closed", "migration_reviewed": True})
            tx.create(audit_ref, {"actor_id": actor["id"], "action": "migration_v3_review",
                "target_type": "migration", "target_id": job_id, "details": {"count": len(refs)}, "created_at": now()})
        publish_review(self.db.transaction())
        return self.status(actor, job_id)

    def cleanup(self, actor, payload):
        job_id = identifier(payload.get("job_id"))
        job = self.authorize_job(actor, job_id)
        if job["status"] not in {"completed", "cancelled"} or payload.get("confirmed") is not True:
            fail("검토 완료 또는 취소 후 임시본 정리를 확인해 주세요.", "MIGRATION_STATE", 409)
        if job.get("lease_until") and job["lease_until"] > now():
            fail("현재 항목 처리가 끝난 뒤 정리해 주세요.", "MIGRATION_BUSY", 409)
        job_ref = self.ref("migrationV3Jobs", job_id)
        removed = 0
        for snap in job_ref.collection("chunks").limit(20).stream():
            meta = snap.to_dict()
            path = f"migration-v3/{job_id}/{digest(meta['file_id'])}/{meta['offset']}"
            blob = self.materials.bucket.blob(path)
            if blob.exists():
                blob.delete()
            snap.reference.delete()
            removed += 1
        for snap in self.items(job_id).limit(20).stream():
            snap.reference.delete()
            removed += 1
        remaining = bool(list(job_ref.collection("chunks").limit(1).stream()) or list(self.items(job_id).limit(1).stream()))
        if not remaining:
            job_ref.update({"staging_cleaned": True, "staging_cleaned_at": now()})
        return {"removed": removed, "remaining": remaining,
                "note": "전송용 임시본만 정리합니다. 복원 자료·대응표·로컬 원본은 보존합니다."}
