"""Release only the email-verification static assets over the current Hosting version.

The default is a read-only plan. --publish requires the exact observed version.
Existing file hashes and Hosting rules are retained; no Cloud Run or DB calls.
"""
import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parents[1]
ADMIN = ROOT.parent / "thinkgrow-admin"
PROJECT = "schoolclassscorecheck"
BASE = "https://firebasehosting.googleapis.com/v1beta1/"
GCLOUD = Path(r"C:\Users\oswtv\AppData\Local\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd")
MARKER = b"/* thinkgrow-email-verification-v1 */"


class Hosting:
    def __init__(self):
        result = subprocess.run([str(GCLOUD), "auth", "print-access-token", "--account=oswprogram10@gmail.com"],
                                capture_output=True, text=True, timeout=45)
        if result.returncode or not result.stdout.strip():
            raise RuntimeError("Google Cloud authentication unavailable; no release created")
        self.headers = {"Authorization": "Bearer " + result.stdout.strip(), "x-goog-user-project": PROJECT}

    def api(self, path, method="GET", payload=None):
        r = requests.request(method, BASE + path, headers=self.headers, json=payload, timeout=30)
        r.raise_for_status()
        return r.json() if r.content else {}

    def current(self, site):
        rows = self.api(f"sites/{site}/releases?pageSize=1").get("releases", [])
        if not rows or not rows[0].get("version", {}).get("name"):
            raise RuntimeError("Active Hosting release unavailable")
        return rows[0]["version"]["name"]

    def files(self, version):
        result, token = {}, ""
        while True:
            page = self.api(version + "/files?pageSize=1000" + ("&pageToken=" + quote(token, safe="") if token else ""))
            for entry in page.get("files", []):
                if entry.get("status") != "ACTIVE":
                    raise RuntimeError("Source Hosting file is not active")
                result[entry["path"]] = entry["hash"]
            token = page.get("nextPageToken")
            if not token:
                return result


def patches(kind):
    if kind == "teacher-signup":
        from scripts.firebase_prepare import prepare
        output = ROOT / "dist/firebase-school-signup"
        prepare(ROOT, output)
        public = output / "hosting"
        names = ("index.html", "교사용_프로그램/essay.html", "교사용_프로그램/essay-app.js", "cloud-signup-ui.js")
        result = {"/" + name: (public / name).read_bytes() for name in names}
        if any(b'cloud-signup-ui' not in result['/' + name] for name in names[:2]):
            raise RuntimeError("Generated teacher signup entry missing")
        if b'/cloud-signup-ui.js' not in result['/교사용_프로그램/essay-app.js']:
            raise RuntimeError("Generated teacher signup module missing")
        site = PROJECT
    elif kind == "teacher":
        site = PROJECT
        bundle_path = "/교사용_프로그램/essay-app.js"
        old = requests.get(f"https://{site}.web.app" + quote(bundle_path),
                           headers={"Cache-Control": "no-cache"}, timeout=30)
        old.raise_for_status()
        if MARKER in old.content or b"/cloud-email-verification-ui.js" in old.content:
            raise RuntimeError("Email verification is already present; refusing a duplicate injection")
        if b"const modules=" not in old.content:
            raise RuntimeError("Unexpected active bundle format")
        names = ("email-verification.html", "email-verification.js", "cloud-email-verification-ui.js")
        result = {"/" + name: (ROOT / "cloud/site" / name).read_bytes() for name in names}
        result[bundle_path] = old.content + b"\n" + MARKER + b"\n" + result["/cloud-email-verification-ui.js"]
    else:
        site = "thinkgrow-admin-" + PROJECT
        dist = ADMIN / "web/dist"
        index = (dist / "index.html").read_bytes()
        if b"/assets/" not in index:
            raise RuntimeError("Production administrator web build missing")
        result = {"/" + p.relative_to(dist).as_posix(): p.read_bytes() for p in dist.rglob("*") if p.is_file()}
        if any(not (p == "/index.html" or p.startswith("/assets/")) for p in result):
            raise RuntimeError("Unexpected administrator build output")
        if not any("이메일 인증 메일 보내기".encode() in data for data in result.values()):
            raise RuntimeError("Administrator build does not contain verification entry")
    return site, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", choices=("teacher", "teacher-signup", "admin"))
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--expected-version")
    args = parser.parse_args()
    site = PROJECT if args.site.startswith("teacher") else "thinkgrow-admin-" + PROJECT
    api = Hosting()
    baseline = api.current(site)
    if args.expected_version and args.expected_version != baseline:
        raise RuntimeError("Active release changed; inspect and prepare a new plan")
    old_version = api.api(baseline)
    previous_files = api.files(baseline)
    _, changes = patches(args.site)
    files = dict(previous_files)
    uploads = {}
    for name, data in changes.items():
        compressed = gzip.compress(data, mtime=0)
        fingerprint = hashlib.sha256(compressed).hexdigest()
        uploads[fingerprint] = compressed
        files[name] = fingerprint
    receipt = {
        "site": site, "baseline_version": baseline, "previous_files": len(previous_files),
        "result_files": len(files), "changed_paths": sorted(changes),
        "content_sha256": {name: hashlib.sha256(data).hexdigest() for name, data in changes.items()},
        "cloud_run_changed": False, "database_changed": False,
    }
    print(json.dumps(receipt, ensure_ascii=True), flush=True)
    if not args.publish:
        return
    if args.expected_version != baseline:
        raise RuntimeError("Publishing requires --expected-version from the read-only plan")
    if api.current(site) != baseline:
        raise RuntimeError("Concurrent Hosting release detected")
    version = api.api(f"sites/{site}/versions", "POST", {"config": old_version["config"]})["name"]
    populate = api.api(version + ":populateFiles", "POST", {"files": files})
    upload_url = populate.get("uploadUrl", "")
    if upload_url != "https://upload-firebasehosting.googleapis.com/upload/" + version + "/files":
        raise RuntimeError("Unexpected upload target; version not released")
    for fingerprint in populate.get("uploadRequiredHashes", []):
        if fingerprint not in uploads:
            raise RuntimeError("An unchanged file requires upload; version not released")
        r = requests.post(upload_url + "/" + fingerprint, headers={**api.headers, "Content-Type": "application/octet-stream"},
                          data=uploads[fingerprint], timeout=30)
        r.raise_for_status()
    finalized = api.api(version + "?updateMask=status", "PATCH", {"status": "FINALIZED"})
    if finalized.get("status") != "FINALIZED" or api.files(version) != files or finalized.get("config") != old_version["config"]:
        raise RuntimeError("New Hosting version did not preserve files and rules; not released")
    if api.current(site) != baseline:
        raise RuntimeError("Concurrent Hosting release detected; finalized version not released")
    release = api.api(f"sites/{site}/releases?versionName=" + quote(version, safe=""), "POST",
                      {"message": "Publish " + args.site + "; preserve other assets and Hosting rules"})
    receipt.update(version=version, release=release["name"], released_at=release.get("releaseTime"),
                   verified_files=api.files(version) == files)
    output = ROOT / "docs/releases" / ("email-verification-" + args.site + "-2026-10-22.json")
    output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if api.current(site) != version:
        raise RuntimeError("Unexpected active release after publication; inspect recorded receipt")
    # Verify each changed file through the public site; no login or email is sent.
    for name, expected in changes.items():
        r = requests.get(f"https://{site}.web.app" + quote(name), headers={"Cache-Control": "no-cache"}, timeout=30)
        r.raise_for_status()
        if r.content != expected:
            raise RuntimeError("Public asset differs after release: " + name + "; previous version is recorded for rollback")
    receipt["public_assets_verified"] = True
    receipt["verified_at"] = datetime.now(timezone.utc).isoformat()
    output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"published": version, "public_assets_verified": True, "receipt": str(output)}), flush=True)


if __name__ == "__main__":
    main()
