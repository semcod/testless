# `SEMCOD-TL-001`: Query, Scope, or Coverage Input Validation Refusal

## Cause
`testless.ask` raised `ValidationError` because a natural-language query or option failed validation (empty prompt, forbidden characters, compound multi-action or mutating request, ambiguous intent, invalid `limit`/`min_overlap`, missing `coverage_json`, or a target path escaping `scope_root`).

## Fix
Supply a single bounded read-only query or use explicit CLI subcommands (`testless scan`, `testless planfiles`), ensure `scope_root` and `source_dirs` exist within the repository boundary, and pass valid numeric bounds and a readable `--coverage-json` artifact.
