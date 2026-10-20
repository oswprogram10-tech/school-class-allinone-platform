"""Read-only cloud release/rollback receipt; never read private objects or secrets."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.firebase_deploy import Client, PROJECT, REGION, SERVICE


def public_file(path):
    if not isinstance(path, str) or ".." in path.split("/") or "\\" in path:
        raise ValueError("Invalid public path")
    url = f"https://{PROJECT}.web.app/" + urllib.parse.quote(path.lstrip("/"), safe="/")
    try:
        with urllib.request.urlopen(url, timeout=25) as response:
            data = response.read()
            return {"path": path, "status": response.status, "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest()}
    except urllib.error.HTTPError as exc:
        return {"path": path, "status": exc.code}


def snapshot(client):
    errors = []
    def get(host, path):
        # All control-plane operations in this script pass through this GET-only adapter.
        return client.request(host, path, method="GET")
    def checked(label, fn):
        try:
            return fn()
        except Exception as exc:
            errors.append({"component": label, "error_type": type(exc).__name__, "status": getattr(exc, "status", None)})
            return None
    def paged(host, path, key):
        rows, token = [], None
        while True:
            url = path + (("&" if "?" in path else "?") + "pageToken=" + urllib.parse.quote(token, safe="") if token else "")
            page = get(host, url)
            rows.extend(page.get(key, []))
            token = page.get("nextPageToken")
            if not token:
                return rows
    result = {"captured_at_utc": datetime.now(timezone.utc).isoformat(), "project": PROJECT,
              "remote_mutations": False, "private_data_read": False, "errors": errors}
    run_path = f"/v2/projects/{PROJECT}/locations/{REGION}/services/{SERVICE}"
    service = checked("cloud_run", lambda: get("run.googleapis.com", run_path))
    if service:
        container = service.get("template", {}).get("containers", [{}])[0]
        environment = []
        for row in container.get("env", []):
            safe = {"name": row["name"], "kind": "secret_reference" if row.get("valueSource") else "literal"}
            if row.get("valueSource"):
                safe["valueSource"] = row["valueSource"]
            elif row["name"] in {"THINKGROW_SERVICE_STATE", "THINKGROW_PRODUCTION_VERIFIED", "THINKGROW_GAME_STORAGE_QUOTA_BYTES", "THINKGROW_GAME_DAILY_DOWNLOAD_QUOTA_BYTES"}:
                safe["value"] = row.get("value")
            elif row["name"] == "THINKGROW_GAME_PACKAGE_REVIEWER_UIDS":
                safe["configured_uid_count"] = len([x for x in row.get("value", "").split(",") if x.strip()])
            environment.append(safe)
        result["cloud_run"] = {"uri": service.get("uri"), "image": container.get("image"),
            "latestReadyRevision": service.get("latestReadyRevision"), "trafficStatuses": service.get("trafficStatuses"),
            "serviceAccount": service.get("template", {}).get("serviceAccount"), "environment": environment,
            "conditions": [{"type": x.get("type"), "state": x.get("state")} for x in service.get("conditions", [])]}
        revisions = checked("revisions", lambda: paged("run.googleapis.com", run_path + "/revisions?pageSize=10", "revisions"))
        result["rollback_revisions"] = [{"name": x.get("name"), "image": x.get("containers", [{}])[0].get("image"),
                                          "createTime": x.get("createTime")} for x in (revisions or [])][:10]
    releases = checked("hosting", lambda: paged("firebasehosting.googleapis.com",
        f"/v1beta1/sites/{PROJECT}/releases?pageSize=100", "releases"))
    if releases:
        result["hosting_releases"] = [{"name": r.get("name"), "releaseTime": r.get("releaseTime"),
                                       "version": r.get("version", {}).get("name")} for r in releases[:2]]
        version_name = releases[0]["version"]["name"]
        version = checked("hosting_version", lambda: get("firebasehosting.googleapis.com", "/v1beta1/" + version_name))
        result["hosting_version"] = {k: version.get(k) for k in ("name", "status", "fileCount", "versionBytes")} if version else None
        files = checked("hosting_file_list", lambda: paged("firebasehosting.googleapis.com", "/v1beta1/" + version_name + "/files?pageSize=1000", "files"))
        if files is not None:
            with ThreadPoolExecutor(max_workers=6) as pool:
                fetched = list(pool.map(lambda f: checked("public_file", lambda: public_file(f["path"])), files))
            result["public_files"] = [x for x in fetched if x]
            result["public_files_total_bytes"] = sum(x.get("bytes", 0) for x in result["public_files"])
            if any(not x or x.get("status") != 200 for x in fetched):
                errors.append({"component": "public_files", "error_type": "IncompletePublicDownload"})
    indexes = checked("indexes", lambda: paged("firestore.googleapis.com",
        f"/v1/projects/{PROJECT}/databases/(default)/collectionGroups/-/indexes", "indexes"))
    result["firestore_indexes"] = [{k: x.get(k) for k in ("name", "state", "queryScope", "fields")} for x in (indexes or [])]
    rules = checked("rules", lambda: paged("firebaserules.googleapis.com", f"/v1/projects/{PROJECT}/releases", "releases"))
    result["rules_releases"] = [{k: x.get(k) for k in ("name", "rulesetName", "updateTime")} for x in (rules or [])]
    result["ruleset_files"] = []
    for release in rules or []:
        ruleset = checked("ruleset", lambda r=release: get("firebaserules.googleapis.com", "/v1/" + r["rulesetName"]))
        for row in (ruleset or {}).get("source", {}).get("files", []):
            raw = row.get("content", "").encode("utf-8")
            result["ruleset_files"].append({"release": release["name"], "name": row.get("name"),
                                           "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})
    jobs = checked("scheduler", lambda: paged("cloudscheduler.googleapis.com", f"/v1/projects/{PROJECT}/locations/{REGION}/jobs", "jobs"))
    result["scheduler"] = [{"name": x.get("name"), "state": x.get("state"), "schedule": x.get("schedule"),
        "timeZone": x.get("timeZone"), "lastAttemptTime": x.get("lastAttemptTime"), "status": x.get("status"),
        "target_uri": x.get("httpTarget", {}).get("uri"), "oidc": x.get("httpTarget", {}).get("oidcToken")} for x in (jobs or [])]
    result["buckets"] = []
    for suffix in ("media", "retention-backups", "builds"):
        bucket = checked("bucket_" + suffix, lambda s=suffix: get("storage.googleapis.com", f"/storage/v1/b/{PROJECT}-{s}"))
        if bucket:
            result["buckets"].append({k: bucket.get(k) for k in ("name", "location", "iamConfiguration", "retentionPolicy", "lifecycle")})
    result["public_probes"] = [checked("probe", lambda p=p: public_file(p)) for p in ("", "health", "ready", "api/essay/classes")]
    result["status"] = "complete" if not errors else "incomplete"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.absolute()
    if not output.resolve().is_relative_to(ROOT / "tests/device-results") or output.exists():
        raise ValueError("Use an unused receipt path under tests/device-results/")
    client = Client()
    client.access_token()  # Check authentication once; do not emit credentials.
    report = snapshot(client)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(json.dumps({"output": str(output), "status": report["status"], "errors": report["errors"],
                      "hosting_files": len(report.get("public_files", [])), "hosting_bytes": report.get("public_files_total_bytes")}, ensure_ascii=True))
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
