"""Pure runtime environment merge; does not authenticate or change cloud resources."""
import copy
import json
import re

from scripts.public_origin import PROJECT as PRODUCTION_PROJECT, PUBLIC_ORIGIN

REVIEWERS = "THINKGROW_GAME_PACKAGE_REVIEWER_UIDS"
DEFAULTS = {REVIEWERS: "", "THINKGROW_GAME_STORAGE_QUOTA_BYTES": "262144000",
            "THINKGROW_GAME_DAILY_DOWNLOAD_QUOTA_BYTES": "1073741824"}


def validate_policy(values):
    if not isinstance(values, dict) or set(values) - DEFAULTS.keys():
        raise ValueError("Runtime policy accepts only reviewer and game quota keys")
    result = {}
    for name, value in values.items():
        if name == REVIEWERS:
            if not isinstance(value, str):
                raise ValueError("Reviewer UIDs must be a comma-separated string")
            uids = [uid.strip() for uid in value.split(",") if uid.strip()]
            if any(not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", uid)
                   or any(marker in uid.upper() for marker in ("REPLACE", "PLACEHOLDER", "YOUR_UID")) for uid in uids):
                raise ValueError("Use actual Firebase Auth reviewer UIDs, not placeholders")
            result[name] = ",".join(dict.fromkeys(uids))
        else:
            if isinstance(value, bool) or not isinstance(value, (str, int)) or not re.fullmatch(r"[0-9]+", str(value)):
                raise ValueError("Game quotas must be nonnegative integer bytes")
            if int(value) > 2**63 - 1:
                raise ValueError("Game quota is too large")
            result[name] = str(int(value))
    return result


def read_policy(path):
    return validate_policy(json.loads(path.read_text(encoding="utf-8-sig"))) if path else {}


def merge_environment(existing, state, project, activate=False, policy=None):
    """Preserve every existing variable/secret version, then apply controlled fields.

    Reviewer changes require a new maintenance-mode validation cycle. Activating
    an already verified image must not silently introduce a new policy.
    """
    rows = existing.get("template", {}).get("containers", [{}])[0].get("env", []) if existing else []
    env = {}
    for row in rows:
        name = row.get("name")
        if not name or name in env or ("value" in row and "valueSource" in row):
            raise ValueError("Existing environment is ambiguous; no deployment attempted")
        env[name] = copy.deepcopy(row)
    overrides = validate_policy(policy or {})
    for name, default in DEFAULTS.items():
        if name in env and "valueSource" in env[name]:
            if name in overrides:
                raise ValueError("Explicit policy cannot replace a secret-backed setting")
            continue  # Preserve reference; do not resolve its secret payload.
        current = validate_policy({name: env.get(name, {}).get("value", default)})[name]
        if activate and name in overrides and overrides[name] != current:
            raise ValueError("Policy changes require maintenance deployment and verification before activation")
        env[name] = {"name": name, "value": overrides.get(name, current)}
    defaults = {"THINKGROW_ENV": "cloud", "GCLOUD_PROJECT": project,
                "THINKGROW_TEACHER_SIGNUP_MODE": "school_approval",
                "THINKGROW_PUBLIC_ORIGIN": f"https://{project}.web.app",
                "THINKGROW_MEDIA_BUCKET": project + "-media",
                "THINKGROW_RETENTION_BACKUP_BUCKET": project + "-retention-backups",
                "THINKGROW_ENGINE_ORIGIN": state.get("cloud_run_url", ""),
                "THINKGROW_BACKUP_AUDIENCE": state.get("cloud_run_url", ""),
                "THINKGROW_ADMIN_API_URL": state.get(
                    "admin_api_url", "https://thinkgrow-admin-api-hsadavgjkq-uc.a.run.app"),
                "THINKGROW_ADMIN_SERVICE_ACCOUNT_EMAIL": state.get(
                    "admin_service_account_email", f"thinkgrow-admin-api-sa@{project}.iam.gserviceaccount.com"),
                "THINKGROW_SERVICE_URL": state.get(
                    "cloud_run_url", "https://think-grow-api-hsadavgjkq-uc.a.run.app"),
                "THINKGROW_BACKUP_SCHEDULER_EMAIL": f"think-grow-backup-scheduler@{project}.iam.gserviceaccount.com"}
    for name, value in defaults.items():
        env.setdefault(name, {"name": name, "value": value})
    if project == PRODUCTION_PROJECT:
        # D-2: production answers on thinkgrow.kr. Set it explicitly so the previous
        # revision's web.app value is not carried over; rollback is the previous revision.
        env["THINKGROW_PUBLIC_ORIGIN"] = {"name": "THINKGROW_PUBLIC_ORIGIN", "value": PUBLIC_ORIGIN}
    # These deployment controls must never inherit the previous revision's mode.
    for name, value in {"THINKGROW_ENV": "cloud", "GCLOUD_PROJECT": project,
                        "THINKGROW_TEACHER_SIGNUP_MODE": "school_approval",
                        "THINKGROW_SERVICE_STATE": "active" if activate else "maintenance",
                        "THINKGROW_PRODUCTION_VERIFIED": "1" if activate else "0"}.items():
        env[name] = {"name": name, "value": value}
    # The online shared signup code is intentionally not propagated to Cloud Run.
    env.pop("THINKGROW_TEACHER_SIGNUP_INVITE", None)
    for name, secret in (("THINKGROW_SECRET_MASTER_KEY", "thinkgrow-master-key"),
                         ("FIREBASE_WEB_API_KEY", "thinkgrow-firebase-web-key")):
        env.setdefault(name, {"name": name, "valueSource": {"secretKeyRef": {"secret": secret, "version": "latest"}}})
    return list(env.values())
