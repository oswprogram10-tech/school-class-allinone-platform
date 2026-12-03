"""Owner-scoped draft/template compatibility for the existing teacher UI."""
from datetime import datetime, timezone
import hashlib
import json
import uuid

from .identity import IdentityError, _field
from . import core_store


class TeacherToolsService:
    def __init__(self, identity):
        self.identity, self.db = identity, identity.db

    def owner(self, actor):
        if actor.get("role") != "teacher":
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        snap = self.db.collection("teachers").document(actor["id"]).get()
        if not snap.exists:
            raise IdentityError("교사 계정을 확인해 주세요.", 403, "ACCOUNT_INACTIVE")
        self.identity._teacher_profile(snap.to_dict()["uid"])
        return actor["id"]

    def read(self, actor, action, query):
        owner = self.owner(actor)
        if action == "archived-problems":
            return [{**s.to_dict(), "id": s.id} for s in self.db.collection("problems").where("author_id", "==", owner).stream()
                    if s.to_dict().get("status") == "archived"]
        collection = "teacherDrafts" if action == "drafts" else "teacherLibraries"
        return [{**s.to_dict(), "id": s.id} for s in self.db.collection(collection).where("owner_id", "==", owner).stream()
                if s.to_dict().get("active", True) and (action == "drafts" or not query.get("kind") or s.to_dict().get("kind") == query["kind"][0])]

    def write(self, actor, action, payload):
        owner = self.owner(actor)
        now = datetime.now(timezone.utc)
        if action == "problem-archive":
            problem_id = _field(payload.get("problem_id"), "문제 ID", 128)
            if "/" in problem_id:
                raise IdentityError("문제 ID를 확인해 주세요.")
            ref = self.db.collection("problems").document(problem_id)
            tx = self.db.transaction()
            @self.identity._transactional
            def archive(transaction):
                snap = ref.get(transaction=transaction)
                if not snap.exists or snap.to_dict().get("author_id") != owner:
                    raise IdentityError("본인 문제만 변경할 수 있습니다.", 403, "ACCESS_DENIED")
                transaction.update(ref, {"status": "active" if payload.get("restore") is True else "archived", "updated_at": now})
                transaction.set(core_store.audit_log_doc(self.db, uuid.uuid4().hex), {
                    "actor_id": owner, "action": action, "target_id": problem_id, "created_at": now})
            archive(tx)
            return {"id": problem_id, "saved": True}
        document = payload.get("document")
        if not isinstance(document, dict) or len(json.dumps(document, ensure_ascii=False).encode()) > 128 * 1024:
            raise IdentityError("저장할 초안·템플릿 내용을 확인해 주세요.")
        row = {"owner_id": owner, "document": document, "updated_at": now, "active": True}
        if action == "problem-draft":
            key = _field(payload.get("key", "new"), "초안 키", 128)
            row["key"] = key
            ref = self.db.collection("teacherDrafts").document(hashlib.sha256((owner + "\0" + key).encode()).hexdigest())
        else:
            row.update(title=_field(payload.get("title"), "템플릿 이름", 200), kind=_field(payload.get("kind"), "종류", 40))
            ref = self.db.collection("teacherLibraries").document(uuid.uuid4().hex)
        ref.set(row)
        return {"id": ref.id, "saved": True}
