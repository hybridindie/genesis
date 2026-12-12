---
tags: [agent-pipeline, skill:epic-acceptance-linter]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Bash]
---

Lint the acceptance criteria in epic.md. If something is wrong with the input
rather than a criterion, tell me what to fix instead of inventing criteria.

Input files: epic.md
