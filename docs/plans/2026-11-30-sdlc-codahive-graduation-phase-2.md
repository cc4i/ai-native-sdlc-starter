---
slug: sdlc-codahive-graduation
kind: plan
status: shipped
parent: docs/specs/2026-11-30-sdlc-codahive-graduation-design.md
shipped: ece1225
---

# Plan (Phase 2): Tier 2 Configurable Controls & Operational Recipes

**Linked Spec**: [2026-11-30-sdlc-codahive-graduation-design.md](../specs/2026-11-30-sdlc-codahive-graduation-design.md)  
**Author**: Antigravity Architect  
**Date**: 2026-11-30  
**Status**: Shipped (`ece1225`)  

---

## 1. Scope & Strategy

- **Objective**: Implement all 5 Tier 2 configurable SDLC controls and operational patterns: `docs/FEATURE-MAP.md` + config-driven `scripts/check_feature_map.py`, monotonic `scripts/mypy_ratchet.py`, config-driven AST `scripts/check_affected_tests.py`, config-driven AST `scripts/check_boundaries.py`, and operational recipes (spec-amendment-on-removal, `.env.example` parity template, concurrent test-DB `flock` recipe, and CI hardening).
- **Strategy**: Strict TDD (Red -> Green -> Refactor) in 5 execution groups after Phase 1 is complete. All scripts remain pure Python 3.14 stdlib and read declarative JSON configs (`sdlc-surface.json`, `boundaries.json`) so zero project-specific paths are hardcoded.
- **Estimated Execution Groups**: 5 sequential groups.

---

## 2. File Change Map

| Path | Change Type | Purpose / Description |
|---|---|---|
| `sdlc-surface.json` | New | Declarative feature-surface trigger config (`registry_triggers`, `surface_dir_triggers`, `map_path`) |
| `docs/FEATURE-MAP.md` | New | Living product surface inventory for `project-start` with `Verified against <sha> (<date>)` stamp |
| `scripts/check_feature_map.py` | New | Config-driven surface diff gate with native `%(trailers:...)` `Feature-map: none - <reason>` waiver and exit `1` vs `3` split |
| `tests/unit/test_check_feature_map.py` | New | Bidirectional unit tests in isolated git temp repos (registry edit, surface add/delete, test exclusion, valid/bare waivers, case-exactness, exit `1` vs `3`) |
| `scripts/agent_guard.py`, `scripts/check_docs_chain.py` | Modify | Wire `check_feature_map.py` into `gh pr create` hook (blocking on exit `1` only) and require shipped plans dated >= feature-map adoption date to account for `docs/FEATURE-MAP.md` |
| `scripts/mypy_ratchet.py` | New | Generic monotonic `file\terror-code` mypy baseline ratchet (`--baseline`, `--update`) |
| `tests/unit/test_mypy_ratchet.py` | New | Bidirectional tests (zero new errors pass, new error fails, message phrasing change ignored, fixed error notice, `--update` writes sorted JSON) |
| `scripts/check_affected_tests.py` | New | Config-driven AST affected test discovery for Python (`src/` + `tests/`) and optional TypeScript reverse-import graphs (`--dry-run`, `--working-tree`) |
| `tests/unit/test_check_affected_tests.py` | New | Unit tests covering Python `git diff -U0` AST symbol matching and TS reverse-import BFS discovery |
| `boundaries.json` | New | Declarative Python architectural layer boundary config and monotonic allowlist |
| `scripts/check_boundaries.py` | New | Pure-stdlib Python AST import boundary checker (`--check`) enforcing zero new forbidden cross-layer imports |
| `tests/unit/test_check_boundaries.py` | New | Bidirectional tests (clean imports pass, forbidden absolute/relative import fails, monotonic allowlist shrinks cleanly) |
| `docs/plans/README.md` | Modify | Document spec-amendment-on-removal rule, hard pause contract, dropped-task idiom, and feature-map accounting rule |
| `docs/references/operational-recipes.md` | New | Reusable templates & patterns: bidirectional `.env.example` parity test, concurrent test-DB `flock` lock helper, and offline CI fake-ADC / dummy-key pattern |
| `.github/dependabot.yml` | New | Automated monthly GitHub Actions & pip/uv dependency updates |
| `.github/workflows/artifact-integrity.yml`, `scripts/verify.sh`, `Makefile` | Modify | Add concurrency cancel-in-progress, least-privilege `contents: read`, commit-SHA pinned third-party Actions, and Tier 2 gate invocations |

---

## 3. Micro-Stepped Execution Groups

### Execution Group 1: Feature Map & Config-Driven Surface Diff Gate (TDD)
- [x] **Step 1.1 (Red)**: Write `tests/unit/test_check_feature_map.py` covering registry edits, surface directory adds/deletes, test-file exclusions, working-tree uncommitted creation preservation (`A` not downgraded to `M`), native git-trailer waiver parsing (rejecting bare `Feature-map: none` and body code-block examples), case-exact map checks, and exit `1` vs `3` separation. Verify tests fail.
- [x] **Step 1.2 (Green)**: Create `sdlc-surface.json`, author initial `docs/FEATURE-MAP.md` stamped against `HEAD`, implement `scripts/check_feature_map.py`, wire `gh pr create` exit-`1` blocking into `scripts/agent_guard.py`, and add shipped-plan `docs/FEATURE-MAP.md` accounting to `scripts/check_docs_chain.py`.
- [x] **Step 1.3 (Verify)**: Run `python3 scripts/check_feature_map.py` and `make verify`.

### Execution Group 2: Monotonic `mypy` Ratchet (TDD)
- [x] **Step 2.1 (Red)**: Write `tests/unit/test_mypy_ratchet.py` verifying parsing of `file:line: error: msg [code]`, line/message invariance (cache phrasing resilience), new-error failure, count increase detection, and `--update` baseline tightening. Verify tests fail.
- [x] **Step 2.2 (Green)**: Implement `scripts/mypy_ratchet.py`.
- [x] **Step 2.3 (Verify)**: Run `make verify`.

### Execution Group 3: Config-Driven AST Affected Test Runner (TDD)
- [x] **Step 3.1 (Red)**: Write `tests/unit/test_check_affected_tests.py` testing `git diff -U0` hunk parsing, Python AST function/class/global extraction, matching `tests/` files referencing changed symbols, and TypeScript reverse-import BFS discovery. Verify tests fail.
- [x] **Step 3.2 (Green)**: Implement `scripts/check_affected_tests.py` with default `src/` + `tests/` layout plus optional workspace config support, `--dry-run`, and `--working-tree`.
- [x] **Step 3.3 (Verify)**: Run `python3 scripts/check_affected_tests.py --dry-run --working-tree` and `make verify`.

### Execution Group 4: Config-Driven AST Architectural Boundary Ratchet (TDD)
- [x] **Step 4.1 (Red)**: Write `tests/unit/test_check_boundaries.py` verifying absolute imports, relative `from ..` imports, forbidden layer crossings, and monotonic allowlist ratcheting. Verify tests fail.
- [x] **Step 4.2 (Green)**: Create `boundaries.json` (enforcing clean separation such as `src/tools` not importing `src/cli`) and implement `scripts/check_boundaries.py --check`.
- [x] **Step 4.3 (Verify)**: Run `python3 scripts/check_boundaries.py --check` and `make verify`.

### Execution Group 5: Operational Recipes, CI Hardening & Verification
- [x] **Step 5.1**: Update `docs/plans/README.md` with the spec-amendment-on-removal rule and hard-pause / feature-map contracts.
- [x] **Step 5.2**: Author `docs/references/operational-recipes.md` containing the reusable `.env.example` bidirectional parity test recipe, `flock` test-DB locking helper, and offline CI dummy-key / fake-ADC pattern.
- [x] **Step 5.3**: Add `.github/dependabot.yml`, harden `.github/workflows/artifact-integrity.yml` (`concurrency`, `permissions: contents: read`, Tier 2 gates), and wire `check_feature_map.py` + `check_boundaries.py --check` into `scripts/verify.sh` and `Makefile`.
- [x] **Step 5.4**: Update `docs/FEATURE-MAP.md` to reflect all Phase 1 and Phase 2 commands/gates, regenerate `docs/INDEX.md`, and run `make verify && make eval`.

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
|---|---|---|
| `check_feature_map.py` blocks unrelated PRs on shallow clones | High | Degrade stamp verification gracefully on shallow clones and exit `3` (CI-only) rather than `1` when the map file itself has a defect |
| `check_affected_tests.py` misses newly added or broad config files | Medium | Always include modified test files directly and fall back to full test suite when broad config files (`pyproject.toml`, `package.json`, `conftest.py`) change |
| `boundaries.json` breaks existing `project-start` imports | Medium | Inspect `src/` imports before authoring rules and confirm `check_boundaries.py --check` exits `0` with empty `allowlist` |

---

## 5. Proof of Correctness & Harness

- [x] **Command**: `make verify` and `make eval` exit code 0.
- [x] **Gates**: `check_feature_map.py`, `check_boundaries.py --check`, `check_affected_tests.py --dry-run`, and `mypy_ratchet.py` self-tests all pass.
- [x] **Feature Map**: `docs/FEATURE-MAP.md` is created, stamped against a valid commit, and passes `check_feature_map.py`.
- [x] **Zero Anti-Shortcuts**: No `TODO`, `FIXME`, or stub implementations remain.
