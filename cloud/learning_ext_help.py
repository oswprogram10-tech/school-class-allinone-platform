"""Class-time help-request queue operations (A09) for ``LearningExtensionsService``.

``LearningExtensionsService`` in ``cloud/learning_extensions.py`` inherits ``HelpRequestsMixin``.
Rule: this module never imports ``cloud.learning_extensions`` (that module imports this one).
"""

from datetime import datetime, timezone

from .identity import IdentityError
from .learning_common import safe_id as _safe_id
from . import help_requests
from . import core_store


class HelpRequestsMixin:
    """Help-request queue; rules stay in help_requests, audit remains service-owned."""

    # --------------------------------------------------------------------------
    # A09 Help-request queue (rules in help_requests.py; reads, writes,
    # authorization, transactions and audit stay here)
    # --------------------------------------------------------------------------
    @staticmethod
    def _help_request_id(context_type, context_id, student_id):
        return help_requests.request_id(context_type, context_id, student_id)

    @staticmethod
    def _help_request_key(request_id):
        return help_requests.request_key(request_id)

    @staticmethod
    def _help_request_identity(doc):
        return help_requests.request_identity(doc)

    @staticmethod
    def _help_request_ref(value):
        return help_requests.request_ref(value)

    def _help_stored_request_id(self, student_id, context_type, context_id, class_id):
        """Exact stored document id for a logical request, whatever its id format."""
        found = []
        for snap in self.db.collection("helpRequests").where("student_id", "==", student_id).stream():
            doc = snap.to_dict() or {}
            if (doc.get("class_id") == class_id
                    and doc.get("context_type") == context_type
                    and doc.get("context_id") == context_id):
                found.append(snap.id)
        return sorted(found)[0] if found else None

    @staticmethod
    def _help_status_label(status):
        return help_requests.status_label(status)

    def _help_context_title(self, context_type, context_id, class_id=None):
        if context_type == "assignment":
            snap = self.db.collection("assignments").document(context_id).get()
            doc = snap.to_dict() if snap.exists else {}
            return ((doc.get("snapshot") or {}).get("title") or "과제")
        if context_type == "inquiry":
            snap = self.db.collection("inquiryActivities").document(context_id).get()
            doc = snap.to_dict() if snap.exists else {}
            return doc.get("title") or "탐구 활동"
        if context_type == "game":
            try:
                from .game_service import _game_report_label
                return _game_report_label(context_id)[0]
            except Exception:
                return context_id
        return context_id

    def _help_public(self, doc, *, class_name=None, student_name=None):
        return help_requests.public_view(doc, class_name=class_name, student_name=student_name)

    def _help_active_memberships(self, student_id):
        class_ids = []
        for snap in core_store.class_membership_collection(self.db).where("student_id", "==", student_id).stream():
            doc = snap.to_dict() or {}
            if doc.get("active") is not True or not isinstance(doc.get("class_id"), str):
                continue
            room = core_store.class_doc(self.db, doc["class_id"]).get()
            if room.exists and (room.to_dict() or {}).get("active") is True:
                class_ids.append(doc["class_id"])
        return class_ids

    def _help_latest_reflections(self, assignment_id):
        """Latest reflection per student, retained only when that latest choice is need_help."""
        stream = self.db.collection("selfReflections").where("assignment_id", "==", assignment_id).stream()
        return help_requests.latest_need_help((snap.id, snap.to_dict() or {}) for snap in stream)

    def _help_legacy_doc(self, assignment_id, student_id, class_id):
        """Synthesize a read-only request from an explicit legacy need_help reflection.

        Nothing is written while reading. The stable document is materialized only
        when a teacher changes status, and the reflection record is never modified.
        """
        a_snap = self.db.collection("assignments").document(assignment_id).get()
        assignment = a_snap.to_dict() if a_snap.exists else None
        if not help_requests.legacy_assignment_usable(assignment, class_id):
            return None
        reflection = self._help_latest_reflections(assignment_id).get(student_id)
        if not reflection:
            return None
        return help_requests.legacy_request(
            assignment_id, student_id, class_id, assignment, reflection,
            self._help_student_name(student_id), datetime.now(timezone.utc))

    def _help_student_name(self, student_id):
        snap = self.db.collection("students").document(student_id).get()
        return (snap.to_dict() or {}).get("name", "학생") if snap.exists else "학생"

    def _help_context_for_student(self, actor, payload):
        student_id = self._student(actor)
        context_type = help_requests.context_type_from(payload.get("context_type"))
        context_id = _safe_id(payload.get("context_id"), "활동 ID")
        requested_class = payload.get("class_id")
        requested_class = _safe_id(requested_class, "학급 ID") if requested_class else None

        if context_type == "assignment":
            assignment, problem = self.assessment._authorize_student_assignment(actor, context_id)
            class_id = assignment.get("class_id", "")
            title = problem.get("title") or "과제"
        elif context_type == "inquiry":
            snap = self.db.collection("inquiryActivities").document(context_id).get()
            activity = snap.to_dict() if snap.exists else None
            if not activity or activity.get("status") in {"deleted", "archived"}:
                raise IdentityError("탐구 활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
            class_id = activity.get("class_id", "")
            self.identity.authorize_student_class(student_id, class_id)
            title = activity.get("title") or "탐구 활동"
        else:
            if not requested_class:
                raise IdentityError("게임 도움 요청에는 학급 정보가 필요합니다.", 400, "INVALID_REQUEST")
            class_id = requested_class
            self.identity.authorize_student_class(student_id, class_id)
            running = False
            for snap in (self.db.collection("gameRooms")
                         .where("class_id", "==", class_id)
                         .where("status", "==", "running")
                         .stream()):
                if (snap.to_dict() or {}).get("game_id") == context_id:
                    running = True
                    break
            if not running:
                raise IdentityError("이 학급에서 진행 중인 게임이 아닙니다.", 409, "GAME_NOT_RUNNING")
            title = self._help_context_title("game", context_id, class_id)

        if requested_class and requested_class != class_id:
            raise IdentityError("활동의 학급 정보가 일치하지 않습니다.", 403, "CLASS_ACCESS_DENIED")
        return {
            "student_id": student_id,
            "class_id": class_id,
            "context_type": context_type,
            "context_id": context_id,
            "context_title": title,
        }

    def get_help_requests(self, actor, class_id):
        """Teacher view of one class's help queue; never a class-wide public list."""
        class_id = _safe_id(class_id, "학급")
        uid = self._teacher_uid(actor)
        room = self.identity.authorize_teacher_class(uid, class_id, action="read", roster=True)
        class_name = room.get("name") or "학급"

        student_names = {}
        for snap in core_store.class_membership_collection(self.db).where("class_id", "==", class_id).stream():
            doc = snap.to_dict() or {}
            if doc.get("active") is not True:
                continue
            sid = doc.get("student_id")
            if sid:
                student_names[sid] = self._help_student_name(sid)

        docs = {}
        identities = set()
        for snap in self.db.collection("helpRequests").where("class_id", "==", class_id).stream():
            doc = snap.to_dict() or {}
            if doc.get("class_id") != class_id:
                continue
            doc["id"] = snap.id
            identity = self._help_request_identity(doc)
            if identity:
                if identity in identities:
                    continue
                identities.add(identity)
            docs[doc["id"]] = doc

        for a_snap in self.db.collection("assignments").where("class_id", "==", class_id).stream():
            assignment_id = a_snap.id
            for student_id in self._help_latest_reflections(assignment_id):
                identity = ("assignment", assignment_id, student_id)
                if identity in identities:
                    continue
                legacy = self._help_legacy_doc(assignment_id, student_id, class_id)
                if legacy:
                    legacy["student_name"] = student_names.get(student_id) or legacy["student_name"]
                    docs[legacy["id"]] = legacy
                    identities.add(identity)

        items = [
            self._help_public(doc, class_name=class_name, student_name=student_names.get(doc.get("student_id")))
            for doc in docs.values()
        ]
        return {"class_id": class_id, "class_name": class_name, **help_requests.queue_view(items)}

    def get_my_help_requests(self, actor, class_id=None, context_type=None, context_id=None):
        """Student view of only that student's own requests."""
        student_id = self._student(actor)
        if class_id:
            class_id = _safe_id(class_id, "학급")
            self.identity.authorize_student_class(student_id, class_id)
            allowed = [class_id]
        else:
            allowed = self._help_active_memberships(student_id)
        allowed_set = set(allowed)

        if context_type:
            context_type = help_requests.context_type_from(context_type)
        if context_id:
            context_id = _safe_id(context_id, "활동 ID")

        docs = {}
        identities = set()
        for snap in self.db.collection("helpRequests").where("student_id", "==", student_id).stream():
            doc = snap.to_dict() or {}
            if doc.get("class_id") not in allowed_set:
                continue
            if context_type and doc.get("context_type") != context_type:
                continue
            if context_id and doc.get("context_id") != context_id:
                continue
            doc["id"] = snap.id
            identity = self._help_request_identity(doc)
            if identity:
                if identity in identities:
                    continue
                identities.add(identity)
            docs[doc["id"]] = doc

        for cid in allowed:
            for a_snap in self.db.collection("assignments").where("class_id", "==", cid).stream():
                if a_snap.to_dict().get("status") == "draft":
                    continue
                assignment_id = a_snap.id
                if context_type and context_type != "assignment":
                    continue
                if context_id and context_id != assignment_id:
                    continue
                if not self._help_latest_reflections(assignment_id).get(student_id):
                    continue
                identity = ("assignment", assignment_id, student_id)
                if identity in identities:
                    continue
                legacy = self._help_legacy_doc(assignment_id, student_id, cid)
                if legacy:
                    docs[legacy["id"]] = legacy
                    identities.add(identity)

        return help_requests.queue_view([self._help_public(doc) for doc in docs.values()])

    def create_student_help_request(self, actor, payload):
        context = self._help_context_for_student(actor, payload)
        student_id = context["student_id"]
        request_id = (
            self._help_stored_request_id(
                student_id, context["context_type"], context["context_id"], context["class_id"]
            )
            or self._help_request_id(context["context_type"], context["context_id"], student_id)
        )
        now = datetime.now(timezone.utc)
        student_name = self._help_student_name(student_id)
        holder = {}

        tx = self.db.transaction()

        @self.identity._transactional
        def persist(t):
            ref = self.db.collection("helpRequests").document(request_id)
            snap = ref.get(transaction=t)
            existing = snap.to_dict() if snap.exists else None
            doc, holder["response"] = help_requests.student_request(
                existing, request_id, context, student_name, now)
            if doc is not None:
                t.set(ref, doc)

        persist(tx)
        response = holder["response"]
        if response["created"] or response["reopened"]:
            self._create_audit(
                student_id,
                "help_request_reopen" if response["reopened"] else "help_request_create",
                "help_request",
                request_id,
                {
                    "class_id": context["class_id"],
                    "context_type": context["context_type"],
                    "context_id": context["context_id"],
                    "created": response["created"],
                    "reopened": response["reopened"],
                },
            )
        return response

    def update_help_request_status(self, actor, payload):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        request_id = self._help_request_ref(payload.get("request_id"))
        target = help_requests.status_target_from(payload.get("status"))
        room = self.identity.authorize_teacher_class(uid, class_id, action="read", roster=True)
        teacher_name = self.identity._teacher_profile(uid).get("name") or "교사"

        legacy = None
        snap = self.db.collection("helpRequests").document(request_id).get()
        if not snap.exists:
            identity = self._help_request_key(request_id)
            if identity:
                context_type, context_id, student_id = identity
                stored_id = self._help_stored_request_id(
                    student_id, context_type, context_id, class_id
                )
                if stored_id and stored_id != request_id:
                    request_id = stored_id
                    snap = self.db.collection("helpRequests").document(request_id).get()
                if not snap.exists and context_type == "assignment":
                    legacy = self._help_legacy_doc(context_id, student_id, class_id)
            if not snap.exists and legacy is None:
                raise IdentityError("도움 요청을 찾을 수 없습니다.", 404, "HELP_REQUEST_NOT_FOUND")
        now = datetime.now(timezone.utc)
        holder = {}

        tx = self.db.transaction()

        @self.identity._transactional
        def persist(t):
            ref = self.db.collection("helpRequests").document(request_id)
            current_snap = ref.get(transaction=t)
            if current_snap.exists:
                doc = current_snap.to_dict()
            elif legacy is not None:
                doc = dict(legacy)
            else:
                raise IdentityError("도움 요청을 찾을 수 없습니다.", 404, "HELP_REQUEST_NOT_FOUND")
            new_doc, holder["response"] = help_requests.status_change(
                doc, request_id, class_id, target, teacher_id, teacher_name,
                room.get("name") or "학급", now)
            holder["changed"] = new_doc is not None
            if new_doc is not None:
                t.set(ref, new_doc)

        persist(tx)
        response = holder["response"]
        if holder.get("changed"):
            self._create_audit(
                teacher_id,
                "help_request_acknowledged" if target == "acknowledged" else "help_request_resolved",
                "help_request",
                request_id,
                {
                    "class_id": class_id,
                    "student_id": response.get("student_id"),
                    "context_type": response.get("context_type"),
                    "context_id": response.get("context_id"),
                    "status": target,
                },
            )
        return response
