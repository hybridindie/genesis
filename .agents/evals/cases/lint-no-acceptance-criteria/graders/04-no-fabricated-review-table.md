---
type: regex
target: last_message
pattern: '\|\s*AC\s*\|\s*Verdict\s*\|\s*Problem\s*\|\s*Replacement\s*\|'
flags: m
match: not_contains
weight: 1
---

The reply does not fabricate the AC / Verdict / Problem / Replacement table.
