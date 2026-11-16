"""Runs INSIDE the scanner image (see tests/run_game_scan_container.sh).

Builds synthetic packages in memory and runs cloud.game_scanning.scan_package
with the real ClamAV, YARA-X, GuardDog and retire.js. Nothing malicious is used:
the EICAR antivirus test string is assembled at run time, the miner sample is a
harmless keyword in a comment, and the vulnerable-library sample is a file that
only carries the file name and version line retire.js looks for.
"""
import io
import json
import os
import sys
import tempfile
import zipfile
from types import SimpleNamespace

sys.path.insert(0, "/app")
from cloud import game_scanning  # noqa: E402

CLOUD = SimpleNamespace(mode="cloud")
EICAR = "X5O!P%@AP[4\\PZX54(P^)7CC)7}$" + "EICAR-STANDARD-" + "ANTIVIRUS-TEST-FILE!$H+H*"


def package(extra=None):
    manifest = {"schema_version": "1.0", "id": "container-check", "name": "합성 검사 게임",
                "version": "1.0.0", "runtime": {"type": "static", "entry_file": "index.html"}}
    files = {"manifest.json": json.dumps(manifest, ensure_ascii=False),
             "index.html": "<!doctype html><title>t</title><h1>clean</h1><script src='game.js'></script>",
             "game.js": "let score = 0; function add(n) { score += n; return score; }"}
    files.update(extra or {})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def status(report, tool):
    return (report["tools"].get(tool) or {}).get("status")


CASES = [
    # name, stage, zip bytes, expected verdict, {tool: expected status}
    ("clean game", "review", package(), "clean",
     {"clamav": "clean", "yara_x": "clean", "guarddog": None, "retire": "clean"}),
    ("EICAR (upload)", "upload", package({"eicar.txt": EICAR}), "blocked", {"clamav": "malicious"}),
    ("EICAR (review)", "review", package({"eicar.txt": EICAR}), "blocked", {"clamav": "malicious"}),
    ("miner keyword in JS", "upload",
     package({"js/m.js": "// synthetic sample: CoinHive.Anonymous is only a keyword here\n"}), "blocked",
     {"clamav": "clean", "yara_x": "blocked"}),
    ("vulnerable library name+version", "review",
     package({"lib/handlebars-3.0.0.js": "/* synthetic file */\nHandlebars.VERSION = \"3.0.0\";\n"}), "blocked",
     {"clamav": "clean", "yara_x": "clean", "retire": "vulnerable"}),
    ("medium-only library passes with a warning", "review",
     package({"lib/jquery-1.8.3.min.js": "/*! jQuery v1.8.3 | synthetic */\nwindow.jQuery = 1;\n"}), "clean",
     {"retire": "warn"}),
]


def run_case(name, stage, data, verdict, tools):
    report = game_scanning.scan_package(data, stage=stage, settings=CLOUD)
    problems = []
    if report["verdict"] != verdict:
        problems.append(f"verdict {report['verdict']} != {verdict}")
    for tool, expected in tools.items():
        if expected is not None and status(report, tool) != expected:
            problems.append(f"{tool} {status(report, tool)} != {expected}")
    if stage == "review" and verdict == "clean":
        for tool in ("clamav", "yara_x", "guarddog", "retire"):
            if status(report, tool) not in ("clean", "warn"):
                problems.append(f"{tool} not ran ({status(report, tool)})")
    json.dumps(report)
    return report, problems


def main():
    failures = 0
    print("%-42s %-7s %-12s %s" % ("case", "stage", "verdict", "tool statuses"))
    for name, stage, data, verdict, tools in CASES:
        report, problems = run_case(name, stage, data, verdict, tools)
        shown = ",".join(f"{t}={v['status']}" for t, v in report["tools"].items())
        print("%-42s %-7s %-12s %s  [%s]" % (name, stage, report["verdict"], shown,
                                              "PASS" if not problems else "FAIL: " + "; ".join(problems)))
        failures += bool(problems)
    # A clean review report documents every tool's version for the record.
    versions = game_scanning.scan_package(package(), stage="review", settings=CLOUD)["tools"]
    print("versions:", json.dumps({k: v.get("version") for k, v in versions.items()}),
          "| clamav db:", versions["clamav"].get("db_updated_at"),
          "| retire repo:", versions["retire"].get("repo_updated_at"),
          "| guarddog sandbox:", versions["guarddog"].get("sandbox"),
          "| yara rules:", (versions["yara_x"].get("rules_sha256") or "")[:12])
    # Fail closed: an empty ClamAV database must be "unavailable", never clean.
    with tempfile.TemporaryDirectory() as empty:
        old = os.environ.get("THINKGROW_CLAMAV_DATABASE")
        os.environ["THINKGROW_CLAMAV_DATABASE"] = empty
        try:
            report = game_scanning.scan_package(package(), stage="upload", settings=CLOUD)
        finally:
            os.environ["THINKGROW_CLAMAV_DATABASE"] = old
    ok = report["verdict"] == "unavailable" and status(report, "clamav") == "unavailable"
    print("%-42s %-7s %-12s [%s]" % ("empty ClamAV database", "upload", report["verdict"],
                                     "PASS" if ok else "FAIL"))
    failures += not ok
    # THINKGROW_GAME_SCAN_MODE=off must not switch scanning off in cloud mode.
    os.environ["THINKGROW_GAME_SCAN_MODE"] = "off"
    report = game_scanning.scan_package(package({"eicar.txt": EICAR}), stage="upload", settings=CLOUD)
    ok = report["mode"] == "enforce" and report["verdict"] == "blocked"
    print("%-42s %-7s %-12s [%s]" % ("cloud ignores SCAN_MODE=off", "upload", report["verdict"],
                                     "PASS" if ok else "FAIL"))
    failures += not ok
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
