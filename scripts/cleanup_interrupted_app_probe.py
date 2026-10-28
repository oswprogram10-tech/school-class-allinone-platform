"""Complete only the explicitly approved, interrupted B21/B22 synthetic cleanup."""
import hashlib
import json
from datetime import datetime, timezone
from urllib.parse import quote

from scripts.school_signup_release import GcloudClient
from scripts.live_school_signup_probe import field_values, PROJECT, REGISTRY, ROOT


def main():
    client = GcloudClient()
    sid = 'sch_S_hjW4DijBjfEYWE'
    rid = 'req_FfN62b9yiyntHkZv-eNPKdbL'
    iid = 'inv_29FM66tiUVYk3p3f'
    email = 'thinkgrow-signup-probe-44f8c13019a229912ea9@example.invalid'
    school_name = '합성 운영검증 학교 20261022-B21B22-20261029'
    users = client.request('identitytoolkit.googleapis.com', f'/v1/projects/{PROJECT}/accounts:lookup',
                           'POST', {'email': [email]}).get('users', [])
    if users:
        raise RuntimeError('Auth account unexpectedly remains; exact ownership review required')
    checked = []

    def remove(db, collection, identifier, predicate):
        path = f'/v1/projects/{PROJECT}/databases/{db}/documents/{collection}/{identifier}'
        doc = client.optional('firestore.googleapis.com', path)
        if doc:
            if not predicate(field_values(doc)):
                raise RuntimeError('Synthetic ownership guard failed: ' + collection)
            client.request('firestore.googleapis.com', path + '?currentDocument.updateTime=' + quote(doc['updateTime'], safe=''), 'DELETE')
        if client.optional('firestore.googleapis.com', path):
            raise RuntimeError('Cleanup read-back failed')
        checked.append(db + '/' + collection + '/' + identifier)

    request = client.optional('firestore.googleapis.com', f'/v1/projects/{PROJECT}/databases/{REGISTRY}/documents/teacherJoinRequests/{rid}')
    row = field_values(request) if request else {}
    if request and (row.get('email') != email or row.get('school_id') != sid):
        raise RuntimeError('Unexpected signup ownership')
    if request:
        revision = row.get('approval_revision') or row.get('revision') or 0
        job = 'signup_' + hashlib.sha256(f'{rid}:{revision}'.encode()).hexdigest()[:40]
        remove(REGISTRY, 'schoolSignupRequests', job, lambda r: r.get('join_request_id') == rid)
    remove(REGISTRY, 'teacherJoinRequestEmailIndex', hashlib.sha256(email.encode()).hexdigest(), lambda r: r.get('active_request_id') == rid)
    remove(REGISTRY, 'teacherJoinRequests', rid, lambda r: r.get('email') == email and r.get('school_id') == sid)
    remove('(default)', 'schools', sid, lambda r: r.get('name') == school_name)
    remove(REGISTRY, 'schoolInvites', iid, lambda r: r.get('school_id') == sid and r.get('max_uses') == 1 and r.get('memo') == '합성 운영시험 전용 · 시험 후 철회')
    remove(REGISTRY, 'schools', sid, lambda r: r.get('name') == school_name)
    receipt = {'finished_at': datetime.now(timezone.utc).isoformat(), 'request_id': rid,
        'result': 'failed_before_fix', 'failure': 'B22 callback 401: form-encoded Basic credentials were not decoded',
        'auth_account_absent': True, 'cleanup_verified': True, 'checked_absent': checked,
        'audit_and_idempotency_records_preserved': True, 'credentials_persisted': False}
    (ROOT / 'docs/releases/b21-b22-interrupted-probe-cleanup-2026-10-29.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    print('Interrupted synthetic fixture cleanup verified; audit records preserved.')


if __name__ == '__main__':
    main()
