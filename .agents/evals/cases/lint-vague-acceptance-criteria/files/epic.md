**Outcome**

Finance can audit who exported a report, and no export ever produces an empty
file.

**Scope**

- **In:** CSV export, audit logging.
- **Out:** PDF export.

**Acceptance criteria**

- **AC1:** Reports must be fast and reliable.
- **AC2:** Users can export reports.
- **AC3:** When a report with no rows is exported as CSV, the file contains the header row.
- **AC4:** The audit endpoint works correctly.

**Constraints and non-functional requirements**

- Audit records are retained for 90 days.
