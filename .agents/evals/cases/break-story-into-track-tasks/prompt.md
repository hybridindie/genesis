---
tags: [agent-pipeline, skill:task-decomposer]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Break story-S3.md into PR-sized tasks for each track so a subagent can execute
it cold. Every task should name the files it changes, the acceptance criteria it
serves, and the exact command that proves it. Keep the plan valid and save the
story back to story-S3.md.

Input files: story-S3.md, AGENTS.md, backend/, frontend/
