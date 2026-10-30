import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[3]
SNAPSHOT = ROOT.parent / 'thinkgrow-eduworld-release-20261029'
sys.path.insert(0, str(SNAPSHOT))
from scripts import firebase_deploy as deploy
from scripts.school_signup_release import GcloudClient, route

GCLOUD = r'C:\Users\oswtv\AppData\Local\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd'
SERVICE = '/v2/projects/schoolclassscorecheck/locations/us-central1/services/think-grow-api'


def cli(*args):
    result = subprocess.run([GCLOUD, *args, '--project=schoolclassscorecheck', '--region=us-central1', '--quiet'], capture_output=True, text=True, timeout=900)
    if result.returncode:
        raise RuntimeError(result.stderr)


def checks(base):
    result = {}
    for path, expected in [('/health', 200), ('/ready', 200), ('/api/essay/classes', 401), ('/api/marketplace/search', 401)]:
        status = requests.get(base + path, timeout=45, allow_redirects=False).status_code
        result[path] = status
        if status != expected:
            raise RuntimeError(f'{base}{path}: {status}, expected {expected}')
    return result


def main():
    state = deploy.load_state()
    if state['build_id'] != 'd9435241-0636-4711-a1ad-8421ef6204f4' or state['build_status'] != 'SUCCESS':
        raise RuntimeError('Expected EduWorld build has not completed')
    client = GcloudClient()
    service = client.request('run.googleapis.com', SERVICE)
    active = [r for r in service['trafficStatuses'] if r.get('percent') == 100]
    if len(active) != 1:
        raise RuntimeError('Single production revision required')
    previous = active[0]['revision']
    if '/' not in previous:
        previous = SERVICE.removeprefix('/v2/') + '/revisions/' + previous
    prior = client.request('run.googleapis.com', '/v2/' + previous)
    image = state['image']
    if image == prior['containers'][0]['image']:
        raise RuntimeError('New build digest is not available yet')
    cli('run', 'deploy', 'think-grow-api', '--image=' + image, '--no-traffic', '--tag=ewreview')
    service = client.request('run.googleapis.com', SERVICE)
    target = service['latestCreatedRevision']
    candidate = client.request('run.googleapis.com', '/v2/' + target)
    if candidate['containers'][0]['image'] != image:
        raise RuntimeError('Candidate image mismatch')
    env = lambda revision: sorted(revision['containers'][0].get('env', []), key=lambda row: row['name'])
    if env(candidate) != env(prior):
        raise RuntimeError('Runtime environment changed unexpectedly')
    preview = checks('https://ewreview---think-grow-api-hsadavgjkq-uc.a.run.app')
    switched = False
    try:
        route(client, target)
        switched = True
        direct = checks(service['uri'])
        hosting = checks('https://schoolclassscorecheck.web.app')
        current = client.request('run.googleapis.com', SERVICE)
        live = [r for r in current['trafficStatuses'] if r.get('percent') == 100]
        if len(live) != 1 or not target.endswith('/' + live[0]['revision'].rsplit('/', 1)[-1]):
            raise RuntimeError('Traffic read-back mismatch')
        receipt = dict(passed=True, code_commit='bc07ff87', image=image, active_revision=target,
                       previous_revision=previous, runtime_environment_unchanged=True,
                       api_source_base='e1e68132', eduworld_tests_passed=126, registration_tests_passed=3,
                       preview_checks=preview, direct_checks=direct, hosting_checks=hosting,
                       live_gameplay_verified=False, b21_b22_included=False,
                       finished_at=datetime.now(timezone.utc).isoformat())
        output = ROOT / 'docs/releases/eduworld-release-2026-10-29.json'
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(receipt), flush=True)
    except Exception:
        if switched:
            route(client, previous)
        raise


if __name__ == '__main__':
    main()
