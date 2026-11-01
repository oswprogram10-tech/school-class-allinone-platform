"""Explicit thinkgrowing cloud deployment. Credentials stay in process memory.

inspect is read-only. Other commands are deliberate, resumable deployment steps;
they never delete existing resources, rotate an existing master key, or lock buckets.
"""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
PROJECT = "schoolclassscorecheck"
NUMBER = "633953503766"
REGION = "us-central1"
SERVICE = "think-grow-api"
RUNTIME = f"think-grow-api-sa@{PROJECT}.iam.gserviceaccount.com"
BUILDER = f"think-grow-build-sa@{PROJECT}.iam.gserviceaccount.com"
STATE = ROOT / "cloud/deployment-state.json"
SOURCE_FILES = (".dockerignore", "version.json", "cloud/Dockerfile", "cloud/requirements.txt",
                "cloud/__init__.py", "cloud/config.py", "cloud/api_server.py", "cloud/identity.py", "cloud/identity_routes.py", "cloud/evaluation_materials_routes.py", "cloud/account_setup_routes.py", "cloud/network_diagnostics_routes.py", "cloud/assessment_routes.py", "cloud/backup_routes.py", "cloud/classroom_routes.py", "cloud/curriculum_routes.py", "cloud/teacher_tools_routes.py",
                "cloud/account_setup.py", "cloud/teacher_tools.py", "cloud/classroom_data.py", "cloud/assessment_data.py",
                "cloud/curriculum_data.py", "cloud/evaluation_materials.py", "cloud/vote_service.py",
                "cloud/game_service.py", "cloud/minigame_service.py", "cloud/game_package.py", "cloud/game_routes.py", "cloud/game_content.py", "cloud/game_content_routes.py", "cloud/rate_limiter.py", "cloud/learning_extensions.py", "cloud/learning_routes.py", "cloud/vote_routes.py",
                "cloud/backup_service.py", "cloud/backup_schedule.py", "cloud/backup_scope.py", "cloud/backup_manifest.py", "cloud/backup_snapshot.py",
                "cloud/backup_oidc.py", "cloud/learning_common.py", "cloud/learning_peer_review.py", "cloud/migration.py", "cloud/engine_bridge.py", "cloud/games_runtime.js", "cloud/engine_state.js",
                "cloud/inquiry_service.py", "cloud/inquiry_routes.py", "cloud/inquiry_file_validation.py", "cloud/inquiry_pptx.py", "cloud/jigsaw_inquiry.py", "cloud/evaluation_exports.py",
                "cloud/evaluation_common.py", "cloud/evaluation_ocr.py", "cloud/evaluation_ai.py", "cloud/evaluation_ai_workflow.py", "cloud/evaluation_ai_live.py", "cloud/ai_provider_client.py",
                "cloud/evaluation_media.py", "cloud/evaluation_growth.py", "cloud/evaluation_retention_logic.py", "cloud/question_types.py",
                "cloud/secret_keys.py", "cloud/service_container.py", "cloud/network_diagnostics.py",
                "cloud/tasks_announcements.py", "cloud/tasks_announcements_routes.py",
                "cloud/classroom_toolkit.py", "cloud/classroom_toolkit_routes.py",
                "cloud/classroom_diagnostics.py", "cloud/classroom_diagnostic_routes.py",
                "cloud/site/cloud-classroom-diagnostics-ui.js",
                "cloud/growth_timeline.py", "cloud/growth_timeline_routes.py",
                "cloud/ai_authoring.py", "cloud/ai_authoring_routes.py",
                "cloud/server_game_package.py", "cloud/server_game_service.py", "cloud/server_game_routes.py",
                "cloud/server_game_build.py", "cloud/server_game_cloud.py", "cloud/server_game_gateway.js",
                "cloud/run-server-game.template.yaml",
                "서버/classroom_security.js", "게임_서버/game_gateway.js", "교사용_프로그램/qrcode.min.js")


def build_source_files():
    """Positive source selection; never archive local DBs, credentials or installs."""
    names = set(SOURCE_FILES)
    roots = ("교사용_프로그램/alley8", "교사용_프로그램/donut", "교사용_프로그램/pico",
             "학생용_프로그램/alley8", "학생용_프로그램/donut", "학생용_프로그램/pico",
             "교사용_프로그램/edu-runner-3d/frontend_build", "교사용_프로그램/edu-runner-3d/public")
    from scripts.firebase_prepare import web_files, SECRET_PATTERN
    for directory in roots:
        for file, relative in web_files(ROOT / directory):
            # Runtime JavaScript, package locks and known sample questions are
            # added explicitly below; arbitrary data/config JSON is not shipped.
            if file.suffix.lower() == ".json":
                continue
            if SECRET_PATTERN.search(file.read_bytes()):
                raise RuntimeError("Possible credential in game source: " + directory + "/" + relative.as_posix())
            names.add(file.relative_to(ROOT).as_posix())
    for game in ("alley8", "donut", "pico", "edu-runner-3d"):
        names.add(f"교사용_프로그램/{game}/server.js")
    for game in ("pico", "edu-runner-3d"):
        for filename in ("package.json", "package-lock.json"):
            names.add(f"교사용_프로그램/{game}/{filename}")
    names.update(("교사용_프로그램/alley8/data/default_quizzes.json", "학생용_프로그램/alley8/data/quiz_data.json"))
    for file in (ROOT / "교사용_프로그램/edu-runner-3d/prisma").rglob("*"):
        if file.is_file() and file.suffix in {".prisma", ".sql", ".toml"}:
            names.add(file.relative_to(ROOT).as_posix())
    for name in names:
        file = ROOT / name
        if file.is_symlink() or not file.is_file() or not file.resolve().is_relative_to(ROOT.resolve()):
            raise RuntimeError("Build source missing or symlinked: " + name)
        if any(part.startswith(".") for part in file.relative_to(ROOT).parts) and name != ".dockerignore":
            raise RuntimeError("Hidden source path refused: " + name)
    return sorted(names)


class CloudError(RuntimeError):
    def __init__(self, status, message):
        super().__init__(f"Cloud API {status}: {message}")
        self.status = status


class Client:
    def __init__(self):
        self.token, self.token_expires_at = None, 0

    def access_token(self):
        if self.token and time.time() < self.token_expires_at - 120:
            return self.token
        script = '''const a=require('./cloud/node_modules/firebase-tools/lib/auth');
        (async()=>{const u=a.getGlobalDefaultAccount();if(!u)throw Error('Firebase login required');
        const cached=u.tokens;
        if(cached.access_token&&Number(cached.expires_at)>Date.now()+120000){
        process.stdout.write(JSON.stringify({access_token:cached.access_token,expires_at:cached.expires_at}));return;}
        const t=await a.getAccessToken(cached.refresh_token,['https://www.googleapis.com/auth/cloud-platform']);
        process.stdout.write(JSON.stringify({access_token:t.access_token,expires_at:t.expires_at}));})()
        .catch(()=>{process.stderr.write('Firebase credential refresh failed');process.exitCode=1;});'''
        result = subprocess.run([shutil.which("node") or "node", "-e", script], cwd=ROOT,
                                capture_output=True, text=True, timeout=45)
        if result.returncode:
            raise RuntimeError("Firebase login refresh failed; reauthenticate the CLI without sharing credentials")
        try:
            credential = json.loads(result.stdout)
            self.token = credential["access_token"]
        except (ValueError, KeyError):
            raise RuntimeError("Firebase CLI did not return an access token") from None
        self.token_expires_at = float(credential.get("expires_at") or ((time.time() + 3600) * 1000)) / 1000
        return self.token

    def request(self, host, path, method="GET", payload=None, raw=None, content_type="application/json", _retry=0):
        if not host.endswith(".googleapis.com"):
            raise ValueError("Cloud API host refused")
        headers = {"Authorization": "Bearer " + self.access_token(), "Content-Type": content_type}
        if host == "billingbudgets.googleapis.com":
            headers["x-goog-user-project"] = PROJECT
        data = json.dumps(payload).encode() if payload is not None else raw
        req = urllib.request.Request(f"https://{host}{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=90) as response:
                body = response.read()
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as error:
            try:
                message = json.loads(error.read())["error"]["message"]
            except (ValueError, KeyError, TypeError):
                message = "request failed"
            if _retry < 7 and ((error.code == 403 and "has not been used" in message)
                              or (method == "GET" and error.code in {429, 500, 502, 503, 504})):
                time.sleep(min(2 + _retry * 2, 10))
                return self.request(host, path, method, payload, raw, content_type, _retry + 1)
            raise CloudError(error.code, message) from None

    def optional(self, host, path):
        try:
            return self.request(host, path)
        except CloudError as error:
            if error.status == 404:
                return None
            raise

    def wait(self, host, name, version="v1", timeout=900):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            row = self.request(host, f"/{version}/{name}")
            if row.get("done"):
                if row.get("error"):
                    raise CloudError(row["error"].get("code", 500), row["error"].get("message", "operation failed"))
                return row.get("response", {})
            time.sleep(3)
        raise RuntimeError("Cloud operation still running; inspect the operation before retrying: " + name)


def load_state():
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"project_id": PROJECT, "region": REGION}


def save_state(state):
    # This generated receipt contains resource names and hashes, never secret values.
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def log(message):
    print(message, flush=True)


def inspect(client):
    project = client.request("cloudresourcemanager.googleapis.com", f"/v1/projects/{PROJECT}")
    if project["projectNumber"] != NUMBER or project.get("lifecycleState") != "ACTIVE":
        raise RuntimeError("Unexpected project identity or inactive project")
    billing = client.request("cloudbilling.googleapis.com", f"/v1/projects/{PROJECT}/billingInfo")
    sites = client.request("firebasehosting.googleapis.com", f"/v1beta1/projects/{PROJECT}/sites")
    releases = client.request("firebasehosting.googleapis.com", f"/v1beta1/sites/{PROJECT}/releases?pageSize=2")
    return {"project_id": PROJECT, "project_number": NUMBER, "billing_enabled": billing.get("billingEnabled", False),
            "billing_account": billing.get("billingAccountName", ""),
            "hosting_sites": [s.get("name") for s in sites.get("sites", [])],
            "hosting_releases": [{k: r.get(k) for k in ("name", "type", "releaseTime")} for r in releases.get("releases", [])]}


def enable_apis(client):
    names = ["firestore.googleapis.com", "firebaserules.googleapis.com", "identitytoolkit.googleapis.com",
             "firebase.googleapis.com", "firebasehosting.googleapis.com", "storage.googleapis.com",
             "iam.googleapis.com", "iamcredentials.googleapis.com", "secretmanager.googleapis.com",
             "run.googleapis.com", "cloudbuild.googleapis.com", "artifactregistry.googleapis.com",
             "logging.googleapis.com", "billingbudgets.googleapis.com"]
    op = client.request("serviceusage.googleapis.com", f"/v1/projects/{NUMBER}/services:batchEnable", "POST", {"serviceIds": names})
    client.wait("serviceusage.googleapis.com", op["name"])
    log("Required service APIs enabled")


def bind(client, host, path, role, member, get_method="POST"):
    policy = client.request(host, path + ":getIamPolicy", get_method, {} if get_method == "POST" else None)
    bindings = policy.setdefault("bindings", [])
    existing = next((b for b in bindings if b["role"] == role and "condition" not in b), None)
    if existing and member in existing.get("members", []):
        return
    if existing:
        existing.setdefault("members", []).append(member)
    else:
        bindings.append({"role": role, "members": [member]})
    client.request(host, path + ":setIamPolicy", "POST", {"policy": policy})


def ensure_bucket(client, name, lifecycle_days=None):
    current = client.optional("storage.googleapis.com", f"/storage/v1/b/{name}")
    if current:
        if str(current.get("projectNumber")) != NUMBER or current.get("location", "").lower() != REGION:
            raise RuntimeError("Existing bucket owner or region differs: " + name)
        return
    body = {"name": name, "location": REGION, "storageClass": "STANDARD",
            "iamConfiguration": {"uniformBucketLevelAccess": {"enabled": True}, "publicAccessPrevention": "enforced"}}
    if lifecycle_days:
        body["lifecycle"] = {"rule": [{"action": {"type": "Delete"}, "condition": {"age": lifecycle_days}}]}
    client.request("storage.googleapis.com", f"/storage/v1/b?project={PROJECT}", "POST", body)
    log("Created private bucket: " + name)


def bucket_role(client, bucket, role, member):
    # Request version 3 so a later provisioning pass preserves conditional
    # bindings (including the prefix-scoped backup deleter role).
    path = f"/storage/v1/b/{bucket}/iam?optionsRequestedPolicyVersion=3"
    policy = client.request("storage.googleapis.com", path)
    policy["version"] = 3
    bindings = policy.setdefault("bindings", [])
    binding = next((b for b in bindings if b["role"] == role and "condition" not in b), None)
    if binding and member in binding.get("members", []):
        return
    if binding:
        binding["members"].append(member)
    else:
        bindings.append({"role": role, "members": [member]})
    client.request("storage.googleapis.com", path, "PUT", policy)


def ensure_project_custom_role(client, role_id, title, description, permissions):
    path = f"/v1/projects/{PROJECT}/roles/{role_id}"
    required = set(permissions)
    current = client.optional("iam.googleapis.com", path)
    if current is None:
        client.request("iam.googleapis.com", f"/v1/projects/{PROJECT}/roles", "POST", {
            "roleId": role_id, "role": {"title": title, "description": description,
                                             "stage": "GA", "includedPermissions": sorted(required)}})
        return
    existing = set(current.get("includedPermissions") or [])
    unexpected = existing - required
    if unexpected:
        raise RuntimeError(f"Custom role {role_id} has unexpected permissions; review it manually: "
                           + ", ".join(sorted(unexpected)))
    missing = required - existing
    if not missing and current.get("title") == title and current.get("description", "") == description:
        return
    body = {"name": f"projects/{PROJECT}/roles/{role_id}", "etag": current.get("etag"),
            "title": title, "description": description, "stage": "GA",
            "includedPermissions": sorted(existing | required)}
    client.request("iam.googleapis.com", path + "?updateMask=title,description,stage,includedPermissions",
                   "PATCH", body)


def bucket_object_prefix_role(client, bucket, role, member, prefix, title):
    bucket_info = client.request("storage.googleapis.com", f"/storage/v1/b/{bucket}")
    uniform = ((bucket_info.get("iamConfiguration") or {}).get("uniformBucketLevelAccess") or {}).get("enabled") is True
    if not uniform:
        raise RuntimeError("Conditional backup-object IAM requires uniform bucket-level access: " + bucket)
    path = f"/storage/v1/b/{bucket}/iam?optionsRequestedPolicyVersion=3"
    policy = client.request("storage.googleapis.com", path)
    policy["version"] = 3
    expression = (f"resource.name.startsWith('projects/_/buckets/{bucket}/objects/{prefix}')")
    bindings = policy.setdefault("bindings", [])
    role_bindings = [item for item in bindings if item.get("role") == role]
    for item in role_bindings:
        condition = item.get("condition") or {}
        members = item.get("members", [])
        if condition.get("expression") != expression:
            raise RuntimeError("Backup deleter role has an unscoped or unexpected IAM binding; review it manually")
        if any(existing != member for existing in members):
            raise RuntimeError("Backup deleter role is assigned to an unexpected principal; review it manually")
        if member in members:
            return
    if role_bindings:
        role_bindings[0].setdefault("members", []).append(member)
    else:
        bindings.append({"role": role, "members": [member],
                         "condition": {"title": title,
                                       "description": "Deletion applies only to expired Thinkgrowing backup-run objects.",
                                       "expression": expression}})
    client.request("storage.googleapis.com", path, "PUT", policy)


def ensure_secret(client, secret_id, value_factory):
    base = f"/v1/projects/{PROJECT}/secrets/{secret_id}"
    if client.optional("secretmanager.googleapis.com", base) is None:
        client.request("secretmanager.googleapis.com", f"/v1/projects/{PROJECT}/secrets?secretId={secret_id}", "POST",
                       {"replication": {"userManaged": {"replicas": [{"location": REGION}]}}})
    versions = client.request("secretmanager.googleapis.com", base + "/versions")
    if not any(v.get("state") == "ENABLED" for v in versions.get("versions", [])):
        value = value_factory()
        client.request("secretmanager.googleapis.com", base + ":addVersion", "POST",
                       {"payload": {"data": base64.b64encode(value.encode()).decode()}})
    bind(client, "secretmanager.googleapis.com", base, "roles/secretmanager.secretAccessor", "serviceAccount:" + RUNTIME, "GET")


def provision(client):
    state = load_state(); inspection = inspect(client)
    if not inspection["billing_enabled"]:
        raise RuntimeError("Billing must be linked before creating Cloud Run resources")
    state["billing_enabled"] = True
    enable_apis(client)
    db_path = f"/v1/projects/{PROJECT}/databases/(default)"
    db = client.optional("firestore.googleapis.com", db_path)
    if db is None:
        op = client.request("firestore.googleapis.com", f"/v1/projects/{PROJECT}/databases?databaseId=(default)", "POST",
                            {"locationId": REGION, "type": "FIRESTORE_NATIVE", "deleteProtectionState": "DELETE_PROTECTION_ENABLED"})
        db = client.wait("firestore.googleapis.com", op["name"])
    if db.get("locationId") != REGION or db.get("type") != "FIRESTORE_NATIVE":
        raise RuntimeError("Existing Firestore location/type differs; no data was changed")
    state["firestore"] = db.get("name", db_path)
    for name in ("think-grow-api-sa", "think-grow-build-sa"):
        email = f"{name}@{PROJECT}.iam.gserviceaccount.com"
        path = f"/v1/projects/{PROJECT}/serviceAccounts/{email}"
        if client.optional("iam.googleapis.com", path) is None:
            client.request("iam.googleapis.com", f"/v1/projects/{PROJECT}/serviceAccounts", "POST",
                           {"accountId": name, "serviceAccount": {"displayName": "Thinkgrowing " + name}})
    for role in ("roles/datastore.user", "roles/firebaseauth.admin"):
        bind(client, "cloudresourcemanager.googleapis.com", f"/v1/projects/{PROJECT}", role, "serviceAccount:" + RUNTIME)
    bind(client, "iam.googleapis.com", f"/v1/projects/{PROJECT}/serviceAccounts/{RUNTIME}",
         "roles/iam.serviceAccountTokenCreator", "serviceAccount:" + RUNTIME)
    for suffix in ("media", "retention-backups", "builds"):
        ensure_bucket(client, f"{PROJECT}-{suffix}", 7 if suffix == "builds" else None)
    bucket_role(client, PROJECT + "-media", "roles/storage.objectUser", "serviceAccount:" + RUNTIME)
    ensure_project_custom_role(client, "thinkgrowBackupWriter", "Thinkgrowing backup create/read",
                               "Create and read private backup objects; no deletion permission.",
                               ["storage.buckets.get", "storage.objects.create", "storage.objects.get"])
    bucket_role(client, PROJECT + "-retention-backups", f"projects/{PROJECT}/roles/thinkgrowBackupWriter", "serviceAccount:" + RUNTIME)
    ensure_project_custom_role(client, "thinkgrowBackupDeleter", "Thinkgrowing approved backup-run deletion",
                               "Delete permission is further limited by a bucket IAM condition to backups/runs/ objects.",
                               ["storage.objects.delete"])
    bucket_object_prefix_role(client, PROJECT + "-retention-backups",
                              f"projects/{PROJECT}/roles/thinkgrowBackupDeleter", "serviceAccount:" + RUNTIME,
                              "backups/runs/", "thinkgrow_backup_runs_delete_only")
    # Observe only: provisioning never locks or unlocks an existing policy.
    backup_bucket = client.request("storage.googleapis.com", f"/storage/v1/b/{PROJECT}-retention-backups")
    state["backup_retention_locked"] = (backup_bucket.get("retentionPolicy") or {}).get("isLocked") is True
    apps = client.request("firebase.googleapis.com", f"/v1beta1/projects/{PROJECT}/webApps").get("apps", [])
    app = next((a for a in apps if a.get("displayName") == "Thinkgrowing online classroom"), None)
    if not app:
        op = client.request("firebase.googleapis.com", f"/v1beta1/projects/{PROJECT}/webApps", "POST", {"displayName": "Thinkgrowing online classroom"})
        app = client.wait("firebase.googleapis.com", op["name"], "v1beta1")
    config = client.request("firebase.googleapis.com", f"/v1beta1/{app['name']}/config")
    state["web_app_id"] = app["appId"]
    auth_path = f"/admin/v2/projects/{PROJECT}/config"
    try:
        auth = client.request("identitytoolkit.googleapis.com", auth_path)
    except CloudError as error:
        if error.status not in {400, 404}:
            raise
        client.request("identitytoolkit.googleapis.com", f"/v2/projects/{PROJECT}/identityPlatform:initializeAuth", "POST", {})
        auth = client.request("identitytoolkit.googleapis.com", auth_path)
    domains = list(dict.fromkeys(auth.get("authorizedDomains", []) + [f"{PROJECT}.web.app", f"{PROJECT}.firebaseapp.com"]))
    client.request("identitytoolkit.googleapis.com", auth_path + "?updateMask=signIn.email,authorizedDomains", "PATCH",
                   {"name": f"projects/{PROJECT}/config", "signIn": {"email": {"enabled": True, "passwordRequired": True}}, "authorizedDomains": domains})
    ensure_secret(client, "thinkgrow-master-key", lambda: secrets.token_urlsafe(48))
    ensure_secret(client, "thinkgrow-signup-invite", lambda: secrets.token_urlsafe(24))
    ensure_secret(client, "thinkgrow-firebase-web-key", lambda: config["apiKey"])
    repo_path = f"/v1/projects/{PROJECT}/locations/{REGION}/repositories/thinkgrowing"
    if client.optional("artifactregistry.googleapis.com", repo_path) is None:
        op = client.request("artifactregistry.googleapis.com", f"/v1/projects/{PROJECT}/locations/{REGION}/repositories?repositoryId=thinkgrowing", "POST",
                            {"format": "DOCKER", "description": "Thinkgrowing API images"})
        client.wait("artifactregistry.googleapis.com", op["name"])
    bind(client, "cloudresourcemanager.googleapis.com", f"/v1/projects/{PROJECT}", "roles/logging.logWriter", "serviceAccount:" + BUILDER)
    bind(client, "artifactregistry.googleapis.com", repo_path, "roles/artifactregistry.writer", "serviceAccount:" + BUILDER, "GET")
    bucket_role(client, PROJECT + "-builds", "roles/storage.objectViewer", "serviceAccount:" + BUILDER)
    state.update(runtime_service_account=RUNTIME, build_service_account=BUILDER, resources_provisioned=True)
    save_state(state)
    # A low alerts-only budget is scoped to this project. It is not a spending cap.
    account = inspection["billing_account"]
    currency = client.request("cloudbilling.googleapis.com", "/v1/" + account).get("currencyCode", "USD")
    budget_units = "10000" if currency == "KRW" else "5"
    budgets = client.request("billingbudgets.googleapis.com", f"/v1/{account}/budgets").get("budgets", [])
    if not any(b.get("displayName") == "Thinkgrowing monthly usage alerts" for b in budgets):
        client.request("billingbudgets.googleapis.com", f"/v1/{account}/budgets", "POST", {
            "displayName": "Thinkgrowing monthly usage alerts", "budgetFilter": {"projects": [f"projects/{NUMBER}"], "calendarPeriod": "MONTH"},
            "amount": {"specifiedAmount": {"currencyCode": currency, "units": budget_units}},
            "thresholdRules": [{"thresholdPercent": n, "spendBasis": "CURRENT_SPEND"} for n in (.5, .9, 1)],
            "notificationsRule": {"enableProjectLevelRecipients": True, "disableDefaultIamRecipients": False}})
    state["budget_alert"] = {"currency": currency, "units": budget_units}; save_state(state)
    log("Provisioning complete; no student data or retention lock was created")


def build(client):
    state = load_state()
    if not state.get("resources_provisioned"):
        raise RuntimeError("Run provision first")
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as archive:
        for name in build_source_files():
            path = ROOT / name
            if path.is_symlink() or not path.is_file():
                raise RuntimeError("Build source missing or symlinked: " + name)
            archive.add(path, arcname=name, recursive=False)
    content = stream.getvalue(); digest = hashlib.sha256(content).hexdigest()
    obj = "sources/" + digest + ".tar.gz"
    client.request("storage.googleapis.com", f"/upload/storage/v1/b/{PROJECT}-builds/o?uploadType=media&ifGenerationMatch=0&name=" + urllib.parse.quote(obj, safe=""),
                   "POST", raw=content, content_type="application/gzip")
    image = f"{REGION}-docker.pkg.dev/{PROJECT}/thinkgrowing/api:{digest[:16]}"
    operation = client.request("cloudbuild.googleapis.com", f"/v1/projects/{PROJECT}/locations/{REGION}/builds", "POST", {
        "source": {"storageSource": {"bucket": PROJECT + "-builds", "object": obj}},
        "steps": [{"name": "gcr.io/cloud-builders/docker", "args": ["build", "-f", "cloud/Dockerfile", "-t", image, "."]}],
        "images": [image], "serviceAccount": f"projects/{PROJECT}/serviceAccounts/{BUILDER}",
        "options": {"logging": "CLOUD_LOGGING_ONLY"}, "timeout": "1200s"})
    state.update(build_operation=operation["name"], build_image=image, build_source_sha256=digest); save_state(state)
    log("Cloud Build started: " + operation["name"])
    resume_build(client)


def resume_build(client):
    """Resume the recorded build, never submit a duplicate on a polling failure."""
    state = load_state(); image = state["build_image"]
    rows = client.request("cloudbuild.googleapis.com", f"/v1/projects/{PROJECT}/locations/{REGION}/builds?pageSize=100")
    result = next((b for b in rows.get("builds", []) if image in b.get("images", [])), None)
    if not result:
        raise RuntimeError("Recorded build was not found; inspect Cloud Build before retrying")
    state["build_id"] = result["id"]; save_state(state)
    deadline = time.monotonic() + 1500
    while result.get("status") in {"QUEUED", "WORKING", "PENDING", "STATUS_UNKNOWN"}:
        if time.monotonic() >= deadline:
            raise RuntimeError("Cloud Build still running; use resume-build")
        time.sleep(3)
        result = client.request("cloudbuild.googleapis.com", f"/v1/projects/{PROJECT}/locations/{REGION}/builds/{state['build_id']}")
    if result.get("status") != "SUCCESS":
        raise RuntimeError("Cloud Build did not succeed: " + result.get("status", "unknown"))
    built = result.get("results", {}).get("images", [])
    if not built or not built[0].get("digest"):
        raise RuntimeError("Build succeeded without a verified immutable image digest")
    state["image"] = image.split(":")[0] + "@" + built[0]["digest"]
    state["build_status"] = "SUCCESS"; save_state(state)
    log("Cloud Build succeeded")


def route_to_ready_revision(client, service_path, expected_image, timeout=900):
    """Route all service traffic to the verified image after its revision is ready."""
    deadline = time.monotonic() + timeout
    service = client.request("run.googleapis.com", service_path)
    candidate = service.get("latestCreatedRevision")
    if not candidate:
        raise RuntimeError("Cloud Run did not report the newly created revision")

    while True:
        service = client.request("run.googleapis.com", service_path)
        if service.get("latestCreatedRevision") != candidate:
            raise RuntimeError("Cloud Run candidate changed during deployment")
        revision = client.request("run.googleapis.com", "/v2/" + candidate)
        image = (revision.get("containers") or [{}])[0].get("image")
        if image != expected_image:
            raise RuntimeError("Cloud Run candidate image does not match the requested release")
        ready = next((row for row in revision.get("conditions", []) if row.get("type") == "Ready"), {})
        if ready.get("state") == "CONDITION_SUCCEEDED":
            break
        if ready.get("state") == "CONDITION_FAILED":
            raise RuntimeError("Cloud Run candidate failed readiness: " + (ready.get("message") or "unknown error"))
        if time.monotonic() >= deadline:
            raise RuntimeError("Cloud Run candidate is still not ready; inspect the revision before retrying")
        time.sleep(3)

    revision_id = candidate.rsplit("/", 1)[-1]
    operation = client.request("run.googleapis.com", service_path + "?updateMask=traffic", "PATCH", {
        "traffic": [{"type": "TRAFFIC_TARGET_ALLOCATION_TYPE_REVISION", "revision": revision_id, "percent": 100}]
    })
    client.wait("run.googleapis.com", operation["name"], "v2")

    while True:
        service = client.request("run.googleapis.com", service_path)
        traffic = service.get("traffic") or []
        if (service.get("latestReadyRevision") == candidate and len(traffic) == 1
                and traffic[0].get("revision") == revision_id and traffic[0].get("percent") == 100):
            return service
        if time.monotonic() >= deadline:
            raise RuntimeError("Cloud Run traffic did not converge on the verified candidate revision")
        time.sleep(3)


def deploy(client, activate=False, runtime_policy=None):
    state = load_state()
    if not state.get("image"):
        raise RuntimeError("A successful image build is required")
    from scripts.firebase_runtime_config import merge_environment
    base = f"/v2/projects/{PROJECT}/locations/{REGION}/services/{SERVICE}"
    existing = client.optional("run.googleapis.com", base)
    env = merge_environment(existing, state, PROJECT, activate, runtime_policy)
    body = {"description": "Thinkgrowing online classroom", "ingress": "INGRESS_TRAFFIC_ALL",
            "scaling": {"minInstanceCount": 0, "maxInstanceCount": 1},
            "template": {"serviceAccount": RUNTIME, "maxInstanceRequestConcurrency": 80,
                "timeout": "3600s", "scaling": {"minInstanceCount": 0, "maxInstanceCount": 1},
                "containers": [{"image": state["image"], "ports": [{"containerPort": 8080}], "env": env,
                    "resources": {"limits": {"cpu": "1", "memory": "1Gi"}, "cpuIdle": True, "startupCpuBoost": False},
                    "startupProbe": {"httpGet": {"path": "/health", "port": 8080}, "periodSeconds": 3, "failureThreshold": 20}}]}}
    if activate and (not state.get("live_auth_revocation_verified") or not state.get("live_hosting_verified")
                     or state.get("verified_image") != state["image"] or state.get("hosting_verified_image") != state["image"]):
        raise RuntimeError("Live Auth, direct-URL and Hosting image verification are required before activation")
    if existing:
        if not activate:
            state["previous_ready_revision"] = existing.get("latestReadyRevision") or state.get("previous_ready_revision")
        op = client.request("run.googleapis.com", base + "?updateMask=description,ingress,scaling,template", "PATCH", body)
    else:
        op = client.request("run.googleapis.com", f"/v2/projects/{PROJECT}/locations/{REGION}/services?serviceId={SERVICE}", "POST", body)
    state["deploy_operation"] = op["name"]; save_state(state)
    client.wait("run.googleapis.com", op["name"], "v2")
    bind(client, "run.googleapis.com", base, "roles/run.invoker", "allUsers", "GET")
    deployed = route_to_ready_revision(client, base, state["image"])
    deployed_image = state["image"]
    state = load_state()
    state.update(cloud_run_url=deployed["uri"], ready_revision=deployed.get("latestReadyRevision"), deployed_image=deployed_image,
                 service_state="active" if activate else "maintenance", production_ready=activate)
    save_state(state)
    log("Cloud Run deployed in " + state["service_state"] + " mode: " + deployed["uri"])


def configure_backup_scheduler(client):
    """One OIDC-only operator tick; each confirmed account is backed up daily.

    Five-minute ticks let a bounded backup resume inside Firestore's one-hour
    snapshot window. An undecided account is never silently opted in.
    """
    state = load_state()
    if (not state.get("live_active_verified") or not state.get("production_ready")
            or state.get("verified_image") != state.get("image")):
        raise RuntimeError("Verify the active image before enabling scheduled backups")
    origin = state.get("cloud_run_url", "")
    parsed = urllib.parse.urlsplit(origin)
    if parsed.scheme != "https" or not parsed.hostname or parsed.path not in {"", "/"}:
        raise RuntimeError("Verified HTTPS Cloud Run origin is required")
    operation = client.request("serviceusage.googleapis.com",
        f"/v1/projects/{NUMBER}/services/cloudscheduler.googleapis.com:enable", "POST", {})
    if not operation.get("done"):
        client.wait("serviceusage.googleapis.com", operation["name"])
    account_id = "think-grow-backup-scheduler"
    email = account_id + "@" + PROJECT + ".iam.gserviceaccount.com"
    account_path = f"/v1/projects/{PROJECT}/serviceAccounts/{email}"
    if client.optional("iam.googleapis.com", account_path) is None:
        client.request("iam.googleapis.com", f"/v1/projects/{PROJECT}/serviceAccounts", "POST",
            {"accountId": account_id, "serviceAccount": {"displayName": "Thinkgrowing backup OIDC caller"}})
    run_path = f"/v2/projects/{PROJECT}/locations/{REGION}/services/{SERVICE}"
    bind(client, "run.googleapis.com", run_path, "roles/run.invoker", "serviceAccount:" + email, "GET")
    jobs = f"/v1/projects/{PROJECT}/locations/{REGION}/jobs"
    name = f"projects/{PROJECT}/locations/{REGION}/jobs/think-grow-account-backups"
    target = origin.rstrip("/") + "/internal/backup/run-due"
    spec = {"name": name, "description": "Verified account-policy backups; daily UTC, resumable ticks",
            "schedule": "*/5 * * * *", "timeZone": "Etc/UTC", "attemptDeadline": "50s",
            "httpTarget": {"uri": target, "httpMethod": "POST", "headers": {"Content-Type": "application/json"},
                           "body": base64.b64encode(b"{}").decode("ascii"),
                           "oidcToken": {"serviceAccountEmail": email, "audience": origin}},
            "retryConfig": {"retryCount": 3, "minBackoffDuration": "60s", "maxBackoffDuration": "300s", "maxDoublings": 2}}
    existing = client.optional("cloudscheduler.googleapis.com", "/v1/" + name)
    if existing:
        old = existing.get("httpTarget", {})
        if old.get("uri") != target or old.get("oidcToken", {}).get("serviceAccountEmail") != email:
            raise RuntimeError("Existing scheduler target differs; no job was overwritten")
        result = client.request("cloudscheduler.googleapis.com", "/v1/" + name + "?updateMask=description,schedule,timeZone,attemptDeadline,httpTarget,retryConfig", "PATCH", spec)
    else:
        result = client.request("cloudscheduler.googleapis.com", jobs, "POST", spec)
    if result.get("state") != "ENABLED":
        raise RuntimeError("Scheduler is not enabled; inspect its state without silently resuming a paused job")
    backup_bucket = client.request("storage.googleapis.com", f"/storage/v1/b/{PROJECT}-retention-backups")
    state.update(backup_scheduler=name, backup_scheduler_email=email,
                 backup_schedule="teacher daily/weekly + lesson-close; five-minute bounded-resume ticks",
                 backup_retention_locked=(backup_bucket.get("retentionPolicy") or {}).get("isLocked") is True)
    save_state(state)
    log("Dedicated OIDC backup scheduler configured; undecided policies stay disabled")


def admin_app(client):
    import firebase_admin
    from firebase_admin import credentials
    from google.oauth2.credentials import Credentials
    class MemoryCredential(credentials.Base):
        def get_credential(self):
            return Credentials(client.access_token())
    return firebase_admin.initialize_app(MemoryCredential(), {"projectId": PROJECT}, name="thinkgrow-deployment-check")


def secret_value(client, name):
    row = client.request("secretmanager.googleapis.com", f"/v1/projects/{PROJECT}/secrets/{name}/versions/latest:access")
    return base64.b64decode(row["payload"]["data"]).decode()


def verify_auth(client):
    import firebase_admin
    from firebase_admin import auth
    app = admin_app(client)
    uid = "thinkgrow-deploy-" + secrets.token_hex(10)
    email = uid + "@example.invalid"; password = secrets.token_urlsafe(24)
    created = False
    try:
        auth.create_user(uid=uid, email=email, password=password, app=app); created = True
        key = secret_value(client, "thinkgrow-firebase-web-key")
        req = urllib.request.Request("https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=" + urllib.parse.quote(key),
            data=json.dumps({"email": email, "password": password, "returnSecureToken": True}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=30) as response:
            signed = json.load(response)
        from datetime import timedelta
        cookie = auth.create_session_cookie(signed["idToken"], expires_in=timedelta(hours=1), app=app)
        auth.verify_session_cookie(cookie, check_revoked=True, app=app)
        time.sleep(2)
        auth.revoke_refresh_tokens(uid, app=app)
        try:
            auth.verify_session_cookie(cookie, check_revoked=True, app=app)
        except auth.RevokedSessionCookieError:
            pass
        else:
            raise RuntimeError("Production Firebase session remained valid after token revocation")
    finally:
        if created:
            auth.delete_user(uid, app=app)
            try:
                auth.get_user(uid, app=app)
            except auth.UserNotFoundError:
                pass
            else:
                raise RuntimeError("Synthetic Auth fixture cleanup was not confirmed")
        firebase_admin.delete_app(app)
    state = load_state(); state["live_auth_revocation_verified"] = True; save_state(state)
    log("Production Auth session revocation verified; the exact synthetic Auth user was removed")


def verify_app(client, hosting=False, active=False):
    import firebase_admin
    from firebase_admin import auth, firestore
    from http.cookies import SimpleCookie
    state = load_state(); origin = f"https://{PROJECT}.web.app"; base = origin if hosting else state["cloud_run_url"]
    service = client.request("run.googleapis.com", f"/v2/projects/{PROJECT}/locations/{REGION}/services/{SERVICE}")
    revision = client.request("run.googleapis.com", "/v2/" + service["latestReadyRevision"])
    actual_image = revision["containers"][0]["image"]
    if service.get("reconciling") or actual_image != state["image"]:
        raise RuntimeError("Deploy the current immutable image completely before running verify-app")
    email = "thinkgrow-deploy-" + secrets.token_hex(10) + "@example.invalid"
    password = secrets.token_urlsafe(24); teacher_id = None; uid = None; app = admin_app(client)
    cookie = ""
    def call(path, payload=None, request_origin=origin):
        headers = {"Origin": request_origin, "Content-Type": "application/json", "Cookie": cookie}
        req = urllib.request.Request(base + path, data=json.dumps(payload).encode() if payload is not None else None,
                                     headers=headers, method="POST" if payload is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=75) as response:
                return response.status, json.load(response), response.headers
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read()), error.headers
    try:
        status, _, _ = call("/health")
        if status != 200:
            raise RuntimeError("Cloud Run liveness failed")
        if call("/ready")[0] != (200 if active else 503) or call("/api/essay/classes")[0] != 401:
            raise RuntimeError("Initial readiness/authentication gate failed")
        invite = secret_value(client, "thinkgrow-signup-invite")
        status, row, _ = call("/api/essay/register", {"name": "배포 확인용 합성 교사", "login": email,
                             "password": password, "signup_invite": invite})
        if status != 201:
            raise RuntimeError("Cloud teacher signup failed: " + row.get("code", "unknown"))
        teacher_id = row["id"]; uid = auth.get_user_by_email(email, app=app).uid
        status, _, headers = call("/api/essay/login", {"login": email, "password": password})
        if status != 200:
            raise RuntimeError("Cloud teacher login failed")
        jar = SimpleCookie(); jar.load(headers.get("Set-Cookie", ""))
        cookie = "__session=" + jar["__session"].value
        if call("/api/essay/session")[0] != 200:
            raise RuntimeError("Cloud session restoration failed")
        status, setup, _ = call("/api/essay/teacher-setup")
        if status != 200 or setup["cloud"]["data_access_allowed"]:
            raise RuntimeError("Initial school setup boundary failed")
        payload = {"revision": setup["revision"], "complete": False, "document": setup["document"],
                   "policy": {}, "cloud_approvals": {}}
        status, draft, _ = call("/api/essay/teacher-setup-save", payload)
        if status != 200 or draft["cloud"]["data_access_allowed"]:
            raise RuntimeError("Pending school policy must save without enabling student data")
        if call("/api/essay/class", {"name": "must-not-be-created"})[0] != (409 if active else 503):
            raise RuntimeError("School/maintenance write guard failed")
        if call("/api/essay/login", {"login": email, "password": password}, "https://wrong.invalid")[0] != 403:
            raise RuntimeError("Cross-origin authentication write was not blocked")
        if call("/api/essay/classes")[0] != 409:
            raise RuntimeError("Unapproved teacher could access student data")
        if active:
            time.sleep(2)
            previous_cookie = cookie
            if call("/api/essay/account", {"action": "revoke"})[0] != 200:
                raise RuntimeError("Account revocation is unavailable before school setup")
            cookie = previous_cookie
            if call("/api/essay/session")[0] != 401:
                raise RuntimeError("Revoked production API session did not return 401")
    finally:
        if not uid:
            try:
                uid = auth.get_user_by_email(email, app=app).uid
            except auth.UserNotFoundError:
                pass
        if teacher_id:
            db = firestore.client(app=app)
            profile = db.collection("teachers").document(teacher_id).get()
            if profile.exists and profile.to_dict().get("email") != email:
                raise RuntimeError("Cleanup ownership mismatch; no existing records were deleted")
            for name in ("teacherSetups", "teacherPolicies", "teacherAIAccounts", "teachers"):
                ref = db.collection(name).document(teacher_id); ref.delete()
                if ref.get().exists:
                    raise RuntimeError("Synthetic teacher fixture cleanup failed")
            if uid:
                for name in ("uidMappings", "teacherRecovery"):
                    ref = db.collection(name).document(uid); ref.delete()
                    if ref.get().exists:
                        raise RuntimeError("Synthetic mapping cleanup was not confirmed")
                ref = db.collection("teacherEmails").document(hashlib.sha256(email.casefold().encode()).hexdigest())
                ref.delete()
                if ref.get().exists:
                    raise RuntimeError("Synthetic email mapping cleanup was not confirmed")
            for row in db.collection("auditLogs").where("actor_id", "==", teacher_id).stream():
                row.reference.delete()
        if uid:
            auth.delete_user(uid, app=app)
            try:
                auth.get_user(uid, app=app)
            except auth.UserNotFoundError:
                pass
            else:
                raise RuntimeError("Synthetic Auth cleanup was not confirmed")
        firebase_admin.delete_app(app)
    state = load_state(); state.update(verified_image=actual_image, live_onboarding_verified=True)
    if hosting:
        state.update(live_hosting_verified=True, hosting_verified_image=actual_image)
    if active:
        state.update(live_active_verified=True, live_session_api_revocation_verified=True)
    save_state(state)
    log("Deployed signup/login/setup, school/write/Origin boundaries" + (" and revoked-session 401" if active else "") + " passed; exact fixtures removed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("inspect", "provision", "build", "resume-build", "deploy", "verify-auth", "verify-app", "verify-hosting", "verify-active", "activate", "configure-backups"))
    parser.add_argument("--runtime-config", type=Path, help="Explicit reviewer/quota JSON; never a secrets file")
    args = parser.parse_args()
    from scripts.firebase_runtime_config import read_policy
    if args.runtime_config and args.command not in {"deploy", "activate"}:
        parser.error("--runtime-config applies only to deploy or activate")
    runtime_policy = read_policy(args.runtime_config)
    client = Client()
    if args.command == "inspect":
        log(json.dumps(inspect(client), ensure_ascii=False, indent=2))
    elif args.command == "provision":
        provision(client)
    elif args.command == "build":
        build(client)
    elif args.command == "resume-build":
        resume_build(client)
    elif args.command == "verify-auth":
        verify_auth(client)
    elif args.command == "verify-app":
        verify_app(client)
    elif args.command == "verify-hosting":
        verify_app(client, hosting=True)
    elif args.command == "verify-active":
        verify_app(client, hosting=True, active=True)
    elif args.command == "configure-backups":
        configure_backup_scheduler(client)
    else:
        deploy(client, args.command == "activate", runtime_policy)


if __name__ == "__main__":
    try:
        main()
    except (CloudError, RuntimeError, ValueError, OSError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
