---
slug: tidy-sdlc-layout-and-updater
kind: plan
status: shipped
shipped: 2219d1b
parent: docs/specs/2026-12-03-tidy-sdlc-layout-and-updater-design.md
---

# Plan: Tidy Bootstrapped SDLC Layout, Safe Repository Updater, and Optional Companion Plugin Convention

**Linked Spec**: [`docs/specs/2026-12-03-tidy-sdlc-layout-and-updater-design.md`](../specs/2026-12-03-tidy-sdlc-layout-and-updater-design.md)  
**Author**: Architect / Engineer Agent  
**Date**: 2026-12-03  
**Status**: Completed  

---

## 1. Scope & Strategy

- **Objective**: Deliver PR #1 with a tidy `.sdlc/` target repository layout (5 visible root files + untouched `scripts/`), opt-in `--tools` directive generation (Antigravity + Claude Code default), dual-layout script resolution (`.sdlc/` first, root fallback), a non-destructive backup-first `bootstrap.sh --update` / `make update-sdlc` engine, and a reusable Optional Companion Plugins registry convention.
- **Strategy**: Strict TDD across 5 sequential execution groups keeping `project-start`'s existing 130 tests and internal root layout intact while validating both tidy and legacy target repos end-to-end.
- **Estimated Execution Groups**: 5 groups.

---

## 2. File Change Map

| Path | Change Type | Purpose / Description |
| :--- | :--- | :--- |
| `docs/references/companion-plugins.md` | New | Canonical optional companion plugin registry (EGM + CodeGraph) |
| `docs/specs/README.md` | Modify | Add Rule 7 Optional Companion Plugins Convention |
| `scripts/agent_guard.py` | Modify | Dual-layout root detection, `.sdlc/guard.json` fallback, `.sdlc/scripts/` helper lookup |
| `scripts/check_docs_chain.py` | Modify | Dual-layout root detection and `.sdlc/guard.json` fallback |
| `scripts/check_feature_map.py` | Modify | Dual-layout root detection and `.sdlc/surface.json` fallback |
| `scripts/check_boundaries.py` | Modify | Dual-layout root detection and `.sdlc/boundaries.json` fallback |
| `scripts/verify_live_receipt.py` | Modify | Dual-layout root detection and `.sdlc/live-suites.json` fallback |
| `scripts/check-control-bands.py` | Modify | Dual-layout root detection and `.sdlc/bands.yaml` fallback |
| `scripts/check_agents_md.py` | Modify | Dual-layout root detection and `.sdlc/.backup/` path allowance |
| `scripts/generate_docs_index.py` | Modify | Dual-layout root detection |
| `scripts/check_affected_tests.py` | Modify | Dual-layout root detection |
| `scripts/audit_eval_integrity.py` | Modify | Dual-layout root detection |
| `scripts/validate_eval_graders.py` | Modify | Dual-layout root detection |
| `evals/run_evals.py` | Modify | Resolve `audit_eval_integrity.py` and `validate_eval_graders.py` in `.sdlc/scripts/` before `scripts/` |
| `scripts/verify.sh` | Modify | Dual-layout `ROOT_DIR`, `SDLC_SCRIPTS_DIR`, config fallback, syntax checks on `.sdlc/scripts/` |
| `scripts/check-artifacts.sh` | Modify | Dual-layout `ROOT_DIR` and sibling script resolution |
| `scripts/install-hooks.sh` | Modify | Dual-layout `ROOT_DIR` resolution |
| `scripts/new-intent.sh` | Modify | Dual-layout `ROOT_DIR` resolution |
| `.githooks/pre-commit` | Modify | Resolve `check_docs_chain.py` and `verify.sh` across `.sdlc/scripts/` and `scripts/` |
| `scripts/update-sdlc.sh` | New | Thin safe updater wrapper invoking `bootstrap.sh --update` |
| `bootstrap.sh` | Modify | Add tidy `.sdlc/` layout, `--tools`, companion reminders, `.sdlc/manifest.json`, and safe `--update` engine |
| `scripts/bootstrap.sh` | Modify | Byte-identical mirror of `bootstrap.sh` |
| `docs/FEATURE-MAP.md` | Modify | Document tidy `.sdlc/` layout, `--tools`, `make update-sdlc`, and `companion-plugins.md` |
| `tests/unit/test_sdlc_layout_resolution.py` | New | TDD unit suite for dual-layout root and config fallback resolution |
| `tests/unit/test_bootstrap_cli.py` | Modify | Unit tests for `--tools`, `--update`, `--dry-run`, `--interactive`, `update-sdlc.sh` |
| `tests/integration/test_bootstrap_e2e.py` | Modify | E2E tests for tidy 5-file layout, selective `--tools`, safe `--update`, backups, JSON advisories, legacy repo `--update` |

---

## 3. Micro-Stepped Execution Groups

### Execution Group 1: Track A - Optional Companion Plugins Convention
- [x] **Step 1.1**: Create `docs/references/companion-plugins.md` with standard schema, EGM (`google/elephant-goldfish-model`) multi-agent commands, and CodeGraph (`colbymchenry/codegraph`).
- [x] **Step 1.2**: Add Rule 7 (Optional Companion Plugins Convention) to `docs/specs/README.md`.

### Execution Group 2: Track B - Dual-Layout Root & Config Fallback (TDD)
- [x] **Step 2.1 (Red)**: Write `tests/unit/test_sdlc_layout_resolution.py` covering all 11 Python scripts, `evals/run_evals.py`, `agent_guard.py:_run_gate_script`, `check_agents_md.py`, and 4 Bash scripts in `.sdlc/scripts/` vs `scripts/`. Confirm failing before edits.
- [x] **Step 2.2 (Green)**: Implement `_resolve_repo_root` and `.sdlc/` config/helper fallback across all 11 Python scripts, `evals/run_evals.py`, 4 Bash scripts, and `.githooks/pre-commit`. Confirm `tests/unit/test_sdlc_layout_resolution.py` and `tests/unit/test_tools.py` pass with zero ruff/AST findings.

### Execution Group 3: Track C - `scripts/update-sdlc.sh` & Bootstrapper Tidy Layout + Safe `--update` Engine
- [x] **Step 3.1**: Create executable `scripts/update-sdlc.sh` wrapper with `--from`, `$SDLC_BOOTSTRAP_PATH`/`$SDLC_BOOTSTRAP_URL`, local `./bootstrap.sh`, and remote raw fallback.
- [x] **Step 3.2**: Update `bootstrap.sh` (`BOOTSTRAP_VERSION="2.0.0"`) with `--tools`, tidy `.sdlc/` layout emission (`docs/REVIEW.md`, `.sdlc/manifest.json`, `.sdlc/.backup/` gitignore, synced dual-layout scripts, Optional Companion Plugins README/banner), and inline Python `--update` engine (`--dry-run`, `--interactive`, `--force`, legacy layout preservation, JSON key advisories, `Makefile` `update-sdlc`).
- [x] **Step 3.3**: Sync `bootstrap.sh` to `scripts/bootstrap.sh` and confirm `cmp -s` and `bash -n`.

### Execution Group 4: Verification Tests & Feature Map
- [x] **Step 4.1 (Red/Green)**: Expand `tests/unit/test_bootstrap_cli.py` and `tests/integration/test_bootstrap_e2e.py` to test tidy 5-file root layout, `--tools`, `--update --dry-run`, default `--update`, `--update --interactive` non-TTY handling, `--update --force` managed-only protection, `make update-sdlc`, and legacy pre-manifest repo `--update`.
- [x] **Step 4.2**: Update `docs/FEATURE-MAP.md` Sections 3 and 4 for all new surface flags, files, and targets.

### Execution Group 5: Verification, Commit & Shipped Stamp
- [x] **Step 5.1**: Run `cmp -s bootstrap.sh scripts/bootstrap.sh`, `make verify`, `make eval`, `python3 scripts/check_docs_chain.py --require-plan-for-code --base main`, and `python3 -m src.cli review-pr --base main` (must report `PASS`).
- [x] **Step 5.2**: Commit implementation changes explicitly (`git add -- ...`), capture short SHA, stamp this plan `status: shipped` with `shipped: <sha>`, update `docs/FEATURE-MAP.md` commit stamp and `docs/INDEX.md`, verify green, and commit shipped stamp.

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| Depth-2 `.sdlc/scripts/` script resolves wrong root | High | Standardized `_resolve_repo_root` across all 11 Python scripts and 5 Bash scripts tested in `test_sdlc_layout_resolution.py` |
| `bootstrap.sh --update` overwrites customized configs or directives | High | Enforce strict `managed` vs `user-owned` matrix, backup to `.sdlc/.backup/<timestamp>/` before writing, and protect `user-owned` files even under `--force` |
| AST checker rejects bare exception swallow or eval | Medium | Handle file/JSON errors cleanly without `except: pass`, `eval()`, or `exec()`; verify with `tests/unit/test_tools.py` |
| Legacy root repo gets broken mixed layout on `--update` | High | Auto-detect `layout: "legacy"` before staging and keep legacy script/config paths intact |

---

## 5. Proof of Correctness & Harness

- [x] **Sync**: `cmp -s bootstrap.sh scripts/bootstrap.sh` and `bash -n bootstrap.sh && bash -n scripts/update-sdlc.sh` exit 0.
- [x] **Verify**: `make verify` exits code 0 (`ruff check .`, docs chain, index, directive checks, boundaries, feature map, unit + E2E suite).
- [x] **Eval**: `make eval` exits code 0 (5/5 evals, SHA-256 manifest, reference + mutant graders).
- [x] **PR Review Gate**: `python3 -m src.cli review-pr --base main` reports `Verdict: PASS`.
- [x] **Traceability**: `python3 scripts/check_docs_chain.py --require-plan-for-code --base main` exits code 0.
