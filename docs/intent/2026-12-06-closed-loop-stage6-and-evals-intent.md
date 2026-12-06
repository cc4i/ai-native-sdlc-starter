---
slug: closed-loop-stage6-and-evals
kind: intent
status: accepted
date: 2026-12-06
owner: product-owner
---

# Intent: Closed-Loop Stage 6 Operations, Hardened Verification Receipts, Behavioral Evals & Spec-Code Drift Detection

**Slug**: `closed-loop-stage6-and-evals`  
**Author**: Phase 6 Architect (`p6-architect`)  
**Date**: 2026-12-06  
**Status**: Accepted  

---

## 1. Problem Statement

Phases 1–5 established artifact-chain enforcement, hardened guards, multi-tool skill surfaces, stack-native bootstraps, and the installable AI review engine. Four empirical gaps remain open in the final Stage 6 feedback loop and offline quality harnesses on the current repository baseline (`1249e05`):

1. **Fragmented and non-operational Stage 6 control bands**: The root control-band configuration uses a list-based schema with `defaults.sigma` (`log: 1.0`, `diagnose: 2.0`, `act: 3.0`), whereas the bootstrap template uses an incompatible dictionary-based schema lacking `defaults.sigma`. Neither the statistical band evaluator honors `defaults.sigma` nor does the Stage 6 CLI runner parse the configuration dynamically, ingest real JSON/CSV telemetry series, or draft Stage 1 incident intents on threshold breach.
2. **Unbounded live verification receipts and key/timeout hygiene**: The live verification receipt helper writes its HMAC secret under a path without rejecting repository-tracked or overly permissive key files, does not enforce a maximum receipt lifetime (`max_age_hours`) or reject future-skewed timestamps, and runs live verification suites without per-suite execution timeouts.
3. **Static-only evaluation harness**: Existing evaluation configurations declare `must_contain` and `must_not_contain` assertions that the evaluation runner ignores, leaving broken expectations undetected. Evaluation runs test only static document presence rather than behavioral correctness, do not persist `evals/last-results.json` for saturation tracking (and ignore configurations lack `evals/last-results.json`, risking a dirty git working tree), and ship an empty `forbidden_tokens` anti-contamination list.
4. **No deterministic Stage 6 spec-vs-code drift audit command**: Maintainers and the Stage 6 `drift-report` skill lack a deterministic CLI command to audit approved specifications and active/shipped plans against code prefixes and architectural layer boundaries in both human-readable Markdown and machine-readable JSON formats.

---

## 2. Target Users & Success Outcome

### Target Users
- **Maintainers & Coding Agents** running Stage 6 maintenance audits, CI checks, and offline regression evaluations in the starter repository.
- **Downstream Adopters** using repositories provisioned or updated via `bootstrap.sh`, including Python 3.9 stock CI environments without external runtime dependencies.

### Measurable Success Outcomes
- **Outcome 1 (Unified Operational Control Bands)**: Root and bootstrapped `bands.yaml` share one canonical schema while keeping legacy customized configurations functional; statistical evaluation honors `defaults.sigma` and per-metric overrides with strict bounds validation; and the Stage 6 control-band runner ingests JSON and CSV series via `--input` and safely creates a non-clobbering Stage 1 incident intent draft when `--draft-incident` runs on an `ACT` breach.
- **Outcome 2 (Hardened Live Verification Receipts)**: Live receipt generation and verification enforce guarded HMAC key paths (supporting explicit external key-file paths while rejecting tracked, symlinked, or world/group-readable keys), reject expired or future-skewed receipt timestamps against `max_age_hours`, and bound suite runs with explicit timeouts—remaining pure Python 3.9+ stdlib and compatible with existing unit and end-to-end bootstrap workflows.
- **Outcome 3 (Behavioral, Clean-Tree Evals)**: Evaluation execution enforces `must_contain` and `must_not_contain` assertions, runs real behavioral checks across core enforcement workflows, persists `evals/last-results.json` cleanly while keeping `git status --porcelain` empty via ignore rules, enforces non-empty anti-contamination tokens, updates SHA-256 dataset locks, and executes reliably on both full and Python 3.9+ bootstrapped setups.
- **Outcome 4 (Deterministic Spec-vs-Code Drift CLI)**: A dedicated `ai-sdlc drift` CLI subcommand detects missing declared spec targets, untraced code modules under configured `code_prefixes`, unreferenced approved specs, and architectural boundary violations in Markdown and `--json` output with strict mode exit signaling and zero new type-check errors, integrated cleanly into `drift-report`, `Makefile`, `AGENTS.md`, and `docs/FEATURE-MAP.md`.

---

## 3. Scope & Non-Goals (Out of Scope)

### In Scope
- Unifying root and bootstrapped `bands.yaml` schemas with backward-compatible legacy parsing, honoring `defaults.sigma` with bounds validation, and adding dynamic parsing, `--input` (JSON/CSV), and `--draft-incident` to the control-band runner.
- Hardening live receipt HMAC key resolution/permissions, `max_age_hours` TTL and future clock-skew enforcement (including guard integration), and per-suite timeouts during receipt minting.
- Upgrading the evaluation harness and manifest locks (root and bootstrap templates) to enforce `must_contain`/`must_not_contain`, execute behavioral verification fixtures, persist gitignored run history, and enforce non-empty anti-contamination tokens.
- Adding the deterministic `ai-sdlc drift` CLI subcommand honoring layer boundaries and wiring it into repository skills, command tables, and feature documentation.

### Out of Scope
- Live external telemetry exporters, SaaS metric collectors (Prometheus, Datadog, Billing APIs), or daemonized alerting agents.
- External KMS/HSM integrations, cloud secret managers, or multi-party PKI receipt signing beyond local HMAC-SHA256 key guarding.
- Non-deterministic LLM-as-judge scoring inside `evals/run_evals.py` or automated spec rewriting/code auto-patching inside `ai-sdlc drift`.
- Replacing or migrating existing custom downstream workflows outside the documented `--update` preservation boundaries.

---

## 4. Constraints & Non-Functional Requirements

- **Python 3.9+ Compatibility (`compat-py39`)**: Repository scripts (`scripts/check-control-bands.py`, `scripts/verify_live_receipt.py`, `evals/run_evals.py`, and their bootstrap template counterparts) MUST operate cleanly using only the Python 3.9+ standard library with zero third-party packages required at runtime.
- **Clean Working Tree Invariant**: Running verification, control-band checks, or `make eval` MUST leave `git status --porcelain` clean; persisted eval results MUST be ignored in both root and bootstrapped `.gitignore` files.
- **Backward Compatibility & Preservation**: Customized user-owned files in existing repositories (including legacy dict-shaped `bands.yaml`, `.git/sdlc-live-receipt.key` default workflows, and bootstrap `--update` customizations) MUST continue to pass without breaking existing gates.
- **Zero Regression Across Existing Gates**: `make verify`, `make eval`, `make typecheck`, `make doctor`, `make check-bands`, and `compat-py39` workflows MUST pass with zero weakened assertions or added type-check baseline debt.
- **Strict Security & Non-Clobbering Hygiene**: Generated incident drafts MUST never overwrite existing intent files; secret keys MUST never be logged, committed, symlinked, or left group/world-readable; and behavioral eval fixtures MUST avoid raw credential-like patterns that conflict with repository secret scanning.

---

## 5. Open Questions & Ambiguities

All scope items and baseline assumptions have been empirically verified against commit `1249e05` (`feat/installable-review-engine`) and settled for Stage 2a specification with zero open questions remaining.
