"""Publish only the preparation screen, preserving the current Hosting version.

Default: read-only plan. --publish clones the current version and changes six
allowlisted text assets. No executable, app package, API or database is deployed.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.firebase_deploy import Client, PROJECT

HOST = "firebasehosting.googleapis.com"
SITE = "sites/" + PROJECT
BASE = "https://" + PROJECT + ".web.app"
ASSETS = ("downloads.html", "downloads.css", "downloads.js", "downloads/catalog.json", "public-home.css")
LINK = '<a href="/downloads.html">설치판 다운로드</a>'.encode("utf-8")


def read_live(path):
    request = urllib.request.Request(BASE + path, headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def active(client):
    releases = client.request(HOST, "/v1beta1/" + SITE + "/releases?pageSize=1")["releases"]
    if not releases or releases[0].get("type") != "DEPLOY":
        raise RuntimeError("Expected an active deployed version")
    return releases[0]["version"]


def files(client, name):
    found = {}
    token = ""
    while True:
        query = urllib.parse.urlencode({"pageSize": 1000, "pageToken": token})
        page = client.request(HOST, "/v1beta1/" + name + "/files?" + query)
        for file in page.get("files", []):
            found[file["path"]] = file["hash"]
        token = page.get("nextPageToken", "")
        if not token:
            return found


def wait(client, operation):
    deadline = time.monotonic() + 180
    while not operation.get("done"):
        if time.monotonic() > deadline:
            raise RuntimeError("Clone timed out; no release was created")
        time.sleep(2)
        operation = client.request(HOST, "/v1beta1/" + operation["name"])
    if operation.get("error"):
        raise RuntimeError("Clone failed")
    return operation["response"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    client = Client()
    before = active(client)
    original = read_live("/")
    if b'href="/downloads.html"' in original:
        homepage = original
    else:
        if original.count(b"</nav>") < 1:
            raise RuntimeError("Homepage navigation not found")
        homepage = original.replace(b"</nav>", LINK + b"</nav>", 1)
    assets = {"/index.html": homepage}
    assets.update({"/" + name: (ROOT / "cloud/site" / name).read_bytes() for name in ASSETS})
    catalog = json.loads(assets["/downloads/catalog.json"])
    if catalog.get("publication_approved") is not False or catalog.get("releases") != []:
        raise RuntimeError("Preparation-screen publishing must not expose release files")
    report = {"source_version": before["name"], "paths": sorted(assets), "files_published": False}
    if not args.publish:
        print(json.dumps(report))
        return
    source_files = files(client, before["name"])
    version = wait(client, client.request(HOST, "/v1beta1/" + SITE + "/versions:clone", "POST",
                   {"sourceVersion": before["name"], "finalize": False}))
    name = version.get("name") or version.get("version", {}).get("name")
    if not name or not name.startswith(SITE + "/versions/"):
        raise RuntimeError("Unexpected cloned version")
    cloned = client.request(HOST, "/v1beta1/" + name)
    if cloned.get("config") != before.get("config"):
        raise RuntimeError("Clone did not preserve Hosting configuration")
    zipped = {path: gzip.compress(data, mtime=0) for path, data in assets.items()}
    hashes = {path: hashlib.sha256(data).hexdigest() for path, data in zipped.items()}
    populated = client.request(HOST, "/v1beta1/" + name + ":populateFiles", "POST", {"files": hashes})
    upload_url = urllib.parse.urlsplit(populated.get("uploadUrl", ""))
    if upload_url.scheme != "https" or upload_url.hostname != "upload-firebasehosting.googleapis.com":
        raise RuntimeError("Unexpected upload destination")
    by_hash = {hashes[path]: data for path, data in zipped.items()}
    for digest in populated.get("uploadRequiredHashes", []):
        if digest not in by_hash:
            raise RuntimeError("Unexpected upload requested")
        client.request(upload_url.hostname, upload_url.path.rstrip("/") + "/" + digest,
                       "POST", raw=by_hash[digest], content_type="application/octet-stream")
    final_files = files(client, name)
    expected = {**source_files, **hashes}
    if final_files != expected:
        raise RuntimeError("Cloned file map differs outside the intended six paths")
    client.request(HOST, "/v1beta1/" + name + "?updateMask=status", "PATCH", {"status": "FINALIZED"})
    if active(client)["name"] != before["name"] or read_live("/") != original:
        raise RuntimeError("Concurrent deployment detected; no release created")
    release = client.request(HOST, "/v1beta1/" + SITE + "/releases?" + urllib.parse.urlencode({"versionName": name}),
                             "POST", {"message": "Download preparation screen only; no application binaries"})
    mismatches = []
    for path, data in assets.items():
        for attempt in range(5):
            if read_live("/" if path == "/index.html" else path) == data:
                break
            time.sleep(2)
        else:
            mismatches.append(path)
    report.update({"version": name, "release": release["name"], "verified": not mismatches,
                   "mismatches": mismatches, "config_preserved": True,
                   "unrelated_files_preserved": True, "before_count": len(source_files), "after_count": len(final_files)})
    report_path = ROOT / "docs/offline-app/download-page-release-2026-11-03.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))
    if mismatches:
        raise RuntimeError("Published asset verification failed; see release report")


if __name__ == "__main__":
    main()
