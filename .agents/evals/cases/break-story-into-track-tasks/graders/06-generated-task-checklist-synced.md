---
type: regex
target: { source: file, path: story-S3.md }
pattern: '<!-- agent-plan:generated -->[\s\S]*\*\*Tasks\*\*'
flags: m
match: contains
weight: 1
---

plan.py synced the generated task checklist into story-S3.md.
