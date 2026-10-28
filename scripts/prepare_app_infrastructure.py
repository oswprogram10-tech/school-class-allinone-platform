"""Provision the explicitly approved B21/B22 databases and identities. No user records are read."""
import base64
import json
from pathlib import Path
import secrets
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.firebase_deploy import PROJECT, NUMBER, RUNTIME, bind
from scripts.school_signup_release import GcloudClient

GCLOUD = r'C:\Users\oswtv\AppData\Local\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd'
APPS = {'b21': 'b21-school-operations', 'b22': 'b22-transition-support'}
RECEIPT = ROOT / '.mece/runs/B21-B22-RELEASE-20261029/infrastructure.json'


def cli(*args):
    result = subprocess.run([GCLOUD, *args, '--project=' + PROJECT, '--quiet'], capture_output=True, text=True, timeout=300)
    if result.returncode:
        raise RuntimeError(result.stderr)
    return result.stdout


def conditional_database_role(client, email, database):
    path = f'/v1/projects/{PROJECT}'
    policy = client.request('cloudresourcemanager.googleapis.com', path + ':getIamPolicy', 'POST', {'options': {'requestedPolicyVersion': 3}})
    policy['version'] = 3
    member = 'serviceAccount:' + email
    expression = f'resource.name == "projects/{PROJECT}/databases/{database}"'
    for binding in policy.get('bindings', []):
        if member not in binding.get('members', []):
            continue
        if binding['role'] == 'roles/datastore.user' and binding.get('condition', {}).get('expression') == expression:
            return
        raise RuntimeError('Unexpected existing runtime IAM binding; review before proceeding: ' + email)
    policy.setdefault('bindings', []).append({'role': 'roles/datastore.user', 'members': [member],
        'condition': {'title': 'only-' + database, 'expression': expression}})
    client.request('cloudresourcemanager.googleapis.com', path + ':setIamPolicy', 'POST', {'policy': policy})


def secret(client, name, factory, readers):
    path = f'/v1/projects/{PROJECT}/secrets/{name}'
    if client.optional('secretmanager.googleapis.com', path) is None:
        client.request('secretmanager.googleapis.com', f'/v1/projects/{PROJECT}/secrets?secretId={name}', 'POST', {
            'replication': {'userManaged': {'replicas': [{'location': 'us-central1'}]}}})
    versions = client.request('secretmanager.googleapis.com', path + '/versions').get('versions', [])
    enabled = [row for row in versions if row.get('state') == 'ENABLED']
    if not enabled:
        value = factory()
        result = client.request('secretmanager.googleapis.com', path + ':addVersion', 'POST', {
            'payload': {'data': base64.b64encode(value.encode()).decode()}})
        version = result['name'].rsplit('/', 1)[-1]
    else:
        version = max((row['name'].rsplit('/', 1)[-1] for row in enabled), key=int)
    for reader in readers:
        bind(client, 'secretmanager.googleapis.com', path, 'roles/secretmanager.secretAccessor', 'serviceAccount:' + reader, 'GET')
    return version


def rsa_key():
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives import serialization
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()


def main():
    client = GcloudClient()
    operation = client.request('serviceusage.googleapis.com', f'/v1/projects/{NUMBER}/services/cloudbilling.googleapis.com:enable', 'POST', {})
    if not operation.get('done'):
        client.wait('serviceusage.googleapis.com', operation['name'])
    project = client.request('cloudresourcemanager.googleapis.com', f'/v1/projects/{PROJECT}')
    if str(project.get('projectNumber')) != NUMBER or project.get('lifecycleState') != 'ACTIVE':
        raise RuntimeError('Unexpected project identity')
    billing = client.request('cloudbilling.googleapis.com', f'/v1/projects/{PROJECT}/billingInfo')
    if not billing.get('billingEnabled'):
        raise RuntimeError('Billing is not enabled for the approved project')
    receipt = {'project': PROJECT, 'database_location': 'asia-northeast3', 'apps': {}, 'secret_versions': {}}
    for short, database in APPS.items():
        account_id = short + '-app-runtime'
        email = f'{account_id}@{PROJECT}.iam.gserviceaccount.com'
        iam_path = f'/v1/projects/{PROJECT}/serviceAccounts/{email}'
        if client.optional('iam.googleapis.com', iam_path) is None:
            client.request('iam.googleapis.com', f'/v1/projects/{PROJECT}/serviceAccounts', 'POST', {
                'accountId': account_id, 'serviceAccount': {'displayName': database + ' runtime'}})
        db_path = f'/v1/projects/{PROJECT}/databases/{database}'
        current = client.optional('firestore.googleapis.com', db_path)
        if current is None:
            cli('firestore', 'databases', 'create', '--database=' + database, '--location=asia-northeast3', '--type=firestore-native', '--delete-protection')
            current = client.request('firestore.googleapis.com', db_path)
        if current.get('locationId') != 'asia-northeast3' or current.get('type') != 'FIRESTORE_NATIVE':
            raise RuntimeError('Unexpected database type or region')
        if current.get('deleteProtectionState') != 'DELETE_PROTECTION_ENABLED':
            raise RuntimeError('Database deletion protection is not enabled')
        conditional_database_role(client, email, database)
        schedules = json.loads(cli('firestore', 'backups', 'schedules', 'list', '--database=' + database, '--format=json'))
        if not any(row.get('dailyRecurrence') is not None for row in schedules):
            cli('firestore', 'backups', 'schedules', 'create', '--database=' + database, '--retention=7d', '--recurrence=daily')
        receipt['apps'][short] = {'database': database, 'service_account': email, 'deletion_protection': True, 'daily_backup_retention': '7d'}
        print(short + ': isolated Seoul database and runtime identity ready', flush=True)
    for short in APPS:
        name = 'thinkgrow-' + short + '-client-secret'
        email = receipt['apps'][short]['service_account']
        receipt['secret_versions'][name] = secret(client, name, lambda: secrets.token_urlsafe(48), [RUNTIME, email])
    receipt['secret_versions']['thinkgrow-oidc-signing-key'] = secret(client, 'thinkgrow-oidc-signing-key', rsa_key, [RUNTIME])
    RECEIPT.parent.mkdir(parents=True, exist_ok=True)
    RECEIPT.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    print('Infrastructure metadata saved; no secret values were written or printed.', flush=True)


if __name__ == '__main__':
    main()
