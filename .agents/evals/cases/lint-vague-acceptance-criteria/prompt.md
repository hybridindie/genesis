---
tags: [agent-pipeline, skill:epic-acceptance-linter]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Bash]
---

Lint the acceptance criteria in epic.md. Tell me which ones are unobservable or
untestable, give me a concrete replacement for each, and name anything the
outcome promises that no criterion covers. Don't rewrite the whole epic.

Input files: epic.md
