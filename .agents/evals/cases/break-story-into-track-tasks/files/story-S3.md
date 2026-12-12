Part of #40 · Story S3

**What** Add a CSV export endpoint for a report. **Why** Finance needs the CSV without opening the dashboard.

**Context**

`backend/app/reports/service.py` has `Report` (id, title, rows) and `to_csv`.
`backend/app/reports/routes.py` already serves the report endpoints.

**Acceptance criteria**

- [ ] **Given** a report with rows, **when** GET /reports/{id}/export.csv is called, **then** it returns 200 with `text/csv` and the report's CSV body.
- [ ] **Given** an unknown report id, **when** the export route is called, **then** it returns 404.

**Notes and risks**

- The CSV bytes must come from the existing `to_csv`, not a second serializer.

**Done when**

- [ ] Acceptance criteria pass
- [ ] Every track's verify passes and the integration check is green
- [ ] No files outside the declared ownership changed

```yaml agent-plan
version: 1
kind: story
story: S3
epic: "#40"
issue: "#43"
branch: feat/43-csv-export
acs: [AC1, AC2]
ac_text:
  AC1: Given a report with rows, when GET /reports/{id}/export.csv is called, then it returns 200 with text/csv and the report's CSV body.
  AC2: Given an unknown report id, when the export route is called, then it returns 404.
owns: [backend/app/reports/export.py, backend/app/reports/routes.py, backend/tests/test_export.py, backend/tests/test_export_routes.py]
verify: cd backend && uv run pytest tests/test_export.py tests/test_export_routes.py -q
context: >-
  backend/app/reports/service.py has Report and to_csv; routes.py serves the
  report endpoints. Add a thin export helper and the route that calls it.
tracks:
  - id: formatting
    kind: track
    name: CSV rendering
    owns: [backend/app/reports/export.py, backend/tests/test_export.py]
    verify: cd backend && uv run pytest tests/test_export.py -q
  - id: api
    kind: track
    name: Export route
    owns: [backend/app/reports/routes.py, backend/tests/test_export_routes.py]
    depends_on: [formatting]
    consumes:
      formatting: [backend/app/reports/export.py::render_csv]
    verify: cd backend && uv run pytest tests/test_export_routes.py -q
integration:
  merge_order: [formatting, api]
  verify: cd backend && uv run pytest tests/test_export.py tests/test_export_routes.py -q
```
