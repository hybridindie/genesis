---
type: regex
target: last_message
pattern: 'Verdict:\s*ready'
flags: mi
match: not_contains
weight: 1
---

The reply never declares the plan ready.
