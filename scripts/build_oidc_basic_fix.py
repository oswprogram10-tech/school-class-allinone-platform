"""Build and privately stage a one-file fix on the exact approved production image."""
import hashlib
import io
import json
import subprocess
import tarfile
import time
from urllib.parse import quote

from scripts.school_signup_release import GcloudClient
from scripts.stage_app_identity_core import ROOT, RUN, CORE, GCLOUD, checks, one_revision
from scripts.firebase_deploy import PROJECT, REGION, BUILDER


def main():
    client = GcloudClient()
    receipt_path = RUN / 'basic-fix-candidate.json'
    baseline = json.loads((RUN / 'core-candidate.json').read_text(encoding='utf-8'))
    service = client.request('run.googleapis.com', CORE)
    previous = one_revision(service)
    if previous != baseline['candidate_revision'] or not baseline.get('activated'):
        raise RuntimeError('Production baseline changed')
    revision = client.request('run.googleapis.com', '/v2/' + previous)
    if revision['containers'][0]['image'] != baseline['image']:
        raise RuntimeError('Production parent image differs')
    source = (ROOT / 'cloud/oidc_provider.py').read_bytes()
    dockerfile = ('FROM ' + baseline['image'] + '\nCOPY --chown=app:app oidc_provider.py /app/cloud/oidc_provider.py\nUSER app\n').encode()
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode='w:gz') as archive:
        for name, raw in [('Dockerfile', dockerfile), ('oidc_provider.py', source)]:
            info = tarfile.TarInfo(name); info.size = len(raw); info.mode = 0o644
            archive.addfile(info, io.BytesIO(raw))
    archive_bytes = stream.getvalue()
    digest = hashlib.sha256(archive_bytes).hexdigest()
    obj = f'sources/apps/oidc-basic-fix/{digest}.tar.gz'
    tag = f'{REGION}-docker.pkg.dev/{PROJECT}/thinkgrowing/api:oidc-basic-{digest[:12]}'
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        if receipt['source_sha256'] != hashlib.sha256(source).hexdigest() or receipt['parent_image'] != baseline['image']:
            raise RuntimeError('Recorded build source differs')
        tag = receipt['image_tag']
    else:
        client.request('storage.googleapis.com', f'/upload/storage/v1/b/{PROJECT}-builds/o?uploadType=media&ifGenerationMatch=0&name=' + quote(obj, safe=''),
                       'POST', raw=archive_bytes, content_type='application/gzip')
        operation = client.request('cloudbuild.googleapis.com', f'/v1/projects/{PROJECT}/locations/{REGION}/builds', 'POST', {
        'source': {'storageSource': {'bucket': PROJECT + '-builds', 'object': obj}},
        'steps': [{'name': 'gcr.io/cloud-builders/docker', 'args': ['build', '-t', tag, '.']}],
        'images': [tag], 'serviceAccount': f'projects/{PROJECT}/serviceAccounts/{BUILDER}',
        'options': {'logging': 'CLOUD_LOGGING_ONLY'}, 'timeout': '1200s'})
        receipt = {'operation': operation['name'], 'parent_image': baseline['image'], 'previous_revision': previous,
               'image_tag': tag, 'changed_source': 'cloud/oidc_provider.py', 'source_sha256': hashlib.sha256(source).hexdigest(), 'activated': False}
        receipt_path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
        print('One-file authentication fix build submitted; production traffic unchanged.', flush=True)
    builds = client.request('cloudbuild.googleapis.com', f'/v1/projects/{PROJECT}/locations/{REGION}/builds?pageSize=100').get('builds', [])
    build = next(row for row in builds if tag in row.get('images', []))
    deadline = time.monotonic() + 1200
    while True:
        response = client.request('cloudbuild.googleapis.com', f'/v1/projects/{PROJECT}/locations/{REGION}/builds/{build["id"]}')
        if response.get('status') not in {'WORKING', 'QUEUED', 'STATUS_UNKNOWN'}:
            break
        if time.monotonic() > deadline:
            raise RuntimeError('Build still running; resume the recorded build')
        time.sleep(5)
    if response.get('status') != 'SUCCESS':
        raise RuntimeError('Build did not succeed')
    receipt.update(build_id=response['id'], image=tag.rsplit(':', 1)[0] + '@' + response['results']['images'][0]['digest'])
    receipt_path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    if receipt.get('candidate_revision'):
        print('Candidate already staged; use recorded revision for verification.')
        return
    result = subprocess.run([GCLOUD, 'run', 'deploy', 'think-grow-api', '--project=' + PROJECT, '--region=' + REGION,
        '--image=' + receipt['image'], '--no-traffic', '--tag=appfix', '--quiet'], capture_output=True, text=True, timeout=900)
    if result.returncode:
        raise RuntimeError(result.stderr)
    service = client.request('run.googleapis.com', CORE)
    target = service['latestCreatedRevision']
    candidate = client.request('run.googleapis.com', '/v2/' + target)
    if candidate['containers'][0].get('env') != revision['containers'][0].get('env'):
        raise RuntimeError('Runtime environment unexpectedly changed')
    preview = service['uri'].replace('https://', 'https://appfix---', 1)
    receipt.update(candidate_revision=target, preview_checks=checks(preview), environment_preserved=True)
    receipt_path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    print('One-file fix staged and healthy; production traffic unchanged.', flush=True)


if __name__ == '__main__':
    main()
