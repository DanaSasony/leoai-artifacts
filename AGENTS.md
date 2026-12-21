# AGENTS.md

## Project
Engineering Artifact Manager: a small PDM-like service. A time-boxed home task
(a few hours), so favour a small, correct and readable solution.
`SPEC.md` is the source of truth. Read it before any change.

## Stack
- BACKEND: Python 3.11+, FastAPI, SQLite, local file storage, pytest.
- FRONTEND: plain HTML, CSS and JavaScript. No Node.js, no build step, no
  libraries. FastAPI serves these files.
Ask before adding any other dependency.

## Layout
- BACKEND/app/main.py: app setup
- BACKEND/app/routes/: HTTP only (parse input, call a service, map errors)
- BACKEND/app/services/: business rules
- BACKEND/app/db.py, schema.sql: database access and schema
- BACKEND/app/storage.py: file storage
- BACKEND/tests/
- FRONTEND/index.html, app.js, style.css

The frontend talks to the backend only through the API in SPEC.md, on the same
origin. Business rules live in the backend; the UI only reflects them.

## How to work
- Implement one step from SPEC.md section 9 at a time, then stop.
- Before coding, give a short plan.
- Do not add features outside SPEC.md. If it is unclear or contradictory, ask.
- After each step, report what changed, why, test results and open issues.
- Do not commit; the developer reviews the diff first.

## Code rules
- Prefer simple code over abstractions. Use type hints.
- Use parameterized SQL only.
- Lock acquisition is a single conditional UPDATE, not read-then-write.
- Check lock ownership in the same transaction as the write it protects.
- Version content is immutable.
- Stream uploads to a temporary file, then move it. Clean up on failure.
- Never build a path from a user-supplied filename.

## Tests
- Every rule in SPEC.md section 5 has a test, including the failure case.
- Test concurrent check-out with real parallel requests or connections.
- Tests use a temporary database and storage directory.
- Before reporting a step as done, run `pytest` in BACKEND. Never weaken or skip a test
  to make it pass.

## Done
All tests pass and README.md explains setup and run from a clean clone.
