"""Run the complete isolated Python regression and record exact skipped IDs.

Local integration/TLS tests use synthetic SQLite fixtures. Firebase-dependent
cases are intentionally recorded here and must be covered by the separate owned
demo emulator runner; an environment skip is never counted as a passing test.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.firebase_local import development_environment


class Progress(unittest.TextTestResult):
    def addError(self, test, error):
        super().addError(test, error)
        self.stream.writeln(self.errors[-1][1])

    def addFailure(self, test, error):
        super().addFailure(test, error)
        self.stream.writeln(self.failures[-1][1])

    def stopTest(self, test):
        super().stopTest(test)
        if self.testsRun % 50 == 0:
            self.stream.writeln(f"Stage2 Python: {self.testsRun} completed, errors={len(self.errors)}, failures={len(self.failures)}, skips={len(self.skipped)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pattern', action='append', help='Optional targeted rerun filename pattern; repeatable')
    args = parser.parse_args()
    environment = development_environment()
    for key in ("FIREBASE_AUTH_EMULATOR_HOST", "FIRESTORE_EMULATOR_HOST", "FIREBASE_STORAGE_EMULATOR_HOST",
                "STORAGE_EMULATOR_HOST", "GOOGLE_APPLICATION_CREDENTIALS", "FIREBASE_TOKEN", "ESSAY_DB_PATH"):
        os.environ.pop(key, None)
    os.environ.update(environment)
    for key in ("FIREBASE_AUTH_EMULATOR_HOST", "FIRESTORE_EMULATOR_HOST", "FIREBASE_STORAGE_EMULATOR_HOST",
                "STORAGE_EMULATOR_HOST", "GOOGLE_APPLICATION_CREDENTIALS", "FIREBASE_TOKEN", "ESSAY_DB_PATH"):
        os.environ.pop(key, None)
    os.environ.update(RUN_CLASSROOM_TLS_INTEGRATION="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    dependencies = ROOT / "tmp/stage2-deps"
    if dependencies.is_dir():
        sys.path.insert(0, str(dependencies))
    started = time.monotonic()
    patterns = args.pattern or ["test_*.py"]
    suites = []
    for pattern in patterns:
        selected = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern=pattern)
        if selected.countTestCases() == 0:
            parser.error(f'No tests matched pattern: {pattern}')
        suites.append(selected)
    suite = unittest.TestSuite(suites)
    result = unittest.TextTestRunner(verbosity=0, resultclass=Progress).run(suite)
    report = {"captured_at_utc": datetime.now(timezone.utc).isoformat(), "production_access": False,
              "kind": ("targeted isolated Python regression" if args.pattern else
                       "complete isolated Python regression; Firebase integration is a separate run"),
              "patterns": patterns,
              "run": result.testsRun, "passed": result.testsRun - len(result.skipped) - len(result.failures) - len(result.errors),
              "failures": [test.id() for test, _ in result.failures], "errors": [test.id() for test, _ in result.errors],
              "failure_details": [{"test": test.id(), "traceback": trace} for test, trace in result.failures + result.errors],
              "skipped": [{"test": test.id(), "reason": reason} for test, reason in result.skipped],
              "elapsed_seconds": round(time.monotonic() - started, 2), "successful": result.wasSuccessful()}
    folder = ROOT / "tests/device-results"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = folder / f"online-stage2-python-{stamp}.json"
    with target.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(json.dumps({"report": str(target), "run": result.testsRun, "skipped": len(result.skipped), "successful": result.wasSuccessful()}, ensure_ascii=True))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
