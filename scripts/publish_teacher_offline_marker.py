"""Add only the offline-submission roster marker to the live teacher essay bundle.

The branch teacher bundle carries many unreleased features, so it is not published.
This script reads the bundle the active Hosting version serves, inserts the one roster
line that shows installed-app offline submissions, and publishes that file alone.
"""
import argparse
import json
from pathlib import Path
import sys
import urllib.parse

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.publish_download_page import Client,active,read_live
from scripts.publish_school_admin_pages import publish_assets

PATH='/교사용_프로그램/essay-app.js'
REPORT=ROOT/'docs/teacher-offline-marker-hosting-release-2026-11-05.json'
ANCHOR="if(s.version)add(row,button('답안·채점',()=>gradeView(parent,report,s)));"
MARKER=("if(s.version?.input_mode==='student_offline')add(row,el('p','설치판 오프라인 제출'"
        "+(s.offline_submitted_at?' · 기기 제출 '+stamp(s.offline_submitted_at):'')"
        "+(s.offline_arrived_late?' · 마감 뒤 도착(기기 제출 시각으로 정시 인정)':'')));\n      ")

def patch(raw):
    text=raw.decode('utf-8')
    start=text.index('const modules=')+len('const modules=')
    modules,end=json.JSONDecoder().raw_decode(text[start:])
    rebuild=lambda mods:(text[:start]+json.dumps(mods,ensure_ascii=False)+text[start+end:]).encode('utf-8')
    if rebuild(modules)!=raw:raise RuntimeError('Live bundle does not re-serialize byte-for-byte')
    essay=[m for m in modules if m['path'].endswith('/essay.js')]
    if len(essay)!=1:raise RuntimeError('Expected exactly one essay.js module')
    source=essay[0]['source']
    if 'student_offline' in source:raise RuntimeError('Offline marker already present')
    if source.count(ANCHOR)!=1:raise RuntimeError('Roster anchor not found exactly once')
    essay[0]['source']=source.replace(ANCHOR,MARKER+ANCHOR)
    return rebuild(modules)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish',action='store_true');args=parser.parse_args()
    client=Client();before=active(client)
    data=patch(read_live(urllib.parse.quote(PATH)))
    publish_assets({PATH:data},REPORT,'Teacher roster: show installed-app offline submissions',args.publish,
                   client=client,before=before,require_present=True)

if __name__=='__main__':main()
