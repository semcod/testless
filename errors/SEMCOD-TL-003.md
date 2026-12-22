# `SEMCOD-TL-003`: Source AST or Coverage Artifact Parse Failure

## Cause
`testless` encountered a `SyntaxError`, `UnicodeDecodeError`, `OSError`, or malformed JSON while scanning test/source files or loading a `coverage.json` artifact (`files` object missing or unreadable).

## Fix
Regenerate the coverage artifact cleanly (`pytest --cov --cov-context=test --cov-report=json`) and repair or exclude broken/non-UTF-8 source files before re-running `testless scan`.
