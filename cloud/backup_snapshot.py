"""Fail-closed Firestore source reader using one provider-issued read time.

RunQuery and BatchGetDocuments both accept a read_time within the past hour.
No transaction lifetime or live-read fallback is involved. Test doubles must
explicitly supply backup_snapshot(epoch); merely lacking SDK internals is not
permission to read live data.
"""
from datetime import datetime, timedelta, timezone

from .identity import IdentityError

MODE = "firestore_read_time"


def epoch_string(value):
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise IdentityError("제공자 읽기 시점을 확인할 수 없습니다.", 503, "BACKUP_SNAPSHOT_UNAVAILABLE")
    # DatetimeWithNanoseconds.isoformat() loses the sub-microsecond component.
    return value.rfc3339() if hasattr(value, "rfc3339") else value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class SnapshotReader:
    def __init__(self, db, epoch):
        try:
            from google.api_core.datetime_helpers import DatetimeWithNanoseconds
            self.read_time = DatetimeWithNanoseconds.from_rfc3339(epoch.replace("+00:00", "Z"))
        except ImportError:
            self.read_time = datetime.fromisoformat(epoch.replace("Z", "+00:00"))
        except (TypeError, ValueError) as error:
            raise IdentityError("백업 읽기 시점이 올바르지 않습니다.", 503, "BACKUP_STATE_INVALID") from error
        self.db = db
        self.epoch = epoch
        self.check_age()
        # Only explicit in-memory adapters may use this protocol.
        self.adapter = None
        if not type(db).__module__.startswith("google.cloud.firestore"):
            factory = getattr(db, "backup_snapshot", None)
            if factory is None:
                raise IdentityError("고정 시점 읽기를 지원하지 않습니다.", 503, "BACKUP_SNAPSHOT_UNAVAILABLE")
            self.adapter = factory(epoch)

    def check_age(self):
        now = datetime.now(timezone.utc)
        if self.read_time.tzinfo is None or self.read_time > now or now - self.read_time >= timedelta(hours=1):
            raise IdentityError("백업 고정 시점이 만료되었습니다. 새 백업을 시작해 주세요.", 409,
                                "BACKUP_SNAPSHOT_EXPIRED")

    def query(self, collection, field, op, values):
        self.check_age()
        if self.adapter is not None:
            return list(self.adapter.collection(collection).where(field, op, values).stream())
        try:
            from google.cloud.firestore_v1.base_query import _query_response_to_snapshot
            query = self.db.collection(collection).where(field, op, values)
            parent, prefix = query._parent._parent_info()
            responses = self.db._firestore_api.run_query(
                request={"parent": parent, "structured_query": query._to_protobuf(), "read_time": self.read_time},
                metadata=self.db._rpc_metadata, timeout=30)
            return [snap for response in responses
                    if (snap := _query_response_to_snapshot(response, query._parent, prefix)) is not None]
        except Exception as error:
            raise IdentityError("고정 시점 쿼리를 읽을 수 없습니다.", 503, "BACKUP_SNAPSHOT_READ_FAILED") from error

    def get_all(self, collection, ids):
        self.check_age()
        if self.adapter is not None:
            return list(self.adapter.get_all([self.adapter.collection(collection).document(i) for i in ids]))
        try:
            from google.cloud.firestore_v1.base_client import _parse_batch_get
            refs = [self.db.collection(collection).document(i) for i in ids]
            reference_map = {ref._document_path: ref for ref in refs}
            responses = self.db._firestore_api.batch_get_documents(
                request={"database": self.db._database_string, "documents": list(reference_map),
                         "read_time": self.read_time}, metadata=self.db._rpc_metadata, timeout=30)
            return [_parse_batch_get(response, reference_map, self.db) for response in responses]
        except Exception as error:
            raise IdentityError("고정 시점 문서를 읽을 수 없습니다.", 503, "BACKUP_SNAPSHOT_READ_FAILED") from error
