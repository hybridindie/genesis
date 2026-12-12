#!/usr/bin/env python3
"""Validate and run trigger evals for skill descriptions.

A set is `tests/evals/triggers/<skill>.json`: a list of
`{"query": ..., "should_trigger": true|false}`. The positive queries are what a
real user would type; the negatives are near-misses that need a different skill.

`validate` is deterministic and runs in CI. `run` asks Claude Code (`claude -p`)
whether the skill's description causes it to fire, several times per query, and
compares the trigger rate with `should_trigger`.

  python3 scripts/trigger-evals.py validate
  python3 scripts/trigger-evals.py run --skill epic-composer --runs 3
  python3 scripts/trigger-evals.py run --all --json /tmp/triggers.json

Exit codes: 0 all pass, 1 a query misses its rate, 2 bad input or setup.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import select
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from shutil import which

ROOT = Path(__file__).resolve().parents[1]
SETS = ROOT / "tests/evals/triggers"
RENDERED = ROOT / ".claude/skills"
MIN_PER_SIDE = 8
MAX_PER_SIDE = 12
MIN_QUERY_CHARS = 15
MIN_QUERY_WORDS = 3


def known_skills() -> list[str]:
    """The skills Claude Code sees in this repo (the rendered pointers)."""
    return sorted(p.parent.name for p in RENDERED.glob("*/SKILL.md"))


def skill_file(name: str) -> Path:
    for path in (ROOT / ".agents/skills" / name / "SKILL.md",
                 ROOT / "templates/_shared/skills" / name / "SKILL.md",
                 RENDERED / name / "SKILL.md"):
        if path.exists():
            return path
    raise FileNotFoundError(f"no skill body or pointer for {name}")


def skill_description(name: str) -> str:
    """The description from the skill's YAML frontmatter, folded to one line."""
    text = skill_file(name).read_text(encoding="utf-8")
    parts = text.split("---", 2)
    if len(parts) < 3:
        raise ValueError(f"{name}: no YAML frontmatter")
    lines = parts[1].splitlines()
    for i, line in enumerate(lines):
        if not line.startswith("description:"):
            continue
        rest = line.split(":", 1)[1].strip()
        if rest in (">", "|", ">-", "|-"):
            block = []
            for nxt in lines[i + 1:]:
                if nxt.startswith((" ", "\t")):
                    block.append(nxt.strip())
                elif not nxt.strip():
                    continue
                else:
                    break
            return " ".join(part for part in block if part).strip()
        return rest.strip("'\"")
    raise ValueError(f"{name}: no description field")


def load_set(name: str) -> list[dict]:
    path = SETS / f"{name}.json"
    if not path.exists():
        raise FileNotFoundError(f"{path.relative_to(ROOT)} is missing")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path.relative_to(ROOT)} must be a JSON list")
    return data


def validate_set(name: str, items: list[dict]) -> list[str]:
    """The standard a set must meet before it is run or committed."""
    errors: list[str] = []
    if name not in known_skills():
        errors.append(f"{name}: no rendered skill")
    good = [i for i in items if isinstance(i, dict) and i.get("should_trigger") is True]
    bad = [i for i in items if isinstance(i, dict) and i.get("should_trigger") is False]
    if not MIN_PER_SIDE <= len(good) <= MAX_PER_SIDE:
        errors.append(f"{name}: {len(good)} should-trigger queries (need {MIN_PER_SIDE}..{MAX_PER_SIDE})")
    if not MIN_PER_SIDE <= len(bad) <= MAX_PER_SIDE:
        errors.append(f"{name}: {len(bad)} should-not queries (need {MIN_PER_SIDE}..{MAX_PER_SIDE})")
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict) or set(item) != {"query", "should_trigger"}:
            errors.append(f'{name}: each item must be exactly {{"query", "should_trigger"}}')
            continue
        query, flag = item["query"], item["should_trigger"]
        if not isinstance(query, str) or not isinstance(flag, bool):
            errors.append(f"{name}: query must be a string and should_trigger a boolean")
            continue
        words = re.findall(r"[A-Za-z0-9]+", query)
        if len(query.strip()) < MIN_QUERY_CHARS or len(words) < MIN_QUERY_WORDS:
            errors.append(f"{name}: query is too short to be realistic: {query!r}")
        key = query.strip().casefold()
        if key in seen:
            errors.append(f"{name}: duplicate query: {query!r}")
        seen.add(key)
    return errors


def run_single_query(query: str, name: str, timeout: int, model: str | None) -> bool:
    """Whether one `claude -p` run fires this skill (not another one).

    It uses the project's real skills: no command file, no copied description.
    """
    cmd = ["claude", "-p", query, "--output-format", "stream-json", "--verbose",
           "--include-partial-messages"]
    if model:
        cmd += ["--model", model]
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    process = None
    try:
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   cwd=ROOT, env=env, text=True)
        deadline = time.time() + timeout
        buffer = ""
        while time.time() < deadline:
            if process.poll() is not None:
                buffer += process.stdout.read() or ""
                break
            ready, _, _ = select.select([process.stdout], [], [], 1.0)
            if not ready:
                continue
            chunk = os.read(process.stdout.fileno(), 8192).decode("utf-8", errors="replace")
            if not chunk:
                break
            buffer += chunk
            while "\n" in buffer:
                line, buffer = buffer.split("\n", 1)
                verdict = verdict_from_event(line, name)
                if verdict is not None:
                    return verdict
        for line in buffer.splitlines():
            verdict = verdict_from_event(line, name)
            if verdict is not None:
                return verdict
        return False
    finally:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()


def verdict_from_event(line: str, name: str) -> bool | None:
    """True/False once a Skill call answers the question, else None."""
    try:
        event = json.loads(line)
    except json.JSONDecodeError:
        return None
    if event.get("type") != "assistant":
        return None
    for item in event.get("message", {}).get("content", []):
        if item.get("type") != "tool_use":
            continue
        tool, payload = item.get("name", ""), json.dumps(item.get("input", {}))
        if tool == "Skill":
            return name in payload
        if tool == "Read" and (f".claude/skills/{name}/" in payload
                               or f".agents/skills/{name}/" in payload):
            return True
    return None


def run_set(name: str, items: list[dict], runs: int, threshold: float,
            workers: int, timeout: int, model: str | None) -> dict:
    description = skill_description(name)
    results = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(run_single_query, item["query"], name, timeout, model):
                   (item, n) for item in items for n in range(runs)}
        triggered = {item["query"]: [] for item in items}
        for future in as_completed(futures):
            item, _ = futures[future]
            try:
                triggered[item["query"]].append(future.result())
            except Exception as exc:  # a failed run is not a trigger
                print(f"warning: {name}: {exc}", file=sys.stderr)
                triggered[item["query"]].append(False)
    for item in items:
        rates = triggered[item["query"]]
        rate = sum(rates) / len(rates)
        passed = rate >= threshold if item["should_trigger"] else rate < threshold
        results.append({"query": item["query"], "should_trigger": item["should_trigger"],
                        "trigger_rate": rate, "triggers": sum(rates), "runs": len(rates),
                        "pass": passed})
    failed = [r for r in results if not r["pass"]]
    return {"skill": name, "description": description, "results": results,
            "summary": {"total": len(results), "passed": len(results) - len(failed),
                        "failed": len(failed)}}


def report(output: dict) -> None:
    print(f"\n{output['skill']}  ({output['summary']['passed']}/{output['summary']['total']} passed)")
    for result in output["results"]:
        mark = "PASS" if result["pass"] else "FAIL"
        want = "trigger" if result["should_trigger"] else "no trigger"
        print(f"  [{mark}] {result['triggers']}/{result['runs']}  want {want:10}  {result['query'][:78]}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    check = sub.add_parser("validate", help="check the sets without a model call")
    check.add_argument("--skill", action="append", help="skill to check (repeatable)")

    run = sub.add_parser("run", help="run the sets through claude -p")
    run.add_argument("--skill", action="append", help="skill to run (repeatable)")
    run.add_argument("--all", action="store_true", help="run every set")
    run.add_argument("--runs", type=int, default=3)
    run.add_argument("--threshold", type=float, default=0.5)
    run.add_argument("--workers", type=int, default=4)
    run.add_argument("--timeout", type=int, default=60)
    run.add_argument("--limit", type=int, help="run only the first N queries (smoke test)")
    run.add_argument("--model")
    run.add_argument("--json", type=Path)
    args = parser.parse_args(argv)

    selected = args.skill or (sorted(p.stem for p in SETS.glob("*.json")) if args.cmd == "validate"
                              or args.all else [])
    if not selected:
        print("choose --skill <name> or --all", file=sys.stderr)
        return 2
    if args.cmd == "run" and not args.all and not args.skill:
        print("choose --skill <name> or --all", file=sys.stderr)
        return 2

    errors = []
    sets: dict[str, list[dict]] = {}
    for name in selected:
        try:
            items = load_set(name)
            sets[name] = items
            errors += validate_set(name, items)
        except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
            errors.append(str(exc))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 2
    if args.cmd == "validate":
        print(f"PASS: {len(sets)} trigger sets, {sum(map(len, sets.values()))} queries")
        return 0

    if not which("claude"):
        print("claude CLI not found on PATH", file=sys.stderr)
        return 2
    outputs = []
    for name in selected:
        items = sets[name][:args.limit] if args.limit else sets[name]
        outputs.append(run_set(name, items, args.runs, args.threshold,
                               args.workers, args.timeout, args.model))
        report(outputs[-1])
    if args.json:
        args.json.write_text(json.dumps(outputs, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {args.json}")
    failed = sum(1 for output in outputs if output["summary"]["failed"])
    print(f"\n{len(outputs) - failed}/{len(outputs)} sets passed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
