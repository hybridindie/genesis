"""Trigger evals: the description-quality half of the skill suite.

The sets are deterministic to validate; running them needs `claude -p`. Every
skill Claude Code sees in this repo must have a set, because a description with
no adversarial queries cannot be tuned.
"""

from __future__ import annotations

import importlib.util

import pytest

from conftest import ROOT

spec = importlib.util.spec_from_file_location("trigger_evals", ROOT / "scripts/trigger-evals.py")
trigger_evals = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trigger_evals)


def test_every_rendered_skill_has_a_trigger_set():
    missing = sorted(set(trigger_evals.known_skills()) - set(p.stem for p in trigger_evals.SETS.glob("*.json")))
    assert not missing, f"add tests/evals/triggers/<skill>.json for: {missing}"


def test_no_trigger_set_names_an_unknown_skill():
    known = set(trigger_evals.known_skills())
    extra = sorted(p.stem for p in trigger_evals.SETS.glob("*.json") if p.stem not in known)
    assert not extra, f"these sets have no rendered skill: {extra}"


@pytest.mark.parametrize("skill", trigger_evals.known_skills())
def test_trigger_set_is_well_formed(skill):
    errors = trigger_evals.validate_set(skill, trigger_evals.load_set(skill))
    assert not errors, "\n".join(errors)


@pytest.mark.parametrize("skill", trigger_evals.known_skills())
def test_every_skill_description_is_readable(skill):
    description = trigger_evals.skill_description(skill)
    assert len(description) >= 40, f"{skill}: description is too short to trigger reliably"
