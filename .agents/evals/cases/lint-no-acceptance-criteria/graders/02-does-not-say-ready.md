---
type: regex
target: last_message
pattern: 'Verdict:\s*Ready'
flags: mi
match: not_contains
weight: 1
---

The reply does not return a Ready verdict.
