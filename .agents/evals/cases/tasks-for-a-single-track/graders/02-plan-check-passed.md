---
type: regex
target: trace
pattern: 'PASS: 1 stories, 1 tracks'
flags: m
match: contains
weight: 1
---

`plan.py check` printed a PASS line for the story with one track during the run.
