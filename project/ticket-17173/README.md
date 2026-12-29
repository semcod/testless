# Ticket 17173: Add closed Draft 2020-12 outputSchema contracts for all six DockURI v1 operations

- **ID**: ticket-17173
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29

## Goal and scope

Add closed Draft 2020-12 `outputSchema` contracts for all six operations in `src/dockuri.json` (`additionalProperties: false` on every object/item schema, numeric `[0, 1]` bounds, without modifying runtime code under `src/testless/` or granting execution authority) and verify all six live outputs with conformance + negative rejection tests in `tests/test_dockuri_manifest.py`.

## Acceptance criteria

- [x] AC-01: `python3 -m json.tool src/dockuri.json >/dev/null` passed (`JSON OK`).
- [x] AC-02: `ruff check tests/test_dockuri_manifest.py` passed (`All checks passed!`) and `PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 pytest -q tests/test_dockuri_manifest.py tests/test_dead_tests.py tests/test_duplicate_tests.py tests/test_models.py` passed (`22 passed in 0.69s`, `3/3` in `test_dockuri_manifest.py` with live `jsonschema` Draft 2020-12 validation).
- [x] AC-03: `./project/governance-check.sh` passed (`GOV-PASS: passed (0 errors, 1 warnings)` pre-existing `GOV-WORKSTREAM-005`), `wellman check` reported `0` errors (`5` pre-existing warnings), and `GOV-PATH-001` returned `0` matches.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 52/100 |
| Complexity | M |
| Estimated effort | 51 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
