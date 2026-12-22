# Error Runbooks (`testless`)

Index of error diagnostics and remediation guides for `semcod/testless` in accordance with `wellmanifest/logs`.

| Code | Component | Summary | Remediation |
| --- | --- | --- | --- |
| `SEMCOD-TL-001` | `testless.ask` | Query, scope, or coverage input validation refusal (`ValidationError`: empty prompt, compound/mutating request, ambiguous intent, invalid `limit`/`min_overlap`, missing `coverage_json`, or `scope_root` escape) | Supply a single bounded read-only query or use explicit CLI subcommands (`testless scan`, `testless planfiles`) with valid paths inside `scope_root` |
| `SEMCOD-TL-002` | `testless.collect.pytest_runner` | Pytest collection or per-test coverage execution failure (`PytestRunError`) | Run `uv run --no-sync python -m pytest -q` inside the target repository virtualenv to resolve collection/import errors and ensure `pytest-cov` is available |
| `SEMCOD-TL-003` | `testless.analyze` / coverage loader | Source AST parse failure (`SyntaxError`, `UnicodeDecodeError`) or malformed `coverage.json` artifact (`files` object missing or unreadable) | Regenerate coverage data cleanly (`pytest --cov --cov-context=test --cov-report=json`) and fix broken/non-UTF-8 source files |
