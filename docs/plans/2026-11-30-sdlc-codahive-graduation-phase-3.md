---
slug: sdlc-codahive-graduation
kind: plan
status: shipped
parent: docs/specs/2026-11-30-sdlc-codahive-graduation-design.md
shipped: a8f3d74
---

# Plan (Phase 3): Tier 3 Opt-In Addons & Standalone `bootstrap.sh` Packaging

**Linked Spec**: [2026-11-30-sdlc-codahive-graduation-design.md](../specs/2026-11-30-sdlc-codahive-graduation-design.md)  
**Author**: Antigravity Architect  
**Date**: 2026-11-30  
**Status**: Shipped (`a8f3d74`)  

---

## 1. Scope & Strategy

- **Objective**: Implement both opt-in Tier 3 governance addons (cryptographic live verification receipt verifier + static coverage audit blueprint, and eval SHA-256 lock / anti-contamination / planted-mutant grader validation) and synchronize `bootstrap.sh` + `scripts/bootstrap.sh` so Tiers 1-2 install by default and Tier 3 activates via `--with-live-gate` and `--with-eval-integrity`.
- **Strategy**: Strict TDD (Red -> Green -> Refactor) in 4 execution groups after Phase 2 is complete. Validate bootstrapped outputs end-to-end inside `tempfile.TemporaryDirectory()` for both default and opt-in flag combinations.
- **Estimated Execution Groups**: 4 sequential groups.

---

## 2. File Change Map

| Path | Change Type | Purpose / Description |
|---|---|---|
| `scripts/verify_live_receipt.py` | New | Generic opt-in `schema_version: 2` cryptographic live verification receipt minter & verifier driven by `live-suites.json` (per-suite `input_sha256` dependency-closure hashing, rejects `--allow-simulated-fallback` with exit `2`) |
| `scripts/audit_live_coverage_template.py` | New | Opt-in static route / OpenAPI / UI-anchor coverage audit template for web projects |
| `docs/templates/live-suites.template.json` | New | Starter `live-suites.json` config template scaffolded by `--with-live-gate` |
| `tests/unit/test_verify_live_receipt.py` | New | Bidirectional tests (valid mint + verify, unrelated doc edit preserves pass, runtime file edit invalidates suite, forged receipt rejected, simulated fallback rejected with exit `2`) |
| `scripts/agent_guard.py` | Modify | Support opt-in `enable_live_receipt_gate` from `sdlc-guard.json` blocking direct receipt tampering and `status: shipped` without valid receipt |
| `scripts/audit_eval_integrity.py` | New | Generic SHA-256 dataset lock, held-out contamination token scanner, and saturation detector driven by `evals/manifest.json` |
| `scripts/validate_eval_graders.py` | New | Grader meta-validation gate verifying 100% pass on reference cases and 100% catch rate on planted-fault mutants |
| `evals/manifest.json` | New | SHA-256 locked manifest for `evals/eval-config.json` with anti-contamination scan dirs |
| `tests/unit/test_eval_integrity_and_graders.py` | New | Bidirectional tests (clean manifest passes, hash drift fails, planted contamination token fails, mutant caught passes, weakened grader letting mutant pass fails) |
| `evals/run_evals.py` | Modify | Optionally invoke integrity & grader checks when `evals/manifest.json` is present |
| `bootstrap.sh`, `scripts/bootstrap.sh` | Modify | Scaffold Tiers 1-2 by default; add `--with-live-gate` and `--with-eval-integrity` flags scaffolding Tier 3 addons; maintain byte-identical parity between both files |
| `tests/integration/test_bootstrap_e2e.py` | New | End-to-end bootstrap tests in `tempfile.TemporaryDirectory()` running `make verify && make eval` on default and `--with-live-gate --with-eval-integrity` scaffolds |
| `README.md`, `ONBOARDING.md`, `docs/FEATURE-MAP.md`, `docs/plans/00-ROADMAP.md`, `docs/INDEX.md` | Modify | Document Tiers 1-3 controls, `bootstrap.sh` flags, and update roadmap/feature map/index |

---

## 3. Micro-Stepped Execution Groups

### Execution Group 1: Opt-In Cryptographic Live Receipt Verifier (TDD)
- [x] **Step 1.1 (Red)**: Write `tests/unit/test_verify_live_receipt.py` verifying `schema_version: 2` HMAC/nonce receipt minting, per-suite `input_sha256` stability across non-runtime edits, immediate invalidation on runtime edits, forgery detection, rejection of `--allow-simulated-fallback` with exit `2`, and `agent_guard.py` receipt-tamper blocking when `enable_live_receipt_gate: true`. Verify tests fail.
- [x] **Step 1.2 (Green)**: Implement `scripts/verify_live_receipt.py`, `scripts/audit_live_coverage_template.py`, `docs/templates/live-suites.template.json`, and opt-in receipt enforcement in `scripts/agent_guard.py`.
- [x] **Step 1.3 (Verify)**: Run `make verify`.

### Execution Group 2: Opt-In Eval Integrity & Grader Meta-Validation (TDD)
- [x] **Step 2.1 (Red)**: Write `tests/unit/test_eval_integrity_and_graders.py` verifying SHA-256 dataset lock checks, held-out contamination token detection across `scan_dirs`, saturation flagging, reference-case 100% pass, and planted-fault mutant 100% catch rate. Verify tests fail.
- [x] **Step 2.2 (Green)**: Implement `scripts/audit_eval_integrity.py`, `scripts/validate_eval_graders.py`, create `evals/manifest.json` locked to `evals/eval-config.json`, and integrate with `evals/run_evals.py`.
- [x] **Step 2.3 (Verify)**: Run `python3 scripts/audit_eval_integrity.py`, `python3 scripts/validate_eval_graders.py`, and `make eval`.

### Execution Group 3: Synchronized `bootstrap.sh` Packaging (Tiers 1-2 Default + Tier 3 Opt-In) (TDD)
- [x] **Step 3.1 (Red)**: Write `tests/integration/test_bootstrap_e2e.py` executing `bootstrap.sh` into temp directories for (a) default Python scaffold, (b) default TypeScript scaffold, and (c) `--with-live-gate --with-eval-integrity` scaffold, asserting required files, byte-identical `bootstrap.sh` vs `scripts/bootstrap.sh`, and passing `make verify && make eval` inside each temp project. Verify tests fail.
- [x] **Step 3.2 (Green)**: Update `bootstrap.sh` to install Tiers 1-2 by default (dual-harness guard, `.claude/settings.json`, YAML templates, `check_docs_chain.py`, `generate_docs_index.py`, `check_agents_md.py`, `lessons.md`, `verifier.md`, `tdd` skill, `.gitignore` `.claude/*` split, `FEATURE-MAP.md` + `check_feature_map.py`, `mypy_ratchet.py`, `check_affected_tests.py`, `check_boundaries.py`), add `--with-live-gate` and `--with-eval-integrity` flags for Tier 3, and copy to `scripts/bootstrap.sh`.
- [x] **Step 3.3 (Verify)**: Run `uv run pytest tests/integration/test_bootstrap_e2e.py -v` and `diff -q bootstrap.sh scripts/bootstrap.sh`.

### Execution Group 4: Documentation Alignment & Final End-to-End Verification
- [x] **Step 4.1**: Update `README.md` (preserving `test_readme_cleanliness.py` invariants: badges, `ONBOARDING.md` link, zero ASCII tree), `ONBOARDING.md`, `docs/plans/00-ROADMAP.md`, and `docs/FEATURE-MAP.md` with all Tier 1-3 controls and bootstrap flags.
- [x] **Step 4.2**: Regenerate `docs/INDEX.md` (`python3 scripts/generate_docs_index.py`).
- [x] **Step 4.3**: Run full verification suite: `make verify`, `make eval`, `python3 scripts/check_docs_chain.py`, `python3 scripts/generate_docs_index.py --check`, `python3 scripts/check_agents_md.py`, `python3 scripts/check_feature_map.py`, `python3 scripts/check_boundaries.py --check`, `python3 scripts/audit_eval_integrity.py`, and `python3 scripts/validate_eval_graders.py`.

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
|---|---|---|
| `bootstrap.sh` grows large and drifts from `scripts/bootstrap.sh` or repo scripts | High | Enforce byte-identical `bootstrap.sh` == `scripts/bootstrap.sh` and live temp-dir `make verify && make eval` in `tests/integration/test_bootstrap_e2e.py` |
| Opt-in Tier 3 flags pollute minimal non-web / non-AI projects | Medium | Keep `enable_live_receipt_gate: false` and omit `live-suites.json` / `evals/manifest.json` unless `--with-live-gate` or `--with-eval-integrity` is explicitly passed |
| `evals/manifest.json` breaks whenever `evals/eval-config.json` is edited legitimately | Medium | Add `--update-manifest` flag to `scripts/audit_eval_integrity.py` so hash updates are explicit and visible in PR review |

---

## 5. Proof of Correctness & Harness

- [x] **Command**: `make verify` and `make eval` exit code 0.
- [x] **Tier 3 Gates**: `scripts/verify_live_receipt.py` tests, `scripts/audit_eval_integrity.py`, and `scripts/validate_eval_graders.py` all exit code 0.
- [x] **Bootstrap Parity**: `tests/integration/test_bootstrap_e2e.py` passes for default and `--with-live-gate --with-eval-integrity` modes, and `diff -q bootstrap.sh scripts/bootstrap.sh` exits 0.
- [x] **Feature Map**: `docs/FEATURE-MAP.md` updated for Tier 3 scripts and `bootstrap.sh` flags.
- [x] **Zero Anti-Shortcuts**: No `TODO`, `FIXME`, or stub implementations remain.
