# `SEMCOD-TL-002`: Pytest Collection or Coverage Run Failure

## Cause
`testless.collect.pytest_runner.PytestRunError` was raised or `testless.cli` exited non-zero because `pytest` failed to execute, could not collect test nodes, or did not produce expected per-test coverage contexts.

## Fix
Run the target project's virtualenv (`uv run --no-sync python -m pytest -q`) to inspect collection/import errors, verify `pytest-cov` and test dependencies are installed, and retry collection against a clean test directory.
