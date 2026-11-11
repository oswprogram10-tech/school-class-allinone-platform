"""W5 measurement baseline for PR #16-#24: git change counts plus Claude Code session usage.

Usage (from the repository root):
    python -B .mece/cells/STAB-W5-MEASURE-20261112/measure_baseline.py <claude-projects-dir> [out.json]

<claude-projects-dir> is the Claude Code transcript folder for this workspace (for example
%USERPROFILE%/.claude/projects/D--ThinkGrow-Work). Only counts are read from it: API usage
numbers and tool-call names. No message text is copied into the output.

Each PR's session window is (previous PR merge, this PR merge]. Two exceptions: PR #16's work
began before PR #15 (a graph-only refresh) merged, so its window starts at the PR #14 merge and
includes #15; PR #23 and #24 were worked on in parallel, so they share one window. Usage is deduplicated by API message id because a forked
session copies its parent's history into its own transcript.
"""
import collections
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys

PRS = list(range(16, 25))
SHARED_WINDOW = {23: "23+24", 24: "23+24"}
WINDOW_START = {16: 14}  # window opens at this PR's merge instead of the previous PR's
HUBS = ("학생용_프로그램/essay.js", "cloud/learning_extensions.py", "서버/essay_features.py", "서버/essay_service.py")
READ_LIKE = re.compile(r"(^|[;&|]\s*)(cat|sed -n|head|tail|grep|rg|wc|ls|git (show|diff|log))\b")


def git(*args):
    return subprocess.run(["git", "-c", "core.quotepath=false", *args], check=True,
                          capture_output=True).stdout.decode("utf-8")


def merges():
    found = {}
    for line in git("log", "--first-parent", "--merges", "--format=%H %cI %s", "origin/main").splitlines():
        sha, when, subject = line.split(" ", 2)
        m = re.search(r"#(\d+) ", subject + " ")
        if m:
            found[int(m.group(1))] = (sha, dt.datetime.fromisoformat(when))
    return found


def category(path):
    if path.startswith("graphify-out/"):
        return "graph"
    if path.startswith("tests/"):
        return "tests"
    if path.startswith((".mece/", "docs/")) or path.endswith(".md"):
        return "docs"
    return "product"


def git_metrics(sha):
    files = collections.Counter()
    lines = collections.Counter()
    hubs = {}
    for row in git("diff", "--numstat", f"{sha}^1", sha).splitlines():
        added, deleted, path = row.split("\t", 2)
        kind = category(path)
        files[kind] += 1
        if added != "-":
            lines[kind + "_added"] += int(added)
            lines[kind + "_deleted"] += int(deleted)
            if path in HUBS:
                hubs[path] = int(added) + int(deleted)
    return {"files": dict(files), "lines": dict(lines), "hub_lines": hubs}


def session_usage(projects_dir, windows):
    seen = set()
    totals = {name: collections.Counter() for name in windows}
    for path in pathlib.Path(projects_dir).rglob("*.jsonl"):
        for raw in path.open(encoding="utf-8"):
            try:
                entry = json.loads(raw)
            except ValueError:
                continue
            msg = entry.get("message")
            if entry.get("type") != "assistant" or not isinstance(msg, dict) or not entry.get("timestamp"):
                continue
            when = dt.datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00"))
            name = next((n for n, (lo, hi) in windows.items() if lo < when <= hi), None)
            if name is None:
                continue
            c = totals[name]
            usage = msg.get("usage") or {}
            key = msg.get("id")
            if usage and key and key not in seen:
                seen.add(key)
                c["api_calls"] += 1
                c["input_uncached"] += usage.get("input_tokens", 0)
                c["input_cache_write"] += usage.get("cache_creation_input_tokens", 0)
                c["input_cache_read"] += usage.get("cache_read_input_tokens", 0)
                c["output"] += usage.get("output_tokens", 0)
            for block in msg.get("content") or []:
                if not isinstance(block, dict) or block.get("type") != "tool_use":
                    continue
                tool_key = (key, block.get("id"))
                if tool_key in seen:
                    continue
                seen.add(tool_key)
                tool = block.get("name", "")
                c["tool_calls"] += 1
                if tool == "Read":
                    c["read_calls"] += 1
                elif tool in ("Edit", "Write"):
                    c["edit_calls"] += 1
                elif tool in ("Bash", "PowerShell"):
                    c["shell_calls"] += 1
                    if READ_LIKE.search(str((block.get("input") or {}).get("command", ""))):
                        c["shell_read_like"] += 1
                elif tool == "Agent":
                    c["subagents"] += 1
    return {name: dict(c) for name, c in totals.items()}


def main():
    projects_dir = sys.argv[1]
    out = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else None
    m = merges()
    windows = {}
    for n in PRS:
        name = SHARED_WINDOW.get(n, str(n))
        lo = m[WINDOW_START.get(n, n - 1)][1] if name != "23+24" else m[22][1]
        hi = m[n][1] if name != "23+24" else m[24][1]
        windows[name] = (lo, hi)
    usage = session_usage(projects_dir, windows)
    result = {"base": git("rev-parse", "origin/main").strip(), "prs": {}}
    for n in PRS:
        name = SHARED_WINDOW.get(n, str(n))
        result["prs"][str(n)] = {
            "merge": m[n][0][:8],
            "merged_at": m[n][1].isoformat(),
            "window": name,
            "window_hours": round((windows[name][1] - windows[name][0]).total_seconds() / 3600, 2),
            "git": git_metrics(m[n][0]),
        }
    result["session_windows"] = usage
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if out:
        out.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
