"""Publish version 2.0 once, only from a fully tested current main commit."""
import json
import os
from pathlib import Path
import subprocess

def gh(*args):
    return subprocess.run(["gh",*args],check=True,stdout=subprocess.PIPE,text=True).stdout

def main():
    if os.environ.get("GITHUB_REF") != "refs/heads/main" or os.environ.get("GITHUB_EVENT_NAME") != "push":
        raise SystemExit("Publication is restricted to the tested main push workflow")
    root=Path(__file__).resolve().parents[1]
    manifest=json.loads((root/"dist/release-manifest.json").read_text(encoding="utf-8"))
    sha=os.environ["GITHUB_SHA"];repo=os.environ["GITHUB_REPOSITORY"]
    if manifest["commit"]!=sha or manifest["version"]!="2.0":
        raise SystemExit("Release build does not match this tested commit")
    remote=json.loads(gh("api",f"repos/{repo}/git/ref/heads/main"))
    if remote["object"]["sha"]!=sha:
        raise SystemExit("main moved; an obsolete build will not be published")
    releases=json.loads(gh("api",f"repos/{repo}/releases"))
    existing=next((r for r in releases if r["tag_name"]=="v2.0"),None)
    if existing:
        raise SystemExit("v2.0 already exists; never overwrite a published version")
    gh("release","create","v2.0",str(root/"dist/think-grow-2.0.zip"),str(root/"dist/SHA256SUMS.txt"),str(root/"dist/release-manifest.json"),
       "--repo",repo,"--target",sha,"--title","생각쑥쑥 2.0","--notes-file",str(root/"RELEASE_NOTES_2.0.md"),"--latest")
    release=json.loads(gh("api",f"repos/{repo}/releases/tags/v2.0"))
    if release["draft"] or release["prerelease"] or {a["name"] for a in release["assets"]}!={"think-grow-2.0.zip","SHA256SUMS.txt","release-manifest.json"}:
        raise SystemExit("Release publication verification failed; manual inspection required")
    ref=json.loads(gh("api",f"repos/{repo}/git/ref/tags/v2.0"))
    if ref["object"]["sha"]!=sha:
        raise SystemExit("Tag does not identify the tested main commit")
    print(json.dumps({"url":release["html_url"],"commit":sha,"assets":[a["name"] for a in release["assets"]]},ensure_ascii=False))

if __name__=="__main__":
    main()

