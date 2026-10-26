"""A10 rate-limit privacy regression (offline, synthetic only).

The shared ``rateLimits`` ledger is a privacy surface: the key handed to the
limiter can contain an IP address, a class id, a join code or a paper-card
token. ``cloud/rate_limiter.py`` must persist only the SHA-256 digest, never the
raw value, and must keep the record only for the active window.

These tests use a tiny in-memory stand-in for Firestore and replace the
``google.cloud.firestore.transactional`` decorator so no emulator, project or
network is involved.
"""
import copy
import hashlib
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from cloud.identity import IdentityError
from cloud import rate_limiter


class _Snap:
    def __init__(self, data):
        self._data = copy.deepcopy(data)
        self.exists = data is not None

    def to_dict(self):
        return copy.deepcopy(self._data)


class _Ref:
    def __init__(self, store, doc_id):
        self._store = store
        self.id = doc_id

    def get(self, transaction=None):
        return _Snap(self._store.get(self.id))

    def set(self, data):
        self._store[self.id] = copy.deepcopy(data)

    def delete(self):
        self._store.pop(self.id, None)


class _Collection:
    def __init__(self, store):
        self._store = store

    def document(self, doc_id):
        return _Ref(self._store, doc_id)

    def stream(self):
        return [_Ref(self._store, doc_id) for doc_id in list(self._store)]


class _Transaction:
    def __init__(self, store):
        self._store = store

    def set(self, ref, data):
        ref.set(data)


class _FakeDB:
    def __init__(self):
        self.store = {}

    def collection(self, name):
        # Only the shared ledger is used by the limiter.
        return _Collection(self.store)

    def transaction(self):
        return _Transaction(self.store)


class RateLimitPrivacyTests(unittest.TestCase):
    def setUp(self):
        rate_limiter.reset_all_rate_limits()
        self.db = _FakeDB()
        self.raw = "203.0.113.9|class_1|paper-token-abc"
        self.digest = hashlib.sha256(self.raw.strip().encode("utf-8")).hexdigest()[:32]

    def tearDown(self):
        rate_limiter.reset_all_rate_limits()

    def _record(self, key=None, **kwargs):
        with patch.object(rate_limiter, "transactional", lambda fn: fn):
            return rate_limiter.record_failed_attempt(
                self.db, self.raw if key is None else key, **kwargs)

    def test_only_the_digest_is_persisted(self):
        self._record(window_seconds=300, max_attempts=5)
        self._record(window_seconds=300, max_attempts=5)

        self.assertEqual(list(self.db.store), [self.digest])
        stored = self.db.store[self.digest]
        blob = repr(stored)

        # No raw request context, no legacy plaintext field.
        self.assertNotIn("203.0.113.9", blob)
        self.assertNotIn("paper-token-abc", blob)
        self.assertNotIn("class_1", blob)
        self.assertNotIn("key_repr", stored)
        self.assertNotIn("key", stored)
        self.assertEqual(stored["key_hash"], self.digest)
        self.assertEqual(len(stored["key_hash"]), 32)
        self.assertEqual(stored["count"], 2)
        self.assertEqual(len(stored["attempts"]), 2)

    def test_ttl_field_is_a_timezone_aware_timestamp_inside_the_window(self):
        before = datetime.now(timezone.utc)
        self._record(window_seconds=120, max_attempts=5)
        stored = self.db.store[self.digest]
        delete_after = stored["delete_after"]
        self.assertIsInstance(delete_after, datetime)
        self.assertIsNotNone(delete_after.tzinfo)
        self.assertGreaterEqual(delete_after, before)
        self.assertGreater(stored["expires_at"], delete_after.timestamp() - 300)
        self.assertLessEqual(stored["expires_at"], delete_after.timestamp() + 300)

    def test_limit_blocks_only_the_same_key(self):
        for _ in range(5):
            self._record(window_seconds=300, max_attempts=5)
        with patch.object(rate_limiter, "transactional", lambda fn: fn):
            with self.assertRaises(IdentityError) as ctx:
                rate_limiter.check_rate_limit(self.db, self.raw, window_seconds=300, max_attempts=5)
            self.assertEqual(ctx.exception.status, 429)
            self.assertEqual(ctx.exception.code, "TOO_MANY_ATTEMPTS")
            # A different caller is unaffected.
            rate_limiter.check_rate_limit(self.db, "198.51.100.7|other", window_seconds=300, max_attempts=5)

    def test_clear_removes_the_digest_record(self):
        self._record()
        self.assertEqual(list(self.db.store), [self.digest])
        rate_limiter.clear_failed_attempts(self.db, self.raw)
        self.assertEqual(self.db.store, {})
        # The raw key is never used as a document id.
        self.assertNotIn(self.raw, self.db.store)

    def test_missing_key_is_ignored(self):
        self.assertFalse(self._record(key=""))
        self.assertEqual(self.db.store, {})


if __name__ == "__main__":
    unittest.main()
