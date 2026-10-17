"""Shared Firestore-backed Rate Limiter for Cloud Run stateless instances.

Ensures rate limits for PIN / join-code entry persist across server restarts
and are shared among multiple Cloud Run container instances.
"""
import hashlib
import threading
import time

from google.cloud.firestore import transactional
from .identity import IdentityError

_MEM_LOCK = threading.Lock()
_MEM_CACHE = {}


def _rate_doc_id(key):
    return hashlib.sha256(str(key).strip().encode("utf-8")).hexdigest()[:32]


def check_rate_limit(db, key, window_seconds=300, max_attempts=5, error_message=None):
    if not key:
        return
    now = time.time()
    doc_id = _rate_doc_id(key)

    # 1. Fast in-memory check
    with _MEM_LOCK:
        cached = [t for t in _MEM_CACHE.get(doc_id, []) if now - t < window_seconds]
        if len(cached) >= max_attempts:
            msg = error_message or "시도 횟수를 초과했습니다. 잠시 후 다시 시도해 주세요."
            raise IdentityError(msg, 429, "TOO_MANY_ATTEMPTS")

    # 2. Shared Firestore document check
    if db:
        try:
            doc = db.collection("rateLimits").document(doc_id).get()
            if doc.exists:
                data = doc.to_dict() or {}
                attempts = [t for t in data.get("attempts", []) if isinstance(t, (int, float)) and now - t < window_seconds]
                with _MEM_LOCK:
                    _MEM_CACHE[doc_id] = attempts
                if len(attempts) >= max_attempts:
                    msg = error_message or "시도 횟수를 초과했습니다. 잠시 후 다시 시도해 주세요."
                    raise IdentityError(msg, 429, "TOO_MANY_ATTEMPTS")
        except IdentityError:
            raise
        except Exception:
            pass


def record_failed_attempt(db, key, window_seconds=300, max_attempts=5):
    if not key:
        return False
    now = time.time()
    doc_id = _rate_doc_id(key)

    with _MEM_LOCK:
        cached = [t for t in _MEM_CACHE.get(doc_id, []) if now - t < window_seconds]
        cached.append(now)
        _MEM_CACHE[doc_id] = cached

    if db:
        try:
            doc_ref = db.collection("rateLimits").document(doc_id)

            @transactional
            def _txn_record(transaction):
                snap = doc_ref.get(transaction=transaction)
                attempts = []
                if snap.exists:
                    data = snap.to_dict() or {}
                    attempts = [t for t in data.get("attempts", []) if isinstance(t, (int, float)) and now - t < window_seconds]
                attempts.append(now)
                transaction.set(doc_ref, {
                    "key_hash": doc_id,
                    "key_repr": str(key)[:100],
                    "attempts": attempts,
                    "count": len(attempts),
                    "updated_at": now,
                    "expires_at": now + window_seconds,
                })
                return len(attempts) >= max_attempts

            transaction = db.transaction()
            return _txn_record(transaction)
        except Exception:
            pass

    return len(cached) >= max_attempts


def clear_failed_attempts(db, key):
    if not key:
        return
    doc_id = _rate_doc_id(key)
    with _MEM_LOCK:
        _MEM_CACHE.pop(doc_id, None)
    if db:
        try:
            db.collection("rateLimits").document(doc_id).delete()
        except Exception:
            pass


def reset_all_rate_limits():
    with _MEM_LOCK:
        _MEM_CACHE.clear()
