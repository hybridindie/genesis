"""Shipped skills must use only what Claude Code and OpenCode both read.

Claude Code has more frontmatter fields than OpenCode. A field such as
`when_to_use` is silently ignored by OpenCode, and a named `argument` is Claude
only, so a skill that relies on either behaves differently in the two harnesses.
This pins the portable subset and gives every skill an OpenCode slash command.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

from conftest import ROOT

BODY_GLOBS = [
    ".agents/skills/*/SKILL.md",
    "templates/_shared/skills/*/SKILL.md",
    "templates/_shared/stacks/*/skills/*/SKILL.md",
    "templates/_shared/packs/*/skills/*/SKILL.md",
]
PORTABLE = {"name", "description", "disable-model-invocation",
            "license", "compatibility", "metadata"}
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)


def skills() -> list[Path]:
    return sorted(p for pattern in BODY_GLOBS for p in ROOT.glob(pattern))


def frontmatter(path: Path) -> dict:
    match = FRONTMATTER.match(path.read_text(encoding="utf-8"))
    return (yaml.safe_load(match.group(1)) or {}) if match else {}


@pytest.mark.parametrize("path", skills(), ids=lambda p: p.parent.name)
def test_frontmatter_is_portable(path):
    extra = sorted(set(frontmatter(path)) - PORTABLE)
    assert not extra, (
        f"{path.relative_to(ROOT)} uses {extra}; OpenCode ignores these. "
        "Put triggers in description and behaviour in the body.")


@pytest.mark.parametrize("path", skills(), ids=lambda p: p.parent.name)
def test_no_lowercase_placeholders(path):
    match = re.search(r"\{\{[a-z]", path.read_text(encoding="utf-8"))
    assert not match, (
        f"{path.relative_to(ROOT)} has a lowercase {{{{placeholder}}}}; "
        "the renderer leaves it, so use <argument> or an uppercase render flag.")


def test_every_agent_skill_has_an_opencode_command():
    commands = set(json.loads((ROOT / ".opencode/opencode.json").read_text())["commands"])
    skills_here = {p.parent.name for p in (ROOT / ".agents/skills").glob("*/SKILL.md")}
    assert skills_here - commands == set(), f"no OpenCode command for: {sorted(skills_here - commands)}"


def test_every_shipped_skill_has_an_opencode_path():
    commands = set(json.loads((ROOT / "templates/opencode/.opencode/opencode.json").read_text())["commands"])
    command_files = {p.stem for p in (ROOT / "templates/_shared/commands").glob("*.md")}
    command_files |= {p.stem for p in (ROOT / "templates/_shared/stacks").rglob("commands/*.md")}
    shipped = {p.parent.name for p in (ROOT / "templates/_shared").rglob("skills/*/SKILL.md")}
    missing = shipped - commands - command_files
    assert not missing, f"no OpenCode command or command file for: {sorted(missing)}"
