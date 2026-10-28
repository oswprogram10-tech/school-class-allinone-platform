"""Verify real installed app clients against token endpoint, without any user/code/session."""
import base64
import json
import subprocess

from scripts.school_signup_release import GcloudClient
from scripts.stage_app_identity_core import ROOT, RUN, CORE, checks, one_revision
from scripts.firebase_deploy import PROJECT


def verify(base):
    if base not in {'https://appfix---think-grow-api-hsadavgjkq-uc.a.run.app',
                    'https://schoolclassscorecheck.web.app'}:
        raise RuntimeError('Unapproved endpoint')
    client = GcloudClient()
    services = json.loads((RUN / 'services.json').read_text(encoding='utf-8'))
    script = r'''
import { ClientSecretBasic } from 'oauth4webapi';
let input=''; for await (const chunk of process.stdin) input+=chunk;
const data=JSON.parse(input);
async function exchange(secret) {
  const headers=new Headers({'content-type':'application/x-www-form-urlencoded'});
  const body=new URLSearchParams({grant_type:'authorization_code',code:'nonexistent-diagnostic-code',
      code_verifier:'v'.repeat(43),redirect_uri:data.redirect});
  ClientSecretBasic(secret)({}, {client_id:data.clientId}, body, headers);
  const response=await fetch(data.base+'/api/oidc/token',{method:'POST',headers,body});
  return {status:response.status,error:(await response.json()).error};
}
const good=await exchange(data.secret); const bad=await exchange(data.secret+'wrong');
if(good.status!==400 || good.error!=='invalid_grant' || bad.status!==401 || bad.error!=='invalid_client')
  throw new Error('Client authentication check failed: '+JSON.stringify({good,bad}));
process.stdout.write(JSON.stringify({valid_client_invalid_code:good.status,wrong_secret_denied:bad.status}));
'''
    results = {}
    for short, row in services.items():
        resource = client.request('secretmanager.googleapis.com', f'/v1/projects/{PROJECT}/secrets/thinkgrow-{short}-client-secret/versions/1:access')
        secret = base64.b64decode(resource['payload']['data']).decode()
        result = subprocess.run(['node', '--input-type=module', '--eval', script],
            cwd=ROOT / 'apps' / row['service'],
            input=json.dumps({'secret': secret, 'clientId': row['client_id'], 'redirect': row['redirect_uri'], 'base': base}),
            capture_output=True, text=True, timeout=90)
        del secret, resource
        if result.returncode:
            raise RuntimeError(short + ' library authentication failed: ' + result.stderr[-1200:])
        results[short] = json.loads(result.stdout)
    return results


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--activate', action='store_true')
    args = parser.parse_args()
    path = RUN / 'basic-fix-candidate.json'
    receipt = json.loads(path.read_text(encoding='utf-8'))
    receipt['real_library_preview_checks'] = verify('https://appfix---think-grow-api-hsadavgjkq-uc.a.run.app')
    path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    print('Both installed app libraries authenticate correctly; wrong secrets are denied.', flush=True)
    if args.activate:
        from scripts.school_signup_release import route
        client = GcloudClient()
        if one_revision(client.request('run.googleapis.com', CORE)) != receipt['previous_revision']:
            raise RuntimeError('Production baseline changed')
        candidate = client.request('run.googleapis.com', '/v2/' + receipt['candidate_revision'])
        previous = client.request('run.googleapis.com', '/v2/' + receipt['previous_revision'])
        if candidate['containers'][0]['image'] != receipt['image'] or candidate['containers'][0]['env'] != previous['containers'][0]['env']:
            raise RuntimeError('Image or runtime environment differs')
        try:
            route(client, receipt['candidate_revision'])
            receipt['hosting_checks'] = checks('https://schoolclassscorecheck.web.app')
            receipt['real_library_hosting_checks'] = verify('https://schoolclassscorecheck.web.app')
            receipt['activated'] = True
            path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
        except Exception:
            route(client, receipt['previous_revision'])
            raise
        print('Approved authentication correction is active; existing data protection checks passed.', flush=True)


if __name__ == '__main__':
    main()
