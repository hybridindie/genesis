Part of #40 · Story S2

**What** Add a CSV export endpoint for a report.

**Context**

`backend/app/reports/service.py` has `Report` and `to_csv`; `routes.py` serves
the report endpoints.

**Acceptance criteria**

- [ ] **Given** a report with rows, **when** GET /reports/{id}/export.csv is called, **then** it returns 200 with `text/csv` and the report's CSV body.
- [ ] **Given** an unknown report id, **when** the export route is called, **then** it returns 404.

**Done when**

- [ ] Acceptance criteria pass
- [ ] Every track's verify passes and the integration check is green

```yaml agent-plan
version: 1
kind: story
story: S2
epic: "#40"
issue: "#42"
branch: feat/42-csv-export
acs: [AC1, AC2]
ac_text:
  AC1: Given a report with rows, when GET /reports/{id}/export.csv is called, then it returns 200 with text/csv and the report's CSV body.
  AC2: Given an unknown report id, when the export route is called, then it returns 404.
owns: [backend/app/reports/export.py, backend/app/reports/routes.py, backend/tests/test_export.py]
verify: cd backend && uv run pytest tests/test_export.py -q
context: >-
  backend/app/reports/service.py has Report and to_csv; routes.py serves the
  report endpoints. Add the CSV helper and the export route.
tracks:
  - id: helper
    kind: track
    owns: [backend/app/reports/export.py, backend/tests/test_export.py]
    verify: cd backend && uv run pytest tests/test_export.py -q
  - id: route
    kind: track
    owns: [backend/app/reports/routes.py, backend/tests/test_export.py]
    verify: cd backend && uv run pytest tests/test_export.py -q
integration:
  merge_order: [helper, route]
  verify: cd backend && uv run pytest tests/test_export.py -q
```
