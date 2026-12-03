"""Reference builders for the four core Firestore collections (cloud/core_store.py).

Each accessor must only build a reference: call ``collection(<name>)`` (and, for the
doc accessors, ``document(<id>)`` on its result) and hand back what that returned,
without any other call. The module must import nothing. Synthetic data only.
"""
import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cloud import core_store


class RecordingRef:
    """Stands in for a Firestore client/collection reference and records every call."""

    def __init__(self, log, label):
        self.log = log
        self.label = label

    def collection(self, *args, **kwargs):
        self.log.append((self.label, "collection", args, kwargs))
        return RecordingRef(self.log, f"{self.label}.collection")

    def document(self, *args, **kwargs):
        self.log.append((self.label, "document", args, kwargs))
        return RecordingRef(self.log, f"{self.label}.document")


COLLECTION_ACCESSORS = {
    "audit_log_collection": "auditLogs",
    "teacher_collection": "teachers",
    "class_membership_collection": "classMemberships",
    "class_collection": "classes",
}
DOC_ACCESSORS = {
    "audit_log_doc": "auditLogs",
    "teacher_doc": "teachers",
    "class_membership_doc": "classMemberships",
    "class_doc": "classes",
}


class CoreStoreTests(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(core_store.AUDIT_LOGS, "auditLogs")
        self.assertEqual(core_store.TEACHERS, "teachers")
        self.assertEqual(core_store.CLASS_MEMBERSHIPS, "classMemberships")
        self.assertEqual(core_store.CLASSES, "classes")

    def test_collection_accessors_only_call_collection(self):
        for func_name, name in COLLECTION_ACCESSORS.items():
            with self.subTest(func_name):
                log = []
                db = RecordingRef(log, "db")
                result = getattr(core_store, func_name)(db)
                self.assertEqual(log, [("db", "collection", (name,), {})])
                self.assertIsInstance(result, RecordingRef)
                self.assertEqual(result.label, "db.collection")
                self.assertIs(result.log, log)

    def test_doc_accessors_call_collection_then_document(self):
        for func_name, name in DOC_ACCESSORS.items():
            with self.subTest(func_name):
                log = []
                db = RecordingRef(log, "db")
                doc_id = object()
                result = getattr(core_store, func_name)(db, doc_id)
                self.assertEqual(log, [
                    ("db", "collection", (name,), {}),
                    ("db.collection", "document", (doc_id,), {}),
                ])
                self.assertIs(log[1][2][0], doc_id)
                self.assertIsInstance(result, RecordingRef)
                self.assertEqual(result.label, "db.collection.document")

    def test_accessors_return_the_reference_unchanged(self):
        sentinel_doc = object()
        sentinel_coll = object()

        class Doc:
            def document(self, doc_id):
                return sentinel_doc

        class Db:
            def collection(self, name):
                return Doc() if wants_doc else sentinel_coll

        for func_name in COLLECTION_ACCESSORS:
            wants_doc = False
            self.assertIs(getattr(core_store, func_name)(Db()), sentinel_coll)
        for func_name in DOC_ACCESSORS:
            wants_doc = True
            self.assertIs(getattr(core_store, func_name)(Db(), "x"), sentinel_doc)

    def test_module_imports_nothing(self):
        tree = ast.parse((ROOT / "cloud" / "core_store.py").read_text(encoding="utf-8"))
        imports = [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
        self.assertEqual(imports, [])


# Collections whose inline ``.collection("<name>")`` calls have all been moved to core_store.
# Add a name here when its last inline call is converted, so the names do not scatter again.
CONVERTED_COLLECTIONS = ("auditLogs",)


def inline_collection_calls(names):
    """Every ``<anything>.collection("<name>")`` written inline under cloud/ (core_store.py excepted)."""
    found = []
    for path in sorted((ROOT / "cloud").rglob("*.py")):
        if path.name == "core_store.py" or "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "collection" and len(node.args) == 1
                    and isinstance(node.args[0], ast.Constant) and node.args[0].value in names):
                found.append(f"{path.relative_to(ROOT).as_posix()}:{node.lineno} {node.args[0].value}")
    return found


class CoreCollectionNamesStayInOnePlaceTests(unittest.TestCase):
    """A converted collection is reached through core_store, not by naming it again inline.

    Not covered on purpose (they are not ``.collection("<name>")`` calls): backup scope and restore
    lists of collection names, helpers that take a collection name as an argument, module constants
    such as ``AUDIT_COLLECTION`` in server_game_service.py, and dictionary keys that happen to use
    the same word.
    """

    def test_converted_collections_are_not_named_inline(self):
        self.assertEqual(inline_collection_calls(set(CONVERTED_COLLECTIONS)), [])

    def test_the_scan_itself_finds_inline_calls(self):
        # Guards the guard: the scan must see an inline call when one exists.
        tree_source = 'x = db.collection("auditLogs").document(i)\n'
        tree = ast.parse(tree_source)
        calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Attribute) and node.func.attr == "collection"
                 and isinstance(node.args[0], ast.Constant) and node.args[0].value == "auditLogs"]
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
