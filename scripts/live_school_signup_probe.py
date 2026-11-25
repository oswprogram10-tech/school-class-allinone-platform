"""Authorized synthetic production signup probe. Credentials remain in memory.

Uses a one-seat synthetic school invite issued by the real administrator UI.
Pauses for normal administrator approval; never edits an approval in Firestore.
On completion or failure, removes only the exact synthetic school/account data.
Audit/idempotency logs and hashed TTL rate-limit records are retained.
Default probe mode does not set deployment flags. Release mode requires the exact
image at 100% traffic and tests both direct and Hosting endpoints before activation.
"""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
import time
from urllib.parse import urlsplit

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
PROJECT = "schoolclassscorecheck"
REGISTRY = "thinkgrow-school-registry"
GCLOUD = r"C:\Users\oswtv\AppData\Local\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd"


class OperatorRequests:
    """Refresh the operator's existing CLI login after long approval waits."""
    def __init__(self,client=None,session=None):
        from scripts.school_signup_release import GcloudClient
        self.client=client or GcloudClient();self.session=session or requests.Session()
    def request(self,method,url,**kwargs):
        if urlsplit(url).hostname not in {'firestore.googleapis.com','identitytoolkit.googleapis.com'}:
            raise RuntimeError('Operator credential destination refused')
        for attempt in range(2):
            response=self.session.request(method,url,headers={
                'Authorization':'Bearer '+self.client.access_token(),'x-goog-user-project':PROJECT},timeout=25,**kwargs)
            if response.status_code!=401 or attempt:return response
            self.client.token=None;self.client.token_expires_at=0


def field_values(doc):
    def decode(value):
        for kind in ("stringValue", "integerValue", "booleanValue", "timestampValue"):
            if kind in value:
                return int(value[kind]) if kind == "integerValue" else value[kind]
        return None
    return {key: decode(value) for key, value in doc.get("fields", {}).items()}


def _authorized_synthetic_school(name):
    return isinstance(name, str) and (
        name.startswith("합성 운영검증 학교 20261022-")
        or name.startswith("합성 운영검증 학교 20261105-")
        or name.startswith("합성 운영검증 학교 20261107-")
        or name.startswith("합성 운영검증 학교 20261108-")
        or name.startswith("합성 운영검증 학교 20261114-")
        or name.startswith("합성 운영검증 학교 20261115-")
        or name.startswith("합성 운영검증 학교 20261118-")
        or name.startswith("합성 운영검증 학교 20261125-")
        or name.startswith("합성 운영검증 학교 20261126-")
        or name in {
            "합성 운영검증 학교 20261030-출시검증",
            "합성 운영검증 학교 20261031-PortOne-배포",
            "합성 운영검증 학교 20261031-게임공개검증",
            "합성 운영검증 학교 20261031_2-게임공개검증",
        }
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--school-id", required=True)
    parser.add_argument("--invite-code", required=True)
    parser.add_argument("--verify-release", action="store_true")
    parser.add_argument("--activate-after", action="store_true")
    parser.add_argument("--verify-app-logins", action="store_true")
    args = parser.parse_args()
    if args.activate_after and not args.verify_release:
        parser.error("--activate-after requires --verify-release")
    if args.verify_app_logins and args.verify_release:
        parser.error("App login verification uses the separately staged active rollout, not maintenance activation")
    return run_probe(args)


def run_probe(args):
    try:
        return _run_probe(args)
    except BaseException:
        # Cleanup failures must also revoke readiness and restore known-good traffic.
        if getattr(args, "verify_release", False):
            from scripts import firebase_deploy as deployment
            from scripts import school_signup_release as gate
            state = deployment.load_state()
            gate.invalidate()
            gate.route(gate.GcloudClient(), state["previous_ready_revision"])
        raise


def _run_probe(args):
    base = args.base_url.rstrip("/")
    if base not in {"https://schoolclassscorecheck.web.app", "https://signupcheck---think-grow-api-hsadavgjkq-uc.a.run.app"}:
        raise RuntimeError("Probe target is not an approved teacher endpoint")
    operator = OperatorRequests()
    account_api = "https://identitytoolkit.googleapis.com/v1/projects/" + PROJECT + "/accounts:"
    db_api = "https://firestore.googleapis.com/v1/projects/" + PROJECT + "/databases/"
    email = "thinkgrow-signup-probe-" + secrets.token_hex(10) + "@example.invalid"
    password = secrets.token_urlsafe(32)
    email_hash = hashlib.sha256(email.encode()).hexdigest()
    request_id = teacher_id = uid = None
    checks, deleted = [], []
    public = requests.Session()
    receipt = {"base_url": base, "school_id": args.school_id, "checks": checks,
               "started_at": datetime.now(timezone.utc).isoformat(), "credentials_persisted": False,
               "deployment_flags_changed": False}
    release = getattr(args, "verify_release", False)
    activate_after = getattr(args, "activate_after", False)
    release_client = image = verified_revision = None
    activated = False
    if release:
        from scripts import firebase_deploy as deployment
        from scripts import school_signup_release as gate
        if base != "https://schoolclassscorecheck.web.app":
            raise RuntimeError("Release verification must start through production Hosting")
        release_client = gate.GcloudClient()
        release_state = deployment.load_state()
        image = release_state["image"]
        rollback_revision = release_state["previous_ready_revision"]
        verified_revision = gate.checked_runtime(release_client, image)
        receipt.update(image=image, maintenance_revision=verified_revision)

    def account(action, data):
        response = operator.request('POST',account_api + action,json=data)
        response.raise_for_status()
        return response.json() if response.content else {}

    def document(database, collection, doc_id):
        response = operator.request('GET',db_api + database + "/documents/" + collection + "/" + doc_id)
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()

    def remove(database, collection, doc_id, predicate):
        doc = document(database, collection, doc_id)
        if not doc:
            return
        if not predicate(field_values(doc)):
            raise RuntimeError("Cleanup ownership check failed: " + database + "/" + collection + "/" + doc_id)
        response = operator.request('POST',db_api + database + "/documents:commit",
            json={"writes": [{"delete": doc["name"], "currentDocument": {"updateTime": doc["updateTime"]}}]})
        response.raise_for_status()
        if document(database, collection, doc_id) is not None:
            raise RuntimeError("Cleanup read-back failed")
        deleted.append(database + "/" + collection + "/" + doc_id)

    def call(action, data=None, origin="https://schoolclassscorecheck.web.app"):
        response = public.request("POST" if data is not None else "GET", base + "/api/essay/" + action,
            headers={"Origin": origin}, json=data, timeout=40, allow_redirects=False)
        return response.status_code, response.json()

    def endpoint_checks(endpoint, active=False):
        nonlocal base, public
        base = endpoint
        public = requests.Session()  # Fresh independent __session for each hostname.
        expect(endpoint + " ready", requests.get(base + "/ready", timeout=40).status_code, 200 if active else 503)
        status, actor = call("login", {"login": email, "password": password})
        expect(endpoint + " teacher login", (status, actor.get("id")), (200, teacher_id))
        expect(endpoint + " session restoration", call("session")[0], 200)
        # Exercise the real API factory and Firestore query paths after login;
        # page liveness and service-only unit tests cannot detect broken wiring.
        for kind in ("all", "problem", "game"):
            response = public.get(base + "/api/marketplace/search",
                                  params={"type": kind, "page_size": "1"}, timeout=40)
            result = response.json()
            expect(endpoint + " marketplace " + kind,
                   (response.status_code, isinstance(result.get("items"), list)), (200, True))
        status, setup = call("teacher-setup")
        expect(endpoint + " unconfirmed policy", (status, setup["cloud"]["data_access_allowed"]), (200, False))
        status, draft = call("teacher-setup-save", {"revision": setup["revision"], "complete": False,
            "document": setup["document"], "policy": {}, "cloud_approvals": {}})
        expect(endpoint + " draft stays unconfirmed", (status, draft.get("cloud", {}).get("data_access_allowed")), (200, False))
        expect(endpoint + " write guard", call("class", {"name": "must-not-be-created"})[0], 409 if active else 503)
        expect(endpoint + " student data guard", call("classes")[0], 409)
        expect(endpoint + " Origin guard", call("login", {"login": email, "password": password}, "https://wrong.invalid")[0], 403)

    def expect(label, actual, expected):
        if actual != expected:
            raise RuntimeError(label + ": expected " + str(expected) + ", got " + str(actual))
        checks.append(label)
        print(json.dumps({"passed": label}), flush=True)

    # Verify fixture ownership before creating anything in production.
    school = document(REGISTRY, "schools", args.school_id)
    school_name = field_values(school).get("name", "") if school else ""
    if not school or not _authorized_synthetic_school(school_name):
        raise RuntimeError("The school is not the authorized synthetic fixture")
    invite_id = args.invite_code.split(".")[1]
    invite = document(REGISTRY, "schoolInvites", invite_id)
    if (not invite or field_values(invite).get("school_id") != args.school_id
            or field_values(invite).get("max_uses") != 1
            or field_values(invite).get("memo") != "합성 운영시험 전용 · 시험 후 철회"
            or field_values(invite).get("token_hash") != hashlib.sha256(args.invite_code.encode()).hexdigest()):
        raise RuntimeError("The invite is not the authorized one-seat fixture")
    if account("lookup", {"email": [email]}).get("users"):
        raise RuntimeError("Synthetic email already exists; no account was touched")
    try:
        expect("unauthenticated classes blocked", call("classes")[0], 401)
        status, preview = call("signup-school-preview", {"invite_code": args.invite_code})
        expect("school code preview", (status, preview.get("can_signup")), (200, True))
        status, application = call("join-requests", {"invite_code": args.invite_code, "name": "합성 가입 검증 교사", "email": email})
        expect("application pending", (status, application.get("status")), (202, "pending"))
        request_id = application["request_id"]
        credentials = {"request_id": request_id, "applicant_key": application["applicant_key"]}
        receipt["request_id"] = request_id
        status, _ = call("register", {**credentials, "email": email, "password": password, "approval_revision": 1})
        expect("unapproved signup blocked", status, 409)
        expect("unapproved signup creates no Auth user", len(account("lookup", {"email": [email]}).get("users", [])), 0)
        print(json.dumps({"awaiting_admin_approval": True, "request_id": request_id, "synthetic_email": email}), flush=True)
        while True:
            answer = input("Approve this exact synthetic request on the school administrator page "
                           "(school-admin.html, 교사 가입 신청), then enter CONTINUE (or CANCEL): ")
            word = "".join(ch for ch in answer if ch.isascii() and ch.isalpha()).upper()
            if word.endswith("CANCEL"):
                raise RuntimeError("Probe cancelled before approval completion")
            if not word.endswith("CONTINUE"):
                print(f"Unrecognized input {answer!r}; type CONTINUE in English after approving, or CANCEL.", flush=True)
                continue
            status, approval = call("join-requests/status", credentials)
            if (status, approval.get("status")) != (200, "pending"):
                break
            stored = field_values(document(REGISTRY, "teacherJoinRequests", request_id) or {"fields": {}})
            print(json.dumps({"still_pending": True, "request_id": request_id,
                              "registry_status": stored.get("status"), "registry_revision": stored.get("revision"),
                              "school_id": stored.get("school_id")}), flush=True)
        expect("administrator approval visible", (status, approval.get("status")), (200, "approved"))
        registration = {**credentials, "email": email, "password": password, "approval_revision": approval["approval_revision"]}
        status, registered = call("register", registration)
        expect("approved signup completes", status, 201)
        teacher_id = registered["id"]
        expect("school association preserved", registered.get("school_id"), args.school_id)
        status, actor = call("login", {"login": email, "password": password})
        expect("new teacher login", (status, actor.get("id")), (200, teacher_id))
        expect("new teacher session restoration", call("session")[0], 200)
        status, setup = call("teacher-setup")
        expect("school policy remains unconfirmed", (status, setup["cloud"]["data_access_allowed"]), (200, False))
        expect("student data blocked before policy", call("classes")[0], 409)
        expect("cross-origin login rejected", call("login", {"login": email, "password": password}, "https://wrong.invalid")[0], 403)
        status, state = call("join-requests/status", credentials)
        expect("application completed", (status, state.get("status")), (200, "completed"))
        completed = field_values(document(REGISTRY, "teacherJoinRequests", request_id))
        uid = completed["completed_uid"]
        usage = field_values(document(REGISTRY, "schoolInvites", invite_id))
        expect("invite reservation converted exactly once", (usage.get("successful_uses"), usage.get("reserved_uses")), (1, 0))
        expect("teacher projection owned by synthetic user", field_values(document("(default)", "teachers", teacher_id)).get("email"), email)
        if getattr(args, "verify_app_logins", False):
            from scripts.app_login_probe import verify_app_logins
            receipt["independent_apps"] = verify_app_logins(public, base, teacher_id, args.school_id, expect)
        if release:
            for endpoint in (release_state["cloud_run_url"], "https://schoolclassscorecheck.web.app"):
                endpoint_checks(endpoint)
            verified_revision = gate.checked_runtime(release_client, image)
            if activate_after:
                gate.mark_prechecks(image, verified_revision)
                receipt["deployment_flags_changed"] = True
                verified_revision = gate.activate(release_client, image)
                activated = True
                receipt["active_revision"] = verified_revision
                for endpoint in (release_state["cloud_run_url"], "https://schoolclassscorecheck.web.app"):
                    endpoint_checks(endpoint, active=True)
                time.sleep(2)
                expect("active account revoke", call("account", {"action": "revoke"})[0], 200)
                expect("revoked active session rejected", call("session")[0], 401)
                gate.checked_runtime(release_client, image, active=True)
        receipt["passed"] = True
    except Exception as error:
        receipt.update(passed=False, error=str(error))
        if release:
            receipt["rollback_target"] = rollback_revision
        raise
    finally:
        # Exact-ID cleanup only; approval/audit logs are never changed to force a pass.
        req_doc = document(REGISTRY, "teacherJoinRequests", request_id) if request_id else None
        request = field_values(req_doc) if req_doc else {}
        teacher_id = teacher_id or request.get("completed_teacher_id")
        users = account("lookup", {"email": [email]}).get("users", [])
        if users:
            if len(users) != 1 or users[0].get("email", "").lower() != email:
                raise RuntimeError("Synthetic Auth cleanup ownership mismatch")
            uid = users[0]["localId"]
        if teacher_id:
            for database in ("(default)", REGISTRY):
                remove(database, "schoolMemberships", teacher_id, lambda row: row.get("school_id") == args.school_id and row.get("uid") == uid)
            for collection in ("teacherSetups", "teacherPolicies", "teacherAIAccounts"):
                remove("(default)", collection, teacher_id, lambda row: row.get("owner_id") == teacher_id)
            remove("(default)", "teachers", teacher_id, lambda row: row.get("uid") == uid and row.get("email") == email)
        if uid:
            remove("(default)", "uidMappings", uid, lambda row: row.get("app_user_id") == teacher_id)
            remove("(default)", "teacherRecovery", uid, lambda row: teacher_id is not None)
            remove("(default)", "teacherEmails", email_hash, lambda row: row.get("uid") == uid)
            account("delete", {"localId": uid})
            expect("synthetic Auth removed", len(account("lookup", {"localId": [uid]}).get("users", [])), 0)
        if request_id:
            revision = request.get("approval_revision") or request.get("revision") or 0
            job_id = "signup_" + hashlib.sha256(f"{request_id}:{revision}".encode()).hexdigest()[:40]
            remove(REGISTRY, "schoolSignupRequests", job_id, lambda row: row.get("join_request_id") == request_id)
            remove(REGISTRY, "teacherJoinRequestEmailIndex", email_hash, lambda row: row.get("active_request_id") == request_id)
            remove(REGISTRY, "teacherJoinRequests", request_id, lambda row: row.get("email") == email and row.get("school_id") == args.school_id)
        remove("(default)", "schools", args.school_id, lambda row: row.get("name") == field_values(school)["name"])
        remove(REGISTRY, "schoolInvites", invite_id, lambda row: row.get("school_id") == args.school_id and row.get("max_uses") == 1
               and row.get("memo") == "합성 운영시험 전용 · 시험 후 철회")
        remove(REGISTRY, "schools", args.school_id, lambda row: row.get("institution_code") == field_values(school).get("institution_code")
               and row.get("name") == field_values(school).get("name"))
        receipt.update(cleanup_verified=True, removed_documents=deleted, finished_at=datetime.now(timezone.utc).isoformat(),
                       retained_records="Admin audit/idempotency logs and hashed TTL rate-limit records")
        report_date = (datetime.now(timezone.utc) + timedelta(hours=9)).date().isoformat()
        output = ROOT / (f"docs/live-school-signup-release-{report_date}.json" if release
                         else f"docs/live-school-signup-probe-{report_date}.json")
        if getattr(args, "verify_app_logins", False):
            output = ROOT / f"docs/releases/b21-b22-signup-verification-{report_date}-{(request_id or 'no-request')[-8:]}.json"
            output.parent.mkdir(parents=True, exist_ok=True)
        if release and receipt.get("passed"):
            gate.finish(image, verified_revision, activated)
        output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"receipt": str(output), "cleanup_verified": True, "passed": receipt.get("passed", False)}), flush=True)


if __name__ == "__main__":
    main()
