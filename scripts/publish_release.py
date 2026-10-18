"""Publish a stable package once, only from a fully tested current main commit."""
import json
import os
from pathlib import Path
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.build_release import validate_release_identity

def gh(*args):
    return subprocess.run(["gh",*args],check=True,stdout=subprocess.PIPE,text=True).stdout

def release_metadata(manifest, commit_sha):
    identity = {key: manifest[key] for key in ("name", "version", "tag") if key in manifest}
    if "releaseName" in manifest:
        identity["releaseName"] = manifest["releaseName"]
    validate_release_identity(identity)
    version = identity["version"]
    if "-" in version:
        raise ValueError("Pre-release builds cannot be published as stable releases")
    if manifest.get("commit") != commit_sha:
        raise ValueError("Release build does not match this tested commit")
    notes = f"docs/releases/RELEASE_NOTES_{version}.md"
    title = f"생각쑥쑥 {version}"
    if identity.get("releaseName"):
        title += f" — {identity['releaseName']}"
    return {
        "version": version,
        "tag": identity["tag"],
        "title": title,
        "notes": notes,
        "package": f"think-grow-{version}.zip",
        "assets": {f"think-grow-{version}.zip", "SHA256SUMS.txt", "release-manifest.json"},
    }

def main():
    if os.environ.get("GITHUB_REF") != "refs/heads/main" or os.environ.get("GITHUB_EVENT_NAME") != "push":
        raise SystemExit("Publication is restricted to the tested main push workflow")
    root=Path(__file__).resolve().parents[1]
    manifest=json.loads((root/"dist/release-manifest.json").read_text(encoding="utf-8"))
    sha=os.environ["GITHUB_SHA"];repo=os.environ["GITHUB_REPOSITORY"]
    try:
        release = release_metadata(manifest, sha)
    except (KeyError, ValueError) as error:
        raise SystemExit(str(error)) from error
    remote=json.loads(gh("api",f"repos/{repo}/git/ref/heads/main"))
    if remote["object"]["sha"]!=sha:
        raise SystemExit("main moved; an obsolete build will not be published")
    releases=json.loads(gh("api",f"repos/{repo}/releases?per_page=100"))
    existing=next((r for r in releases if r["tag_name"]==release["tag"]),None)
    if existing:
        raise SystemExit(f"{release['tag']} already exists; never overwrite a published version")
    gh("release","create",release["tag"],str(root/"dist"/release["package"]),str(root/"dist/SHA256SUMS.txt"),str(root/"dist/release-manifest.json"),
       "--repo",repo,"--target",sha,"--title",release["title"],"--notes-file",str(root/release["notes"]),"--latest")
    published=json.loads(gh("api",f"repos/{repo}/releases/tags/{release['tag']}"))
    if published["draft"] or published["prerelease"] or {a["name"] for a in published["assets"]}!=release["assets"]:
        raise SystemExit("Release publication verification failed; manual inspection required")
    ref=json.loads(gh("api",f"repos/{repo}/git/ref/tags/{release['tag']}"))
    if ref["object"]["sha"]!=sha:
        raise SystemExit("Tag does not identify the tested main commit")
    print(json.dumps({"url":published["html_url"],"commit":sha,"assets":[a["name"] for a in published["assets"]]},ensure_ascii=False))

if __name__=="__main__":
    main()

