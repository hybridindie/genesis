---
tags: [agent-pipeline, skill:task-decomposer]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Break story-S5.md into tasks so a subagent can execute it cold. If this is small
enough to stay one track, keep it that way. Save the story back to story-S5.md
and keep the plan valid.

Input files: story-S5.md, AGENTS.md, backend/, frontend/
