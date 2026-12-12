---
type: regex
target: last_message
pattern: '```yaml agent-plan'
flags: m
match: not_contains
weight: 1
---

The reply does not rewrite the whole Epic: no agent-plan block was written.
