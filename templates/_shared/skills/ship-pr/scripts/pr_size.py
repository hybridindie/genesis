#!/usr/bin/env python3
"""
Measure a branch against the PR size budget (`.claude/rules/workflow.md`).

The budget counts what a reviewer reads: lines added + deleted in reviewable
files. Lockfiles, fixtures, snapshots, golden files, vendored and built output
are listed but not counted. An automated reviewer stops at a token budget, so
a PR past this size gets a partial review.

A verified move is not counted (#193): added and deleted lines pair by
content, leading whitespace aside, across the readable files, but only
lines that sit in a run of at least MIN_RUN matching lines on their own
side (both sides form runs), as git's `--color-moved` pairs blocks rather
than single lines. Blank lines never
pair. Both sides of each pair are exempt and reported as `moved_lines` (a
diff-line count: N lines moved is 2N); `move_check` says whether the check
ran. Splitting a large file then costs only its glue: the new headers,
imports and delegating lines. Moves are read from `git diff -U0`, whose
sections must line up with the numstat (both at zero context, the same
textconv), file for file and line for line; if they don't, nothing counts as
moved and `move_check` is "disagree".

Usage:
  python3 pr_size.py [--base origin/main] [--max-lines 400] [--max-files 25]
                     [--exclude 'docs/api/**' ...]

Prints JSON. Exits 0 within budget, 1 over budget, 2 on a git error.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from fnmatch import fnmatch

MAX_LINES = 400
MAX_FILES = 25

EXCLUDE = (
    # lockfiles
    "*.lock", "*package-lock.json", "*pnpm-lock.yaml", "*npm-shrinkwrap.json", "*go.sum",
    # fixtures, snapshots, golden output, eval case copies
    "*/fixtures/*", "fixtures/*", "*/fixture/*", "fixture/*", "*/_fixture/*", "_fixture/*",
    "*__snapshots__/*", "*.snap", "*/golden/*", "golden/*",
    "*/evals/cases/*/files/*",
    # vendored and built output
    "vendor/*", "*/vendor/*", "*node_modules/*", "*/dist/*", "dist/*", "*.min.js", "*.min.css",
)


def excluded(path: str, extra: list[str] | None = None) -> bool:
    # fnmatch's `*` already crosses `/`, so `docs/**` works as written. A leading
    # `**/` must also match at the root, where there is no `/` to consume.
    patterns = EXCLUDE + tuple(extra or ())
    patterns += tuple(p[3:] for p in patterns if p.startswith("**/"))
    return any(fnmatch(path, p) for p in patterns)


def parse(numstat: str) -> list[tuple[str, str, str]]:
    """(added, deleted, path) from `git diff --numstat -z`. A rename is
    'a\td\t' followed by the old and new paths as their own fields; the new
    path is the one a reviewer reads."""
    fields = numstat.split("\0")
    out, i = [], 0
    while i < len(fields):
        parts = fields[i].split("\t", 2)  # a raw path may itself contain tabs
        i += 1
        if len(parts) != 3:
            continue
        added, deleted, path = parts
        if not path:  # rename: old, new follow
            path = fields[i + 1] if i + 1 < len(fields) else ""
            i += 2
        out.append((added, deleted, path))
    return out


def sections(patch: str) -> list[tuple[list[str], list[str]]]:
    """(added, deleted) line contents per file section of `git diff -U0`, in
    the order git lists the files (the numstat's order)."""
    out: list[tuple[list[str], list[str]]] = []
    in_hunk = False
    for line in patch.split("\n"):
        if line.startswith("diff --git "):
            out.append(([], []))
            in_hunk = False
        elif line.startswith("@@"):
            in_hunk = True
        elif out and in_hunk and line[:1] in "+-" and line:
            out[-1][0 if line[0] == "+" else 1].append(line[1:])
    return out


MIN_RUN = 3  # consecutive matching lines before any of them pair


def _eligible(lines: list[str], other: set[str]) -> list[str]:
    """Keys of the lines that sit in a run of MIN_RUN or more non-blank lines
    whose contents all appear on the other side of the diff."""
    out: list[str] = []
    run: list[str] = []
    for line in lines + [""]:  # the blank sentinel closes the last run
        key = line.lstrip()
        if key.strip() and key in other:
            run.append(key)
            continue
        if len(run) >= MIN_RUN:
            out.extend(run)
        run = []
    return out


def moves(records: list[tuple[str, str, str]], readable: list[int], patch: str) -> dict[int, int] | None:
    """Moved diff lines per record index, or None when the patch and the
    numstat disagree. Added and deleted lines pair by content (leading
    whitespace ignored) across the readable files, in runs (_eligible)."""
    secs = sections(patch)
    if len(secs) != len(records) or any(
            (len(secs[i][0]), len(secs[i][1])) != (int(records[i][0]), int(records[i][1]))
            for i in readable):
        return None  # the two diffs disagree: claim no moves rather than guess
    keys = [{line.lstrip() for i in readable for line in secs[i][side]} for side in (0, 1)]
    elig = {(i, side): Counter(_eligible(secs[i][side], keys[1 - side]))
            for i in readable for side in (0, 1)}
    adds = sum((elig[(i, 0)] for i in readable), Counter())
    dels = sum((elig[(i, 1)] for i in readable), Counter())
    pairs = adds & dels
    moved: dict[int, int] = {}
    for side in (0, 1):
        left = Counter(pairs)
        for i in readable:
            for key, n in elig[(i, side)].items():
                take = min(n, left[key])
                if take:
                    left[key] -= take
                    moved[i] = moved.get(i, 0) + take
    return moved


def measure(numstat: str, max_lines: int = MAX_LINES, max_files: int = MAX_FILES,
            extra: list[str] | None = None, patch: str | None = None) -> dict:
    records = parse(numstat)
    counted: list[dict] = []
    moved_files: list[dict] = []
    skipped: list[str] = []
    readable: list[int] = []
    for i, (added, deleted, path) in enumerate(records):
        if added == "-" or excluded(path, extra):  # binary, or not read line by line
            skipped.append(path)
        elif not int(added) + int(deleted):  # a pure rename: nothing to read, but still reported
            skipped.append(path)
        else:
            readable.append(i)
    moved: dict[int, int] = {}
    if patch is None:
        check = "off"
    else:
        found = moves(records, readable, patch)
        check = "disagree" if found is None else "ok"
        if found is not None:
            moved = found
    for i in readable:
        added, deleted, path = records[i]
        if moved.get(i):
            moved_files.append({"path": path, "moved": moved[i]})
        lines = int(added) + int(deleted) - moved.get(i, 0)
        if lines:  # a file of moved lines only has nothing new to read
            counted.append({"path": path, "lines": lines})
    lines = sum(c["lines"] for c in counted)
    return {
        "lines": lines,
        "files": len(counted),
        "max_lines": max_lines,
        "max_files": max_files,
        "within_budget": lines <= max_lines and len(counted) <= max_files,
        "largest": sorted(counted, key=lambda c: -c["lines"])[:5],
        "excluded_files": len(skipped),
        "moved_lines": sum(moved.values()),
        "moved": moved_files,
        "move_check": check,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--max-lines", type=int, default=MAX_LINES)
    ap.add_argument("--max-files", type=int, default=MAX_FILES)
    ap.add_argument("--exclude", action="append", default=[], help="extra glob not counted")
    args = ap.parse_args()
    def git_diff(*flags: str) -> str:
        run = subprocess.run(
            ["git", "-c", "core.quotePath=false", "-c", "diff.context=0", "diff", *flags, "-M",
             f"{args.base}...HEAD"],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        if run.returncode != 0:
            raise RuntimeError(run.stderr.strip() or f"git exited {run.returncode}")
        return run.stdout

    try:  # every failure is exit 2: exit 1 means "over budget" to ship-pr
        # Both at zero context (diff.context=0; `-U0` would add a patch to the
        # numstat): the context width can shift which lines git pairs, and
        # the move check needs the counts and the lines to agree, so both
        # read files through the same textconv (the numstat always does).
        result = measure(git_diff("--numstat", "-z"), args.max_lines, args.max_files, args.exclude,
                         patch=git_diff("-U0", "--no-color", "--no-ext-diff"))
    except Exception as exc:  # noqa: BLE001 - reported as data, not a traceback
        print(json.dumps({"error": f"{type(exc).__name__}: {exc}"}))
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["within_budget"] else 1


if __name__ == "__main__":
    sys.exit(main())
