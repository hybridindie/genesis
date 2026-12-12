---
type: regex
target: { source: file, path: story-S3.md }
pattern: '^tasks:'
flags: m
match: contains
weight: 1
---

story-S3.md has a `tasks:` list in its agent-plan block.
