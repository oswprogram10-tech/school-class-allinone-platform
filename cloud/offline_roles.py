"""Signed, device-bound role workspaces. Never export a database snapshot."""
import base64
import hashlib
import io
import json
import re
import stat
import time
import zipfile
from urllib.parse import urlsplit
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from .identity import IdentityError
from .offline_devices import APPS, WEEK, invalid, text, uuid_text, encode
from .offline_lessons import compact, string


def valid_online_origin(value):
    if not isinstance(value, str) or not value.isascii() or re.search(r"[\s;*]", value):
        return False
    try:
        parsed = urlsplit(value)
        return (parsed.scheme in {"https", "wss"} and bool(parsed.hostname) and not parsed.username
                and not parsed.password and not parsed.path and not parsed.query and not parsed.fragment
                and parsed.port not in (0,443) and not parsed.netloc.endswith(':')
                and parsed.netloc == parsed.netloc.lower() and value == parsed.scheme + "://" + parsed.netloc)
    except ValueError:
        return False


def authenticate(devices, envelope):
    devices.ready()
    try:
        if set(envelope) != {"credential", "payload", "proof"}: raise ValueError()
        signed = envelope["credential"]
        if set(signed) != {"key_id", "payload", "signature"} or signed["key_id"] != devices.key_id: raise ValueError()
        raw = string(signed["payload"], 100000)
        devices.signer.public_key().verify(base64.b64decode(signed["signature"], validate=True), b"thinkgrow.credential.v1\0" + raw.encode())
        grant = json.loads(raw)
        role = next(role for role, app in APPS.items() if app == grant["app_id"])
        now = int(time.time() * 1000)
        if (type(grant["protocol"]) is not int or grant["protocol"] != 1 or type(grant["epoch"]) is not int
                or not 0 < grant["expires_ms"] - grant["issued_ms"] <= WEEK
                or not grant["issued_ms"] <= now < grant["expires_ms"]): raise ValueError()
        payload = string(envelope["payload"], 65536)
        request = json.loads(payload)
        if set(request) != {"protocol", "action", "app_id", "subject_id", "device_id", "issued_ms", "request_id", "data"}: raise ValueError()
        if (type(request["protocol"]) is not int or request["protocol"] != 1
                or any(request[k] != grant[k] for k in ("app_id", "subject_id", "device_id"))
                or type(request["issued_ms"]) is not int or abs(now - request["issued_ms"]) > 300000
                or not isinstance(request["data"], dict)): raise ValueError()
        uuid_text(request["request_id"])
        public = base64.b64decode(grant["device_public_key"], validate=True)
        Ed25519PublicKey.from_public_bytes(public).verify(base64.b64decode(envelope["proof"], validate=True), b"thinkgrow.role-request.v1\0" + payload.encode())
    except Exception:
        raise IdentityError("기기 자격과 시간을 확인해 주세요.", 403, "OFFLINE_DEVICE_PROOF_REJECTED") from None
    snap = devices.db.collection("offlineDevices").document(uuid_text(grant["device_id"])).get()
    device = snap.to_dict() if snap.exists else {}
    if device.get("revoked") or any(device.get(k) != v for k, v in {
            "app_id": grant["app_id"], "subject_id": grant["subject_id"], "public_key": grant["device_public_key"], "epoch": grant["epoch"]}.items()):
        raise IdentityError("기기 등록을 갱신해 주세요.", 403, "OFFLINE_DEVICE_REVOKED")
    return devices.current(role, grant["subject_id"]), grant, request, now


def fields(row, names):
    return {key: row.get(key) for key in names.split()}


def answer_summary(problem, answer):
    config = problem.get("question_config") or {}
    kind = problem.get("question_type", "essay")
    if not isinstance(answer, dict): return ""
    def label(items, value):
        return next((str(item.get("text", "")) for item in items if item.get("id") == value), "항목을 온라인에서 확인하세요")
    if kind == "true_false": return "참" if answer.get("selected") is True else "거짓" if answer.get("selected") is False else ""
    if kind == "multiple_choice": return label(config.get("options", []), answer.get("selected_option_id"))
    if kind == "short_answer": return str(answer.get("text", ""))[:10000]
    if kind == "ordering": return " → ".join(label(config.get("items", []), value) for value in answer.get("ordered_item_ids", [])[:64])
    if kind == "matching": return "\n".join(label(config.get("left_items", []), p.get("left_id")) + " — " + label(config.get("right_items", []), p.get("right_id")) for p in answer.get("pairs", [])[:64])
    if kind == "fill_in_blank":
        values = answer.get("answers", {})
        if isinstance(values, dict): return "\n".join("빈칸 " + str(i + 1) + ": " + str(values.get(b.get("id"), ""))[:10000] for i, b in enumerate(config.get("blanks", [])[:64]))
    return ""


def game_bundle(raw, game_id, title, expected_hash, allow_online=False):
    """Only an explicitly declared, self-contained solo static host contract or approved online session contract."""
    if len(raw) > 1048576 or hashlib.sha256(raw).hexdigest() != expected_hash: raise invalid()
    files = {}
    total = 0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for entry in archive.infolist():
            if entry.is_dir(): continue
            name = entry.filename
            if (len(files) >= 128 or name in files or len(name) > 240 or not re.fullmatch(r"[A-Za-z0-9_.~/-]+", name)
                    or any(part in {"", ".", ".."} for part in name.split("/")) or ":" in name
                    or any(ord(c) < 32 for c in name) or entry.flag_bits & 1
                    or stat.S_ISLNK(entry.external_attr >> 16) or entry.file_size > 524288): raise invalid()
            total += entry.file_size
            if total > 1048576: raise invalid()
            content = archive.read(entry)
            files[name] = {"data": encode(content), "sha256": hashlib.sha256(content).hexdigest()}
    manifest = json.loads(base64.b64decode(files["manifest.json"]["data"]))
    offline = manifest.get("offline") or {}
    runtime = manifest.get("runtime") or {}
    is_offline_solo = (runtime.get("type") == "static" and offline.get("solo") is True and type(offline.get("host_api")) is int and offline["host_api"] == 1)
    if not is_offline_solo:
        if allow_online and (manifest.get("network_mode") == "online_session" or offline.get("network_mode") == "online_session" or offline.get("solo") is False):
            pass
        else:
            raise IdentityError("이 게임은 오프라인 단독 실행 계약을 지원하지 않습니다.", 409, "OFFLINE_GAME_UNSUPPORTED")
    entry = offline.get("entry")
    if not isinstance(entry, str) or entry not in files or not entry.endswith(".html"): raise invalid()
    network_mode = "offline_solo" if is_offline_solo else "online_session"
    return {"id": game_id, "title": string(title, 512), "version": text(manifest.get("version")),
            "runtime": "static", "host_api": 1, "entry": entry, "source_sha256": expected_hash, "files": files,
            "network_mode": network_mode}


class OfflineRoleService:
    def __init__(self, devices, engagement, games, marketplace):
        self.devices, self.engagement, self.games, self.marketplace = devices, engagement, games, marketplace

    def teacher(self, actor, data):
        assessment = self.devices.assessment()
        choices = assessment.list_assignments(actor)[:128]
        assignment_id = data.get("assignment_id")
        result = {"role": "teacher", "assignments": [fields(a, "id problem_title class_name") for a in choices], "selected": None}
        if assignment_id:
            assignment_id = text(assignment_id)
            view = assessment.submissions(actor, assignment_id)
            problem = view["problem"]
            rows = []
            for item in view["students"][:200]:
                version = item.get("version") or {}
                if not version.get("id") or item.get("submission_status") not in {"submitted", "resubmission_complete"}: continue
                answer = self.devices.db.collection("answers").document(item["id"]).get().to_dict() or {}
                rows.append({**fields(item, "student_id name number submission_status grade"),
                             "answer_version_id": version["id"], "body": string(version.get("body", ""), 100000),
                             "structured_answer": version.get("structured_answer") or {},
                             "answer_summary": answer_summary(problem, version.get("structured_answer") or {}),
                             "base_grading_revision": answer.get("grading_revision", "legacy")})
            result["selected"] = {"id": assignment_id, "title": problem.get("title", "수업"),
                    "prompt": string(problem.get("prompt", problem.get("body", "")), 100000),
                    "reference_answer": string(problem.get("model_answer", ""), 100000),
                    "evaluation_mode": problem.get("evaluation_mode", "score"),
                    "rubrics": [fields(r, "id label max_score description") for r in problem.get("rubrics", [])], "submissions": rows}
        return result

    def parent(self, actor):
        home = self.devices.guardians().home(actor)
        inbox = self.engagement().guardian_inbox(actor)
        # Both providers recheck active membership, link revision and publication.
        return {"role": "parent", "children": home["links"], "inbox": inbox["links"], "notice": inbox["notice"]}

    def catalog(self, actor, grant):
        if actor["role"] == "guardian": return []
        if actor["role"] == "teacher":
            return [{"id": row["id"], "title": row.get("title", "게임"), "version": row.get("version", ""),
                     "note": "설치할 때 승인·해시·오프라인 실행 계약을 다시 확인합니다."} for row in self.games().list_game_shares(actor)]
        rows = []
        for scope in grant["scopes"][:16]:
            assignment, _ = self.devices.assessment()._authorize_student_assignment(actor, scope["assignment_id"])
            if self.devices.scopes(actor, [scope["assignment_id"]])[0] != scope: continue
            snap = self.devices.db.collection("offlineGameAssignments").document(scope["assignment_id"]).get()
            row = snap.to_dict() if snap.exists else None
            if row:
                try:
                    teacher = self.devices.current("teacher", row.get("teacher_id"))
                    self.devices.assessment()._authorize_teacher_assignment(teacher, scope["assignment_id"], action="assign")
                except IdentityError:
                    continue
                rows.append(fields(row, "id title version assignment_id teacher_id source_sha256"))
        return rows

    def materials_catalog(self, actor, grant):
        if actor["role"] == "guardian": return []
        if actor["role"] == "teacher":
            materials = []
            try:
                docs = self.devices.db.collection("classMaterials").where("review_status", "==", "approved").limit(100).stream()
                for doc in docs:
                    m = doc.to_dict() or {}
                    from .class_materials import ClassMaterialsService
                    if not ClassMaterialsService._security_current(m):continue
                    materials.append({
                        "id": doc.id,
                        "title": m.get("title", ""),
                        "version": m.get("version", "1.0"),
                        "subtype": m.get("subtype", ""),
                        "app_kind": m.get("app_kind", ""),
                        "size_bytes": m.get("size", m.get("size_bytes", 0)),
                        "source_sha256": m.get("sha256", ""),
                        "offline_available": m.get("offline_available", True),
                        **fields(m, "security_policy signature_status scanner_verdict"),
                        "sha256": m.get("sha256", ""),
                        "filename": m.get("filename", ""),
                    })
            except Exception:
                pass
            return materials
        materials = []
        for scope in grant.get("scopes", [])[:16]:
            try:
                assignment, _ = self.devices.assessment()._authorize_student_assignment(actor, scope["assignment_id"])
                if self.devices.scopes(actor, [scope["assignment_id"]])[0] != scope: continue
                docs = self.devices.db.collection("offlineClassMaterialAssignments").where("assignment_id", "==", scope["assignment_id"]).stream()
                for doc in docs:
                    row = doc.to_dict() or {}
                    if row:
                        try:
                            teacher = self.devices.current("teacher", row.get("teacher_id"))
                            self.devices.assessment()._authorize_teacher_assignment(teacher, scope["assignment_id"], action="assign")
                        except IdentityError:
                            continue
                        from .class_materials import ClassMaterialsService
                        current = self.devices.db.collection("classMaterials").document(row["id"]).get()
                        current = current.to_dict() if current.exists else {}
                        if current.get("review_status") != "approved" or current.get("sha256") != row.get("source_sha256") or not ClassMaterialsService._security_current(current):continue
                        materials.append({**fields(row, "id title version assignment_id teacher_id source_sha256 subtype app_kind filename size_bytes"), **fields(current, "offline_available security_policy signature_status scanner_verdict")})
            except Exception:
                continue
        return materials

    def download(self, actor, grant, data):
        game_id = text(data.get("game_id"))
        owner = actor
        expected_hash = None
        if actor["role"] == "student":
            match = next((row for row in self.catalog(actor, grant) if row["id"] == game_id and row["assignment_id"] == data.get("assignment_id")), None)
            if not match: raise IdentityError("배정된 게임만 준비할 수 있습니다.", 403, "OFFLINE_SCOPE_DENIED")
            owner = self.devices.current("teacher", match["teacher_id"])
            expected_hash = match["source_sha256"]
        elif actor["role"] != "teacher": raise invalid()
        package = self.marketplace().download(owner, "game", game_id)
        if expected_hash and expected_hash != package["sha256"]:
            raise IdentityError("배정된 게임 판본이 변경되었습니다.", 409, "VERSION_MISMATCH")
        allow_online = bool(data.get("allow_online", False))
        return game_bundle(package["data"], game_id, package["filename"], package["sha256"], allow_online=allow_online)

    def exchange(self, envelope):
        actor, grant, request, now = authenticate(self.devices, envelope)
        action, data = request["action"], request["data"]
        if action == "workspace":
            if set(data) - {"assignment_id"}: raise invalid()
            result = self.teacher(actor, data) if actor["role"] == "teacher" else self.parent(actor) if actor["role"] == "guardian" else {"role": "student"}
            result["games"] = self.catalog(actor, grant)
            result["materials"] = self.materials_catalog(actor, grant)
        elif action == "grade" and actor["role"] == "teacher":
            result = self.devices.assessment().grade(actor, data, offline={"request_id": request["request_id"],
                    "device_id": grant["device_id"], "epoch": grant["epoch"], "hash": hashlib.sha256(compact(data).encode()).hexdigest()})
        elif action == "parent_reply" and actor["role"] == "guardian":
            if set(data) != {"link_id", "body", "link_revision"}: raise invalid()
            link = self.engagement()._require_guardian_link(actor, data["link_id"])
            if link.get("link_revision") != data["link_revision"]: raise IdentityError("자녀 연결이 변경되었습니다.", 409, "ACTIVE_LINK_REQUIRED")
            result = self.engagement().send_guardian_message(actor, data, operation_id=request["request_id"],
                    device_context={"device_id": grant["device_id"], "epoch": grant["epoch"]})
        elif action in {"parent_read", "notice_read", "notice_reply"} and actor["role"] == "guardian":
            method = {"parent_read": "mark_guardian_read", "notice_read": "mark_notice_read", "notice_reply": "reply_notice"}[action]
            result = getattr(self.engagement(), method)(actor, data)
        elif action == "install_game":
            result = {"game": self.download(actor, grant, data)}
        elif action == "game_session":
            game_id = text(data.get("game_id"))
            if actor["role"] == "student":
                assignment_id = text(data.get("assignment_id"))
                match = next((row for row in self.catalog(actor, grant) if row["id"] == game_id and row["assignment_id"] == assignment_id), None)
                if not match: raise IdentityError("배정된 게임만 실행할 수 있습니다.", 403, "OFFLINE_SCOPE_DENIED")
            elif actor["role"] != "teacher":
                raise invalid()

            # Online execution must re-evaluate current publication, reviewer
            # approval and the student's pinned package, just like installation.
            self.download(actor, grant, {**data, "allow_online": True})
            allowed_origins = []
            snap = self.devices.db.collection("gameShares").document(game_id).get()
            if snap.exists:
                gdoc = snap.to_dict() or {}
                origins = gdoc.get("allowed_origins")
                if isinstance(origins, list):
                    if len(origins) > 10 or not all(valid_online_origin(o) for o in origins):
                        raise IdentityError("게임의 허용 연결 주소를 확인해 주세요.", 409, "INVALID_GAME_ORIGINS")
                    allowed_origins = origins
            if not allowed_origins:
                allowed_origins = ["https://schoolclassscorecheck.web.app", "https://thinkgrow.kr"]

            ticket_payload = {
                "protocol": 1,
                "game_id": game_id,
                "device_id": grant["device_id"],
                "subject_id": actor["id"],
                "credential_epoch": grant["epoch"],
                "issued_ms": now,
                "expires_ms": now + 1800000,
                "allowed_origins": allowed_origins,
            }
            raw_ticket = compact(ticket_payload)
            ticket_sig = self.devices.signer.sign(b"thinkgrow.game-session.v1\0" + raw_ticket.encode())
            session_token = json.dumps({
                "key_id": self.devices.key_id,
                "payload": raw_ticket,
                "signature": encode(ticket_sig),
            })
            result = {
                "game_id": game_id,
                "session_token": session_token,
                "expires_ms": now + 1800000,
                "allowed_origins": allowed_origins,
            }
        elif action == "material_session":
            material_id = text(data.get("material_id"))
            rows = self.materials_catalog(actor, grant)
            match = next((r for r in rows if r["id"] == material_id and (actor["role"] == "teacher" or r.get("assignment_id") == data.get("assignment_id"))), None)
            if not match:raise IdentityError("승인·배정된 앱만 실행할 수 있습니다.",403,"OFFLINE_SCOPE_DENIED")
            snap = self.devices.db.collection("classMaterials").document(material_id).get()
            mat = snap.to_dict() or {}
            from .class_materials import ClassMaterialsService
            if mat.get("review_status") != "approved" or not ClassMaterialsService._security_current(mat):raise invalid()
            origins = (mat.get("app_meta") or {}).get("allowed_origins", [])
            if len(origins)>10 or not all(valid_online_origin(o) for o in origins):raise invalid()
            payload = compact({"protocol":1,"game_id":material_id,"device_id":grant["device_id"],"subject_id":actor["id"],"credential_epoch":grant["epoch"],"issued_ms":now,"expires_ms":now+1800000,"allowed_origins":origins})
            result = {"session_token":json.dumps({"key_id":self.devices.key_id,"payload":payload,"signature":encode(self.devices.signer.sign(b"thinkgrow.material-session.v1\0"+payload.encode()))})}
        elif action == "assign_game" and actor["role"] == "teacher":
            assignment_id = text(data.get("assignment_id"))
            self.devices.assessment()._authorize_teacher_assignment(actor, assignment_id, action="assign")
            game = self.download(actor, grant, data)
            result = {"id": game["id"], "title": game["title"], "version": game["version"], "source_sha256": game["source_sha256"],
                      "assignment_id": assignment_id, "teacher_id": actor["id"]}
            self.devices.db.collection("offlineGameAssignments").document(assignment_id).set(result)
        elif action == "assign_material" and actor["role"] == "teacher":
            assignment_id = text(data.get("assignment_id"))
            material_id = text(data.get("material_id"))
            self.devices.assessment()._authorize_teacher_assignment(actor, assignment_id, action="assign")
            snap = self.devices.db.collection("classMaterials").document(material_id).get()
            if not snap.exists:
                raise IdentityError("수업 자료를 찾을 수 없습니다.", 404, "MATERIAL_NOT_FOUND")
            mat = snap.to_dict() or {}
            from .class_materials import ClassMaterialsService
            if mat.get("review_status") != "approved" or not ClassMaterialsService._security_current(mat):
                raise IdentityError("승인된 자료만 배정할 수 있습니다.", 403, "MATERIAL_NOT_APPROVED")
            result = {
                "id": material_id, "title": mat.get("title", ""), "version": mat.get("version", "1.0"),
                "source_sha256": mat.get("sha256", ""), "subtype": mat.get("subtype", ""),
                "app_kind": mat.get("app_kind", ""), "filename": mat.get("filename", ""),
                "size_bytes": mat.get("size", mat.get("size_bytes", 0)), "offline_available": mat.get("offline_available",True), "assignment_id": assignment_id,
                "teacher_id": actor["id"], "assigned_at": now
            }
            doc_key = f"{assignment_id}_{material_id}"
            self.devices.db.collection("offlineClassMaterialAssignments").document(doc_key).set(result)
        elif action == "download_material_chunk":
            material_id = text(data.get("material_id"))
            offset = int(data.get("offset", 0))
            length = min(max(1, int(data.get("length", 262144))), 524288)
            if offset < 0: raise invalid()
            expected_hash = None
            owner = actor
            if actor["role"] == "student":
                assignment_id = text(data.get("assignment_id"))
                match = next((row for row in self.materials_catalog(actor, grant) if row["id"] == material_id and row["assignment_id"] == assignment_id), None)
                if not match: raise IdentityError("배정된 수업 자료만 다운로드할 수 있습니다.", 403, "OFFLINE_SCOPE_DENIED")
                expected_hash = match["source_sha256"]
                owner = self.devices.current("teacher", match["teacher_id"])
            elif actor["role"] != "teacher":
                raise invalid()
            snap = self.devices.db.collection("classMaterials").document(material_id).get()
            if not snap.exists: raise IdentityError("수업 자료를 찾을 수 없습니다.", 404, "MATERIAL_NOT_FOUND")
            mat = snap.to_dict() or {}
            from .class_materials import ClassMaterialsService
            if (mat.get("review_status") != "approved" or not ClassMaterialsService._security_current(mat)) and (actor["role"]=="student" or mat.get("owner_id") != owner["id"]):
                raise IdentityError("승인되지 않았거나 철회된 자료입니다.", 403, "MATERIAL_UNAVAILABLE")
            if expected_hash and mat.get("sha256") != expected_hash:
                raise IdentityError("배정된 자료 판본이 변경되었습니다.", 409, "VERSION_MISMATCH")
            mp = self.marketplace()
            if not getattr(mp, "class_materials", None):
                raise IdentityError("수업 자료 서비스를 사용할 수 없습니다.", 503, "SERVICE_UNAVAILABLE")
            range_header = f"bytes={offset}-{offset + length - 1}"
            dl = mp.class_materials.download(owner, material_id, range_header=range_header,bounded_range=True)
            chunk_bytes = dl["data"]
            result = {
                "material_id": material_id,
                "offset": offset,
                "length": len(chunk_bytes),
                "total_size": dl["size"],
                "sha256": dl["sha256"],
                "filename": dl["filename"],
                "chunk_data_b64": base64.b64encode(chunk_bytes).decode()
            }
        else: raise IdentityError("이 계정에서 사용할 수 없는 기능입니다.", 403, "ACCESS_DENIED")
        reply = {"protocol": 1, "app_id": grant["app_id"], "subject_id": actor["id"], "device_id": grant["device_id"],
                 "credential_epoch": grant["epoch"], "issued_ms": now, "expires_ms": grant["expires_ms"],
                 "request_id": request["request_id"], "action": action, "data": result}
        raw = compact(reply)
        if len(raw.encode()) > 1900000: raise IdentityError("자료를 나누어 준비해 주세요.", 413, "OFFLINE_WORKSPACE_TOO_LARGE")
        return {"reply": {"key_id": self.devices.key_id, "payload": raw,
                          "signature": encode(self.devices.signer.sign(b"thinkgrow.role-reply.v1\0" + raw.encode()))}}
