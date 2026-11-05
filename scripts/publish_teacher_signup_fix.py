"""Restore school-approved teacher signup on the live teacher pages, changing nothing else.

The live teacher pages still carry the old one-step signup form, which the API now
rejects (APPROVED_APPLICATION_REQUIRED). This script reads the files the active
Hosting version serves and changes only the signup parts:
  - /index.html and /교사용_프로그램/essay.html: the old signup <details> becomes the
    cloud-signup-ui mount, exactly as scripts/firebase_prepare.py builds it;
  - /교사용_프로그램/essay-app.js: adds the /cloud-signup-ui.js module and the
    registration-complete listener to essay.js.
Every other module and page byte is kept, and the bundle must re-serialize exactly.
"""
import argparse
import json
from pathlib import Path
import sys
import urllib.parse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.firebase_prepare import SIGNUP_DETAILS, SIGNUP_MOUNT, TEACHER_REGISTRATION_LISTENER
from scripts.publish_download_page import Client, active, read_live
from scripts.publish_school_admin_pages import publish_assets

PAGES = ('/index.html', '/교사용_프로그램/essay.html')
BUNDLE = '/교사용_프로그램/essay-app.js'
MODULE = '/cloud-signup-ui.js'
REPORT = ROOT / 'docs/teacher-signup-hosting-release-2026-11-05.json'


def patch_page(raw):
    page = raw.decode('utf-8')
    if 'cloud-signup-ui' in page:
        raise RuntimeError('Signup mount already present')
    if len(SIGNUP_DETAILS.findall(page)) != 1:
        raise RuntimeError('Old signup form not found exactly once')
    return SIGNUP_DETAILS.sub(SIGNUP_MOUNT, page, count=1).encode('utf-8')


def patch_bundle(raw, module_source):
    text = raw.decode('utf-8')
    start = text.index('const modules=') + len('const modules=')
    modules, end = json.JSONDecoder().raw_decode(text[start:])
    rebuild = lambda mods: (text[:start] + json.dumps(mods, ensure_ascii=False) + text[start + end:]).encode('utf-8')
    if rebuild(modules) != raw:
        raise RuntimeError('Live bundle does not re-serialize byte-for-byte')
    if any(m['path'] == MODULE for m in modules) or 'thinkgrow:teacher-registration-complete' in text:
        raise RuntimeError('Signup module already present')
    essay = [m for m in modules if m['path'].endswith('/essay.js')]
    if len(essay) != 1 or "$('created-recovery')" not in essay[0]['source']:
        raise RuntimeError('Expected exactly one teacher essay.js module with the account receipt')
    essay[0]['source'] += TEACHER_REGISTRATION_LISTENER
    modules.append({'path': MODULE, 'source': module_source})
    return rebuild(modules)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    client = Client()
    before = active(client)
    assets = {path: patch_page(read_live(urllib.parse.quote(path))) for path in PAGES}
    module_source = (ROOT / 'cloud/site/cloud-signup-ui.js').read_text(encoding='utf-8')
    assets[BUNDLE] = patch_bundle(read_live(urllib.parse.quote(BUNDLE)), module_source)
    publish_assets(assets, REPORT, 'Teacher pages: school-approved signup form', args.publish,
                   client=client, before=before, require_present=True)


if __name__ == '__main__':
    main()
