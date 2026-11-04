"""Publish only the common app list page (/apps.html and its assets).

Uses the same clone-and-add flow as publish_school_admin_pages.py, so every other
live Hosting file and the Hosting configuration stay unchanged.
"""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.publish_school_admin_pages import publish_pages

ASSETS=('apps.html','apps.css','apps.js','apps-catalog.js')
REPORT=ROOT/'docs/apps-page-hosting-release-2026-11-04.json'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish',action='store_true');args=parser.parse_args()
    publish_pages(ASSETS,REPORT,'Common app list page',args.publish,
                  '/apps.html',(b'/apps.css',b'/apps.js',b'/apps-catalog.js'))

if __name__=='__main__':main()
