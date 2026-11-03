"""Firestore-backed curriculum releases and standards service for phase 3."""
import hashlib
import json
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit

from .identity import IdentityError


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def _text(value, label, limit, required=True):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value.strip()


def _iso(value):
    return value.isoformat() if isinstance(value, datetime) else value


class CurriculumDataService:
    """Manage teacher-reviewed curriculum packages and standards in Firestore."""

    def __init__(self, identity_service):
        self.identity = identity_service
        self.db = identity_service.db
        self._import_locks = [threading.Lock() for _ in range(32)]

    def _teacher(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        teacher_id = actor["id"]
        profile = self.db.collection("teachers").document(teacher_id).get()
        if not profile.exists or (profile.to_dict() or {}).get("active") is not True:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return teacher_id

    def curriculum_package(self, package):
        if not isinstance(package, dict) or set(package) != {'format', 'release', 'standards'} or package.get('format') != 'think-grow-curriculum/v1':
            raise IdentityError('교육과정 파일 형식과 항목을 확인해 주세요.', 400, 'INVALID_REQUEST')
        release = package.get('release')
        base_keys = {'title', 'edition', 'source_title', 'source_url', 'source_file_sha256', 'license_name', 'license_url', 'review_note'}
        allowed_extra = {'review_status', 'license_status', 'errata_status'}
        if not isinstance(release, dict):
            raise IdentityError('출처·개정 버전·이용 조건·검수 기록을 모두 입력해 주세요.', 400, 'INVALID_REQUEST')
        provided_keys = set(release.keys())
        if not base_keys.issubset(provided_keys) or not provided_keys.issubset(base_keys | allowed_extra):
            raise IdentityError('출처·개정 버전·이용 조건·검수 기록을 모두 입력해 주세요.', 400, 'INVALID_REQUEST')

        clean = {k: _text(release.get(k), k, 2000 if k == 'review_note' else 1000) for k in sorted(base_keys)}
        for key in ['source_url', 'license_url']:
            try:
                parsed = urlsplit(clean[key])
                valid = parsed.scheme == 'https' and bool(parsed.hostname) and not parsed.username and not parsed.password and not parsed.fragment
                parsed.port
            except ValueError:
                valid = False
            if not valid:
                raise IdentityError('출처와 이용 조건은 비밀정보 없는 HTTPS 주소로 입력해 주세요.', 400, 'INVALID_REQUEST')

        if not re.fullmatch(r'[0-9a-fA-F]{64}', clean['source_file_sha256']):
            raise IdentityError('검수한 원본 파일의 SHA-256을 입력해 주세요.', 400, 'INVALID_REQUEST')
        clean['source_file_sha256'] = clean['source_file_sha256'].lower()

        # Extra metadata status fields with defaults. The app cannot authenticate
        # an official designation from a client-supplied file, so any official
        # claim is stored as ordinary teacher-reviewed material instead.
        review_status = release.get('review_status', 'reviewed')
        if review_status == 'official_approved':
            review_status = 'reviewed'
        if review_status not in {'reviewed', 'unverified'}:
            review_status = 'reviewed'
        clean['review_status'] = review_status
        clean['license_status'] = release.get('license_status', 'unverified')
        if clean['license_status'] not in {'verified', 'unverified', 'custom'}:
            clean['license_status'] = 'unverified'
        clean['errata_status'] = release.get('errata_status', 'pending_check')
        if clean['errata_status'] not in {'errata_checked', 'pending_check', 'not_applicable'}:
            clean['errata_status'] = 'pending_check'

        standards = package.get('standards')
        if not isinstance(standards, list) or not 1 <= len(standards) <= 500:
            raise IdentityError('교육과정 파일은 1~500개 기준을 포함해야 합니다.', 400, 'INVALID_REQUEST')
        normalized = []
        codes = set()
        for item in standards:
            required = {'code', 'body', 'subject', 'grade_band', 'content_area', 'source_location'}
            if not isinstance(item, dict) or set(item) != required:
                raise IdentityError('성취기준 항목과 원문 위치를 확인해 주세요.', 400, 'INVALID_REQUEST')
            row = {k: _text(item[k], k, 4000 if k == 'body' else 200) for k in sorted(required)}
            if row['code'] in codes:
                raise IdentityError('같은 개정판 안에서 성취기준 코드가 중복되었습니다.', 400, 'INVALID_REQUEST')
            codes.add(row['code'])
            normalized.append(row)

        result = {'format': package['format'], 'release': clean, 'standards': sorted(normalized, key=lambda r: r['code'])}
        if len(canonical(result).encode('utf-8')) > 180000:
            raise IdentityError('교육과정 파일은 180KB 이내로 나누어 주세요.', 413, 'REQUEST_TOO_LARGE')
        return result

    def curriculum_preview(self, actor, payload):
        teacher_id = self._teacher(actor)
        if not isinstance(payload, dict):
            raise IdentityError('요청 형식을 확인해 주세요.', 400, 'INVALID_REQUEST')
        package = self.curriculum_package(payload.get('package'))
        preview_hash = hashlib.sha256((teacher_id + canonical(package)).encode('utf-8')).hexdigest()
        return {
            'package': package,
            'count': len(package['standards']),
            'preview_hash': preview_hash,
            'notice': '출처·최신 개정·원문 일치·이용 조건을 교사가 확인한 후 저장하세요. 앱이 공식 자료 여부를 자동 인증하지 않습니다.'
        }

    def curriculum_import(self, actor, payload):
        # Collapse identical simultaneous requests in this process. Fixed stripes
        # bound memory; Firestore's stable ID + transaction still enforce the
        # invariant across processes/revisions. No process lock replaces DB checks.
        fingerprint = hashlib.sha256(canonical([actor.get('id'), payload]).encode('utf-8')).digest()
        with self._import_locks[fingerprint[0] % len(self._import_locks)]:
            return self._curriculum_import(actor, payload)

    def _curriculum_import(self, actor, payload):
        teacher_id = self._teacher(actor)
        if not isinstance(payload, dict):
            raise IdentityError('요청 형식을 확인해 주세요.', 400, 'INVALID_REQUEST')
        preview = self.curriculum_preview(actor, payload)
        if payload.get('reviewed') is not True or payload.get('preview_hash') != preview['preview_hash']:
            raise IdentityError('현재 파일의 원문과 이용 조건을 미리보기에서 확인해 주세요.', 409, 'CURRICULUM_PREVIEW_MISMATCH')
        package = preview['package']
        digest = hashlib.sha256(canonical(package).encode('utf-8')).hexdigest()

        existing = None
        for doc in self.db.collection('curriculumReleases').where('owner_id', '==', teacher_id).where('content_hash', '==', digest).limit(1).stream():
            existing = doc
            break
        if existing:
            return {'id': existing.id, 'created': False, 'count': len(package['standards'])}

        # Stable identity serializes concurrent imports of the same teacher/package.
        # Keep the legacy 32-hex ID shape; older randomly assigned releases above
        # remain usable and are never rewritten.
        rid = hashlib.sha256(canonical([teacher_id, digest]).encode('utf-8')).hexdigest()[:32]
        now = datetime.now(timezone.utc)
        release_doc = {
            'id': rid,
            'owner_id': teacher_id,
            'content_hash': digest,
            'document': package['release'],
            'reviewed_at': now.isoformat(),
            'archived': False,
            'standards_count': len(package['standards']),
            'created_at': now,
            'updated_at': now,
        }

        standards_docs = []
        for item in package['standards']:
            sid = uuid.uuid4().hex
            standards_docs.append({
                'id': sid,
                'release_id': rid,
                'owner_id': teacher_id,
                'code': item['code'],
                'body': item['body'],
                'subject': item['subject'],
                'grade_band': item['grade_band'],
                'content_area': item['content_area'],
                'source_location': item['source_location'],
                'archived': False,
                'created_at': now,
            })

        audit_id = uuid.uuid4().hex
        audit_doc = {
            'actor_id': teacher_id,
            'action': 'curriculum_import',
            'target_type': 'curriculum',
            'target_id': rid,
            'details': {'count': len(package['standards']), 'content_hash': digest},
            'created_at': now,
        }

        release_ref = self.db.collection('curriculumReleases').document(rid)
        teacher_ref = self.db.collection('teachers').document(teacher_id)
        transaction = self.db.transaction()

        @self.identity._transactional
        def persist(tx):
            profile = teacher_ref.get(transaction=tx)
            saved = release_ref.get(transaction=tx)
            if not profile.exists or (profile.to_dict() or {}).get('active') is not True:
                raise IdentityError('활성 교사 계정을 찾을 수 없습니다.', 403, 'ACCOUNT_INACTIVE')
            if saved.exists:
                data = saved.to_dict() or {}
                if data.get('owner_id') != teacher_id or data.get('content_hash') != digest:
                    raise IdentityError('교육과정 자료 식별 정보를 확인해 주세요.', 409, 'CURRICULUM_CONFLICT')
                return False
            # Firestore removed its 500-write Commit/transaction cap in 2023.
            # Our 180KB/500-standard package fits in one atomic transaction;
            # never split a visible release and its audit trail across commits.
            tx.create(release_ref, release_doc)
            for standard in standards_docs:
                tx.create(self.db.collection('curriculumStandards').document(standard['id']), standard)
            tx.create(self.db.collection('auditLogs').document(audit_id), audit_doc)
            return True

        try:
            created = persist(transaction)
        except IdentityError:
            raise
        except Exception:
            for _ in range(10):
                time.sleep(0.05)
                saved = release_ref.get()
                if saved.exists:
                    data = saved.to_dict() or {}
                    if data.get('owner_id') == teacher_id and data.get('content_hash') == digest:
                        return {'id': rid, 'created': False, 'count': len(package['standards'])}
            raise IdentityError('교육과정 자료를 안전하게 저장하지 못했습니다. 다시 시도해 주세요.', 503, 'STORAGE_UNAVAILABLE') from None

        return {'id': rid, 'created': created, 'count': len(package['standards'])}

    def curriculum_archive(self, actor, payload):
        teacher_id = self._teacher(actor)
        if not isinstance(payload, dict) or type(payload.get('archived')) is not bool:
            raise IdentityError('교육과정 보관 상태를 확인해 주세요.', 400, 'INVALID_REQUEST')
        release_id = payload.get('id')
        if not isinstance(release_id, str) or not re.fullmatch(r'[0-9a-f]{32}', release_id):
            raise IdentityError('교육과정 ID를 확인해 주세요.', 400, 'INVALID_REQUEST')

        rel_ref = self.db.collection('curriculumReleases').document(release_id)
        now = datetime.now(timezone.utc)
        archived_val = payload['archived']

        audit_ref = self.db.collection('auditLogs').document(uuid.uuid4().hex)
        audit_doc = {
            'actor_id': teacher_id,
            'action': 'curriculum_archive',
            'target_type': 'curriculum',
            'target_id': release_id,
            'details': {'archived': archived_val},
            'created_at': now,
        }

        teacher_ref = self.db.collection('teachers').document(teacher_id)
        transaction = self.db.transaction()

        @self.identity._transactional
        def persist(tx):
            profile = teacher_ref.get(transaction=tx)
            release = rel_ref.get(transaction=tx)
            if not profile.exists or (profile.to_dict() or {}).get('active') is not True:
                raise IdentityError('활성 교사 계정을 찾을 수 없습니다.', 403, 'ACCOUNT_INACTIVE')
            if not release.exists or (release.to_dict() or {}).get('owner_id') != teacher_id:
                raise IdentityError('본인이 검수한 자료만 보관할 수 있습니다.', 403, 'CURRICULUM_ACCESS_DENIED')
            standards = list(self.db.collection('curriculumStandards').where(
                'release_id', '==', release_id).stream(transaction=tx))
            if any((standard.to_dict() or {}).get('owner_id') != teacher_id for standard in standards):
                raise IdentityError('교육과정 자료 소유 정보를 확인해 주세요.', 409, 'CURRICULUM_CONFLICT')
            tx.update(rel_ref, {'archived': archived_val, 'updated_at': now})
            for standard in standards:
                tx.update(standard.reference, {'archived': archived_val})
            tx.create(audit_ref, audit_doc)

        try:
            persist(transaction)
        except IdentityError:
            raise
        except Exception:
            raise IdentityError('교육과정 보관 상태를 저장하지 못했습니다. 다시 시도해 주세요.', 503, 'STORAGE_UNAVAILABLE') from None

        return {'archived': archived_val}

    def curriculum_search(self, actor, query='', subject='', grade_band='', release_id='', offset='0', selected=''):
        teacher_id = self._teacher(actor)
        query = _text(query, '검색어', 200, False) if query else ''
        try:
            offset = int(offset)
        except (ValueError, TypeError):
            raise IdentityError('검색 위치를 확인해 주세요.', 400, 'INVALID_REQUEST')
        if offset < 0 or offset > 100000:
            raise IdentityError('검색 위치를 확인해 주세요.', 400, 'INVALID_REQUEST')

        selected_ids = None
        if selected:
            selected_ids = selected.split(',')
            if len(selected_ids) > 20 or any(not re.fullmatch(r'[0-9a-f]{32}', i) for i in selected_ids):
                raise IdentityError('선택한 기준을 확인해 주세요.', 400, 'INVALID_REQUEST')

        subject_filter = _text(subject, 'subject', 200, False) if subject else ''
        grade_band_filter = _text(grade_band, 'grade_band', 200, False) if grade_band else ''
        release_id_filter = _text(release_id, 'release_id', 200, False) if release_id else ''

        releases_map = {}
        releases_list = []
        for snap in self.db.collection('curriculumReleases').where('owner_id', '==', teacher_id).stream():
            r_data = snap.to_dict() or {}
            item = {
                'id': snap.id,
                'document': r_data.get('document', {}),
                'content_hash': r_data.get('content_hash', ''),
                'reviewed_at': _iso(r_data.get('reviewed_at')),
                'archived': int(bool(r_data.get('archived', False))),
            }
            releases_map[snap.id] = (r_data.get('document', {}), bool(r_data.get('archived', False)))
            releases_list.append(item)

        releases_list.sort(key=lambda r: (r.get('reviewed_at') or '', r['id']), reverse=True)

        standards_query = self.db.collection('curriculumStandards').where('owner_id', '==', teacher_id)
        if release_id_filter:
            standards_query = standards_query.where('release_id', '==', release_id_filter)
        if subject_filter:
            standards_query = standards_query.where('subject', '==', subject_filter)
        if grade_band_filter:
            standards_query = standards_query.where('grade_band', '==', grade_band_filter)

        matched_standards = []
        for s_snap in standards_query.stream():
            s_data = s_snap.to_dict() or {}
            sid = s_snap.id
            rid = s_data.get('release_id', '')

            if rid not in releases_map:
                continue

            rel_doc, rel_archived = releases_map[rid]

            if selected_ids is not None:
                if sid not in selected_ids:
                    continue
            else:
                if rel_archived:
                    continue

            code = s_data.get('code', '')
            body = s_data.get('body', '')
            content_area = s_data.get('content_area', '')
            if query and (query not in code and query not in body and query not in content_area):
                continue

            matched_standards.append({
                'id': sid,
                'release_id': rid,
                'code': code,
                'body': body,
                'subject': s_data.get('subject', ''),
                'grade_band': s_data.get('grade_band', ''),
                'content_area': content_area,
                'source_location': s_data.get('source_location', ''),
                'release': rel_doc,
            })

        matched_standards.sort(key=lambda s: (s['code'], s['id']))

        total = len(matched_standards)
        rows = matched_standards[offset:offset + 100]
        next_offset = offset + 100 if offset + 100 < total else None

        return {
            'releases': releases_list,
            'standards': rows,
            'total': total,
            'offset': offset,
            'next_offset': next_offset,
        }
