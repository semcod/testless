# Ticket 17168: Upgrade locked goal to 2.2.14 in uv.lock (PLF-17178)

- **ID**: ticket-17168
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-22
- **Planfile**: PLF-17178

## Goal and scope

Upgrade `goal` from `2.2.1` to `2.2.14` in `uv.lock` via `uv lock --upgrade-package goal==2.2.14` to restore the `internal-dependency-freshness` workflow check (`goal dependencies --catalog .github/internal-dependencies.json --check`).

## Acceptance criteria

- [x] AC-01: `uv.lock` pins `goal==2.2.14` and `goal dependencies --catalog .github/internal-dependencies.json --check` reports `"fresh": true`.
- [x] AC-02: Locked `pytest` suite and `./project/governance-check.sh` pass cleanly.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
