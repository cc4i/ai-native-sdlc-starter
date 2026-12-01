---
slug: sdlc-codahive-graduation
kind: plan
status: shipped
parent: docs/specs/2026-11-30-sdlc-codahive-graduation-design.md
shipped: c3b471d
---

# Plan (Phase 4): SDLC Chain Anti-Bypass Hardening

**Linked Spec**: [2026-11-30-sdlc-codahive-graduation-design.md](../specs/2026-11-30-sdlc-codahive-graduation-design.md)  
**Author**: Antigravity Architect  
**Date**: 2026-12-01  
**Status**: Shipped (`c3b471d`)  

---

## 1. Scope & Strategy

- **Objective**: Close all SDLC-chain bypass loopholes discovered during clone/bootstrap auditing AND add a **Hard Confirm for Design** gate before moving from Stage 2 (`docs/specs/`) to Stage 3 (`docs/plans/`) or code: new design specs must start at `status: draft`, and no plan creation or code edit is allowed while any design spec sits at `status: draft` (or while a plan's parent spec is not `approved`). Also close zero-YAML-plan cold-start bypass, historical-artifact count bypass in `.githooks/pre-commit` and CI, inactive `.githooks` after `git clone` / `bootstrap.sh`, `--no-verify` and shell-write guard evasions, hardcoded `^src/` scope limits, and unbounded `000`–`999` legacy grandfathering.
- **Strategy**: Strict TDD (Red -> Green -> Refactor) in 3 execution groups. Keep all scripts pure Python 3.14 stdlib and zero `AST-004` silent exception swallows.
- **Estimated Execution Groups**: 3 sequential groups.

---

## 2. File Change Map

| Path | Change Type | Purpose / Description |
|---|---|---|
| `docs/specs/2026-11-30-sdlc-codahive-graduation-design.md` | Modify | Add anti-bypass hardening acceptance criteria (cold-start fail-closed, branch-delta plan check, `--no-verify` ban, bounded legacy ceiling, auto-activated hooks) |
| `sdlc-guard.json` | Modify | Add broad `code_prefixes` (`app/`, `backend/`, `frontend/`, `packages/`, `lib/`, `cmd/`, `pkg/`, `services/`), `require_plan_before_code: true`, and `legacy_max_number: 12` |
| `scripts/check_docs_chain.py` | Modify | Bound legacy grandfathering via `legacy_max_number` (default `12`, `-1` for new projects) and add `--require-plan-for-code` (`--staged` / `--base <ref>`) verifying branch/staged code diffs have an active or branch-shipped YAML plan |
| `scripts/agent_guard.py` | Modify | Fail closed when `docs/plans/` has zero YAML plans, require YAML front matter on newly created plans, block `git commit --no-verify`/`-n` and `git push --no-verify`, block shell file writes into `code_prefixes` without an active plan, and run `check_docs_chain.py --require-plan-for-code` on `git commit`, `git push`, and `gh pr create` |
| `.githooks/pre-commit`, `.github/workflows/artifact-integrity.yml`, `scripts/verify.sh` | Modify | Replace stale artifact counts with `check_docs_chain.py --require-plan-for-code`, and verify `core.hooksPath == .githooks` in local `verify.sh` runs |
| `bootstrap.sh`, `scripts/bootstrap.sh` | Modify | Auto-activate `git config core.hooksPath .githooks` after initial commits, set `legacy_max_number: -1` + broad `code_prefixes` in scaffolded `sdlc-guard.json`, and sync hardened scripts/hooks/CI cleanly |
| `README.md`, `ONBOARDING.md`, `docs/FEATURE-MAP.md`, `docs/plans/00-ROADMAP.md`, `docs/INDEX.md` | Modify | Add `make init` to Option B (`git clone`) instructions and document anti-bypass hardening controls |
| `tests/unit/test_check_docs_chain.py`, `tests/unit/test_agent_guard.py`, `tests/integration/test_bootstrap_e2e.py` | Modify | Add bidirectional Red->Green tests for every closed bypass vector |

---

## 3. Micro-Stepped Execution Groups

### Execution Group 1: Hardened `check_docs_chain.py` & `agent_guard.py` (TDD)
- [x] **Step 1.1 (Red)**: Add failing tests in `tests/unit/test_check_docs_chain.py` (bounded `legacy_max_number` rejecting `013-bypass.md` / `099-bypass.md`, any plan pointing at a `draft` spec rejected, `--require-plan-for-code --staged` and `--base main` failing when only historical shipped plans exist and passing with an active or branch-shipped plan) and `tests/unit/test_agent_guard.py` (Hard Confirm for Design: new spec must start at `status: draft` with YAML front matter, plan creation and code edits blocked while any spec is `draft` or parent spec is not `approved`, plus zero-YAML-plan cold-start deny on `src/` & `app/`, non-YAML new plan deny, `--no-verify`/`-n` deny + commit-message allow, shell redirect write deny/allow, `git commit` chain check). Verify tests fail.
- [x] **Step 1.2 (Green)**: Update `sdlc-guard.json`, `scripts/check_docs_chain.py`, and `scripts/agent_guard.py`. Verify unit tests and `AstSecurityCheckerTool` pass with zero findings.

### Execution Group 2: Wire `.githooks/pre-commit`, CI, `scripts/verify.sh`, & Clone Docs
- [x] **Step 2.1**: Replace stale file-count checks in `.githooks/pre-commit` and `.github/workflows/artifact-integrity.yml` with `scripts/check_docs_chain.py --require-plan-for-code`.
- [x] **Step 2.2**: Add local `core.hooksPath` check to `scripts/verify.sh` (non-CI checkouts) and add `make init` to `README.md` Option B and `ONBOARDING.md` Option B.

### Execution Group 3: Synchronize `bootstrap.sh` & End-to-End Verification (TDD)
- [x] **Step 3.1 (Red)**: Extend `tests/integration/test_bootstrap_e2e.py` to assert auto-activated `core.hooksPath == .githooks`, `legacy_max_number == -1`, cold-start `agent_guard.py` denial on `src/app.py` & `app/main.py`, and `.githooks/pre-commit` blocking an unplanned `src/` commit on a feature branch. Verify tests fail.
- [x] **Step 3.2 (Green)**: Update `bootstrap.sh`, sync byte-identical `scripts/bootstrap.sh`, update `docs/FEATURE-MAP.md` and `docs/plans/00-ROADMAP.md`, regenerate `docs/INDEX.md`, and run `make verify`, `make eval`, and `python3 -m src.cli review-pr --base origin/main`.
- [x] **Step 3.3 (Hardening)**: Close remaining `agent_guard.py` edge cases (fail closed when `docs/plans/` is absent, validate active plan `parent:` spec is `status: approved` on code edits and non-existent `parent:` on plan creation, and match attached-suffix `sed -i.bak`/`sed -i''` and multi-file `tee`).

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
|---|---|---|
| `--require-plan-for-code` blocks docs-only commits (such as stamping `status: shipped`) | High | Only trigger when staged or branch diff modifies files matching `code_prefixes`; docs-only diffs exit 0 cleanly |
| `verify.sh` `core.hooksPath` check breaks CI runners where Git hooks are unused | Medium | Skip `core.hooksPath` check when `$CI` or `$GITHUB_ACTIONS` is set; enforce only on local developer checkouts with `.git/` |
| Shell-write detection in `agent_guard.py` false-positives on read-only commands | Medium | Target explicit write operators (`>`, `>>`, `tee`, `sed -i`, `cp`, `mv`) writing to `code_prefixes` only when no active plan exists |

---

## 5. Proof of Correctness & Harness

- [x] **Command**: `make verify`, `make eval`, and `python3 -m src.cli review-pr --base origin/main` exit code 0.
- [x] **Anti-Bypass Proof**: Cold-start 0-plan edits, historical-only PR code diffs, `--no-verify` commits, non-`src/` (`app/`) code edits, and `013+` non-YAML plans are all deterministically blocked by unit and E2E tests.
- [x] **Bootstrap Parity**: `diff -q bootstrap.sh scripts/bootstrap.sh` exits 0 and bootstrapped repos auto-activate `.githooks`.
- [x] **Feature Map**: `docs/FEATURE-MAP.md` updated to reflect anti-bypass hardening controls.
- [x] **Zero Anti-Shortcuts**: Zero `TODO`, `FIXME`, stub implementations, or `AST-004` findings remain.
