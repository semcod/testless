# Ticket 17169: Add errors catalog and enable Planfile enqueue_on_done (PLF-17179)

- **ID**: ticket-17169
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-22
- **Planfile**: PLF-17179

## Goal and scope

Resolve `wellman check` errors on `semcod/testless` `main`:
1. `GOV-LOGS-MISSING` (committed in this PR): add inline consumer error catalog `errors/README.md` (`SEMCOD-TL-001`..`SEMCOD-TL-003`).
2. `GOV-PLANFILE-SYNC-002` (operational local primary change, because `.planfile/` is gitignored): set `integrations.github.sync.enqueue_on_done: true` in `.planfile/integrations.oql.planfile.yaml`.

## Acceptance criteria

- [x] AC-01: `wellmanifest/docs` `check.py`, `wellman check` (0 errors on main), `./project/governance-check.sh`, and locked `pytest` pass cleanly.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
