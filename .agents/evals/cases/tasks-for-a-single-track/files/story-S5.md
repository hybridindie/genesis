Part of #40 · Story S5

**What** Add a `/health` endpoint. **Why** Deploy checks need to know the app and its database are reachable.

**Context**

`backend/app/main.py` is the FastAPI app. Database access goes through the
existing reports service; no health code exists.

**Acceptance criteria**

- [ ] **Given** the app and database are reachable, **when** GET /health is called, **then** it returns 200 with `{"status":"ok"}`.
- [ ] **Given** the database is unreachable, **when** GET /health is called, **then** it returns 503.

**Done when**

- [ ] Acceptance criteria pass
- [ ] The track verify passes

```yaml agent-plan
version: 1
kind: story
story: S5
epic: "#40"
issue: "#45"
branch: feat/45-health
acs: [AC1, AC2]
ac_text:
  AC1: Given the app and database are reachable, when GET /health is called, then it returns 200 with {"status":"ok"}.
  AC2: Given the database is unreachable, when GET /health is called, then it returns 503.
owns: [backend/app/main.py, backend/tests/test_health.py]
verify: cd backend && uv run pytest tests/test_health.py -q
context: >-
  backend/app/main.py is the FastAPI app. Add /health using the reports service
  to check the database.
tracks:
  - id: api
    kind: track
    name: Health route
    owns: [backend/app/main.py, backend/tests/test_health.py]
    verify: cd backend && uv run pytest tests/test_health.py -q
```
