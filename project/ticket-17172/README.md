# Ticket 17172: Add read-only DockURI v1 catalog and live conformance tests for testless

- **ID**: ticket-17172
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29

## Goal and scope

Add a closed, pure/read-only DockURI v1 catalog (`src/dockuri.json`) exposing six existing
Testless functions (`operation_catalog`, `match_intent`, `load_config`, `find_dead_tests`,
`find_duplicates`, and `render_smoke_test`) with zero-skip Python 3.11+-compatible live
conformance tests (`tests/test_dockuri_manifest.py`).

No existing runtime modules, CLI entrypoints, or execution authorities are changed.

## Acceptance criteria

- [x] AC-1: `src/dockuri.json` declares `wellmanifest.dockuri/manifest/v1`, `authority: "catalog_only_no_execution_grant"`, `grants_execution_authority: false`, closed `inputSchema` objects, and only `pure`/`read` effects.
- [x] AC-2: All six `runtimeRef` entries resolve under `src/testless/` and execute live positive and negative conformance checks with zero skips.
- [ ] AC-3: `pytest`, `ruff`, `./project/governance-check.sh`, `wellman check`, and CoTutorial `fleet-check` pass, and independent Validator approves and merges the PR.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
