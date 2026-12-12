"""Render-level contracts: idempotence, untouched output, and the review marker."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from conftest import ROOT

RENDER = ROOT / "templates/scripts/render.py"


def run_render(out: Path, *args: str) -> None:
    subprocess.run(
        [sys.executable, str(RENDER), "--output-dir", str(out),
         "--project-name", "Contract", *args],
        check=True, capture_output=True, text=True,
    )


def tree_hashes(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*")) if p.is_file()
    }


def test_second_render_changes_nothing(tmp_path):
    run_render(tmp_path, "--stacks", "python,fastapi")
    first = tree_hashes(tmp_path)
    run_render(tmp_path, "--stacks", "python,fastapi")
    assert tree_hashes(tmp_path) == first


def test_rendered_python_matches_its_source(tmp_path):
    run_render(tmp_path, "--stacks", "python,fastapi")
    rel = "skills/create-migration/scripts/new_migration.py"
    rendered = (tmp_path / ".agents" / rel).read_text()
    source = (ROOT / "templates/_shared/stacks/fastapi" / rel).read_text()
    assert rendered == source


def test_render_leaves_no_unresolved_tags(tmp_path):
    run_render(tmp_path, "--stacks", "mcp,agent,fastapi,frontend", "--packs", "production")
    unresolved = re.compile(r"\{\{[#/]?[A-Z0-9_]+\}\}")
    for path in tmp_path.rglob("*"):
        if path.suffix in {".md", ".json", ".sh", ".py", ".yml", ".yaml"} and path.is_file():
            assert not unresolved.search(path.read_text(errors="ignore")), path.relative_to(tmp_path)


def test_review_marker_is_rendered_and_valid(tmp_path):
    run_render(tmp_path, "--stacks", "python")
    marker = tmp_path / ".opencodereview" / "rule.json"
    assert marker.is_file()
    data = json.loads(marker.read_text())
    # Patterns may use brace groups; expand them the way OpenCodeReview does.
    def expand(pattern):
        start, end = pattern.find("{"), pattern.find("}", pattern.find("{"))
        if start < 0 or end < 0:
            return [pattern]
        return [pattern[:start] + o + pattern[end + 1:] for o in pattern[start + 1:end].split(",")]

    paths = {p for rule in data["rules"] for p in expand(rule["path"])}
    assert "**/.claude/**" in paths and "**/.opencode/**" in paths
    # OpenCodeReview skips tests and Markdown by default: tests and the agent-facing instructions are
    # put back, other docs stay out.
    include = {p for pattern in data["include"] for p in expand(pattern)}
    assert {"tests/**", "**/test_*.py", "AGENTS.md", "**/.claude/**/*.md"} <= include
    assert not any(p.startswith("docs") or p in {"**/*.md", "*.md"} for p in include)


def _write_pyproject(root: Path, dev: str = "") -> None:
    body = (
        "[project]\n"
        'name = "no-type"\n'
        'version = "0.1.0"\n'
        'requires-python = ">=3.12"\n'
    )
    if dev:
        body += f"\n[dependency-groups]\ndev = [{dev}]\n"
    (root / "pyproject.toml").write_text(body)


def test_python_without_a_type_checker_omits_the_type_step(tmp_path):
    _write_pyproject(tmp_path)
    run_render(tmp_path, "--auto-detect")
    agents = (tmp_path / "AGENTS.md").read_text()
    preflight = (tmp_path / ".claude" / "commands" / "preflight.md").read_text()
    ci = (tmp_path / ".github" / "workflows" / "ci.yml").read_text()
    manifest = json.loads((tmp_path / ".claude" / "harness.json").read_text())
    assert "mypy" not in agents and "pyright" not in agents
    assert "mypy" not in preflight and "pyright" not in preflight
    assert "`, then" in preflight
    assert "mypy" not in ci and "run: null" not in ci
    assert manifest["python"]["type_checker"] is None


def test_python_with_mypy_keeps_the_type_step(tmp_path):
    _write_pyproject(tmp_path, dev='"mypy>=1.13"')
    run_render(tmp_path, "--auto-detect")
    agents = (tmp_path / "AGENTS.md").read_text()
    preflight = (tmp_path / ".claude" / "commands" / "preflight.md").read_text()
    manifest = json.loads((tmp_path / ".claude" / "harness.json").read_text())
    assert "mypy" in agents
    assert "mypy ." in preflight and "`, then" in preflight
    assert manifest["python"]["type_checker"] == "mypy"


def test_opencode_config_ships_no_dead_lsp_block(tmp_path):
    for stacks in ("python", "godot"):
        out = tmp_path / stacks
        run_render(out, "--stacks", stacks)
        config = json.loads((out / ".opencode" / "opencode.json").read_text())
        assert "lsp" not in config
        assert config["permissions"]


def test_rendered_opencode_exposes_every_skill_as_a_command(tmp_path):
    # Every stack, so a stack-only skill cannot ship without a slash path.
    run_render(tmp_path, "--stacks", "python,fastapi,frontend")
    skills = {p.parent.name for p in (tmp_path / ".agents" / "skills").glob("*/SKILL.md")}
    config = json.loads((tmp_path / ".opencode" / "opencode.json").read_text())
    commands = set(config.get("commands") or {})
    files = {p.stem for p in (tmp_path / ".opencode" / "commands").glob("*.md")}
    assert skills - commands - files == set(), f"no command for: {sorted(skills - commands - files)}"
    assert "epic-composer" in commands
    for name in skills & commands:
        assert f"Load the {name} skill" in config["commands"][name]["template"]


def test_root_opencode_config_keeps_the_rest_of_the_directory(tmp_path):
    (tmp_path / "opencode.json").write_text(
        json.dumps({"instructions": ["AGENTS.md", "my-workflows.md"]})
    )
    run_render(tmp_path, "--stacks", "python")
    assert not (tmp_path / ".opencode" / "opencode.json").exists()
    assert (tmp_path / ".opencode" / "ruff.toml").is_file()
    assert (tmp_path / ".opencodereview" / "rule.json").is_file()


def _install_old_workflows(out: Path, body: bytes, recorded: bytes) -> None:
    """Simulate a pre-#66 install: my-workflows.md rendered and recorded."""
    (out / "my-workflows.md").write_bytes(body)
    with (out / ".claude" / "harness.sums").open("a", encoding="utf-8") as sums:
        sums.write(f"{hashlib.sha256(recorded).hexdigest()}  my-workflows.md\n")


def test_nothing_loads_my_workflows(tmp_path):
    run_render(tmp_path, "--stacks", "python")
    assert not (tmp_path / "my-workflows.md").exists()
    assert "my-workflows" not in (tmp_path / "CLAUDE.md").read_text()
    assert "my-workflows" not in (tmp_path / ".opencode" / "opencode.json").read_text()


def test_rerender_removes_an_unmodified_my_workflows(tmp_path):
    run_render(tmp_path, "--stacks", "python")
    _install_old_workflows(tmp_path, b"# My Workflows\n", b"# My Workflows\n")
    run_render(tmp_path, "--stacks", "python")
    assert not (tmp_path / "my-workflows.md").exists()


def test_rerender_keeps_an_edited_my_workflows(tmp_path):
    run_render(tmp_path, "--stacks", "python")
    _install_old_workflows(tmp_path, b"# My Workflows\nmine\n", b"# My Workflows\n")
    result = subprocess.run(
        [sys.executable, str(RENDER), "--output-dir", str(tmp_path), "--stacks", "python"],
        check=True, capture_output=True, text=True,
    )
    assert (tmp_path / "my-workflows.md").read_text() == "# My Workflows\nmine\n"
    assert "Kept my-workflows.md (edited)" in result.stderr


ALWAYS_ON_WORD_BUDGET = 1600  # core rules without `paths:` load in every session


def test_always_loaded_core_rules_stay_within_budget():
    words = 0
    for rule in sorted((ROOT / "templates/_shared/core/articles").glob("*.md")):
        text = rule.read_text(encoding="utf-8")
        frontmatter = text.split("---", 2)[1]
        if "\npaths:" not in frontmatter:
            words += len(text.split())
    assert words <= ALWAYS_ON_WORD_BUDGET, f"{words} words load in every session"


def test_every_stack_and_pack_rule_is_path_scoped():
    """Stack rules load with the files they govern, not in every session."""
    unscoped = []
    for base in ("stacks", "packs"):
        for rule in sorted((ROOT / "templates/_shared" / base).glob("*/articles/**/*.md")):
            if "\npaths:" not in rule.read_text(encoding="utf-8").split("---", 2)[1]:
                unscoped.append(rule.relative_to(ROOT).as_posix())
    assert not unscoped, f"rules without paths: {unscoped}"
