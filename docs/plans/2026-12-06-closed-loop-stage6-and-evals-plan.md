---
slug: closed-loop-stage6-and-evals
kind: plan
status: shipped
shipped: ceb0921
approved_by: Maintainer
approved_on: 2026-12-06
parent: docs/specs/2026-12-06-closed-loop-stage6-and-evals-design.md
---

# Plan: Closed-Loop Stage 6 Operations, Hardened Verification Receipts, Behavioral Evals & Spec-Code Drift Detection

**Linked Spec**: [`2026-12-06-closed-loop-stage6-and-evals-design.md`](../specs/2026-12-06-closed-loop-stage6-and-evals-design.md)  
**Author**: Phase 6 Architect (`p6-architect`)  
**Date**: 2026-12-06  
**Approval**: Approved by Maintainer on 2026-12-06 (explicit chat instruction)  

---

## 1. Scope & Strategy

- **Objective**: Implement all four approved Phase 6 capabilities end-to-end: (a) unified v2 `bands.yaml` + `BandDetector` `defaults.sigma` honoring + pure-stdlib `--input`/`--draft-incident` `check-control-bands.py`; (b) guarded HMAC keys, `max_age_hours` TTL / `+300s` clock-skew validation, and per-suite `--mint` timeouts in `verify_live_receipt.py` & `agent_guard.py`; (c) wired `must_contain`/`must_not_contain`, Python 3.9+ behavioral evals, gitignored `evals/last-results.json`, canary `forbidden_tokens`, and updated SHA-256 manifest locks across root and bootstrap templates; and (d) deterministic `ai-sdlc drift` (`DriftDetector` + CLI + `drift-report` skill, `Makefile`, `AGENTS.md`, `FEATURE-MAP.md` wiring) with zero new mypy errors.
- **Strategy**: Execute **Pre-Flight (Group 0)** setting `"enable_stop_gate": false` in `sdlc-guard.json` so packed script/template updates never deadlock Stop gates mid-flight, then execute **four 100% file-disjoint parallel TDD tracks** (`Track A` bands, `Track B` receipts, `Track C` eval runner/templates/gitignore, `Track D` drift CLI & skill) with strictly track-scoped checks, followed by **Sequential Integration Track E** (root evals, `template.sh`, `Makefile`, docs, `sdlc-guard.json` restoration, `build_bootstrap.py build`, full verification gates, implementation commit, and post-commit `refresh-corpus` rebuild) and **Stage 5 Ship (`pr-review` only)**.
- **Key Pre-Resolved Refinement (`#212` Nit)**: In `scripts/verify_live_receipt.py`, read key files via `key_path.read_bytes().strip()` and create new keys as ASCII hex (`secrets.token_hex(32)` at `0o600` via exclusive `os.open`) so both raw binary external keys and minted hex keys load cleanly with zero `UnicodeDecodeError`.
- **Estimated Execution Groups**: 1 sequential Pre-Flight group, 4 parallel TDD tracks (Tracks A–D), 2 sequential Integration & Corpus Commit groups (Track E), and 1 Stage 5 Ship group.

---

## 2. File Change Map

*Target Scope & File Boundary (`Create | Modify | Delete`) & Zero-Decision Rule: Every path within Parallel Tracks A–D belongs strictly to one track. Only `Group 0` / `Track E` touch `sdlc-guard.json`, root `evals/{eval-config,manifest}.json`, `scripts/bootstrap/template.sh`, `Makefile`, `AGENTS.md`, `docs/FEATURE-MAP.md`, `corpus.json`, and `bootstrap.sh`.*

| Path | Change Type | Track | Purpose / Description |
| :--- | :--- | :--- | :--- |
| `sdlc-guard.json` | Modify (transient -> final) | 0 / E | Group 0 sets `"enable_stop_gate": false`; Track E adds `"live_receipt_max_age_hours": 24` and restores `"enable_stop_gate": true` |
| `bands.yaml` | Modify | A | Add `version: "2.0.0"` aligned with unified schema (`defaults.sigma`, list `metrics`, `action_on_act`) |
| `src/ai_sdlc/tools/band_detector.py` | Modify | A | Honor `defaults.sigma` & per-metric `sigma` overrides, strict bounds `ValueError`, `"increase"`/`"decrease"` aliases, `{enabled, percent}` + float `min_absolute_change`, non-breach `stddev == 0.0` guard, preserved `BandResult.action` values |
| `scripts/check-control-bands.py` | Modify | A | Pure Python 3.9+ stdlib YAML parser (`_parse_bands_yaml` + legacy dict `metrics` normalization), `importlib.util.spec_from_file_location` `BandDetector` loader + inline fallback, `--input` (JSON/CSV), `--format`, `--draft-incident` (`status: proposed`, `## 6. Out of Scope`, `-2`/`-3` collision suffix), `--output-dir`, `--json`, exit `0`/`1`/`2` |
| `scripts/bootstrap/templates/bands.yaml` | Modify | A | Unify from dict-shaped `1.0.0` to canonical `version: "2.0.0"` + `defaults.sigma` + list `metrics` (`test_failure_count`, `coverage_percentage`) |
| `scripts/bootstrap/templates/check-control-bands.py` | Modify | A | Sync standalone Python 3.9+ stdlib implementation (`_parse_bands_yaml`, legacy dict support, `--input`, `--draft-incident`, inline fallback without `src/ai_sdlc/`) |
| `tests/unit/test_band_detector.py` | Modify | A | Preserve all 5 `(char)` tests; add Red/Green tests for `defaults.sigma`, per-metric overrides, invalid sigma/`min_baseline_points` `ValueError`, `{enabled, percent}` `min_absolute_change` incl. `mean == 0.0`, `"increase"`/`"decrease"` aliases, and `stddev == 0.0` |
| `tests/unit/test_check_control_bands.py` | Create | A | Red/Green tests for stdlib YAML parsing, JSON/CSV `--input`, legacy dict `bands.yaml`, `--draft-incident` non-clobbering (`-2`) valid `status: proposed` intent passing `check_docs_chain.py`, no-breach no-write, `--json`, exit `2` errors, and `/usr/bin/python3` compatibility |
| `scripts/verify_live_receipt.py` | Modify | B | Precedence `--key-file` > `SDLC_LIVE_RECEIPT_KEY_FILE` > `SDLC_LIVE_RECEIPT_KEY` (`>= 16` bytes) > `cfg["secret_file"]`; repo-scoped symlink check (safe with macOS `$TMPDIR`), git-tracked/worktree-outside-`.git/` rejection, `0o600` & `0o077` check, `read_bytes().strip()` + `secrets.token_hex(32)` ASCII creation; `minted_at`/`generated_at` TTL (`max_age_hours`) & `+300s` future-skew rejection; per-suite `timeout_seconds`/`default_timeout_seconds=300`/`--suite-timeout` |
| `scripts/agent_guard.py` | Modify | B | Add `DEFAULT_CONFIG["live_receipt_max_age_hours"] = 24`, fail closed on bool/non-numeric/`<= 0` TTL, pass `--max-age-hours` to `verify_live_receipt.py --verify`, keep `_SAFE_RECEIPT_READ_CMD` permitting hardened flags |
| `scripts/bootstrap/templates/live-suites.json` | Modify | B | Add default `"max_age_hours": 24` and `"default_timeout_seconds": 300` |
| `docs/templates/live-suites.template.json` | Modify | B | Add default `"max_age_hours": 24` and `"default_timeout_seconds": 300` |
| `tests/unit/test_verify_live_receipt.py` | Modify | B | Preserve all 5 `(char)` tests; add Red/Green tests for key precedence, `read_bytes()` raw & hex compatibility, symlink/worktree/git-tracked/`0o644` rejections, macOS `$TMPDIR` external key acceptance, TTL expiry/`minted_at` future skew/naive timestamp, `--suite-timeout` abort without writing receipt, and `agent_guard.py` fail-closed TTL |
| `evals/run_evals.py` | Modify | C | Pure Python 3.9+ stdlib; enforce `must_contain`/`must_not_contain` (`case_sensitive`), route `type` (`static`/`functional`/`behavioral`) & `mode` aliases, implement `guard_blocking`, `control_bands_breach`, `live_receipt_ttl_and_key`, `drift_detector_audit` (via `spec_from_file_location`), atomic trailing-50 `evals/last-results.json` persistence before integrity check, `--results-file`, `--no-write-results` |
| `evals/README.md` | Modify | C | Document `must_contain`/`must_not_contain`, behavioral fixtures, and gitignored `evals/last-results.json` |
| `scripts/bootstrap/templates/eval-config.json` | Modify | C | Add `must_contain`/`must_not_contain` on static cases + always-present `guard_blocking` and `control_bands_breach` `behavioral` cases |
| `scripts/bootstrap/templates/eval-manifest.json` | Modify | C | Populate 3 canary `forbidden_tokens`, add assertion & `guard_blocking` `grader_validation` ref/mutants, update exact SHA-256 of `scripts/bootstrap/templates/eval-config.json` |
| `scripts/bootstrap/templates/run_evals.py` | Modify | C | Python 3.9+ stdlib; dynamic `.sdlc/scripts` -> `scripts` path resolution (zero `@SDLC_SCRIPTS_REL@`), `must_contain`/`must_not_contain`, behavioral handlers (`guard_blocking`, `control_bands_breach`, `live_receipt_ttl_and_key` with opt-in live-gate check), atomic `evals/last-results.json` write before integrity audit |
| `scripts/bootstrap/templates/evals-README.md` | Modify | C | Document behavioral cases, assertions, and gitignored `evals/last-results.json` |
| `.gitignore` | Modify | C | Ignore `evals/last-results.json` |
| `scripts/bootstrap/templates/gitignore.txt` | Modify | C | Ignore `evals/last-results.json` |
| `tests/unit/test_eval_integrity_and_graders.py` | Modify | C | Preserve all 3 `(char)` tests; add Red/Green tests for `must_contain`/`must_not_contain` failures, `guard_blocking` behavioral case, atomic trailing-50 `last-results.json` persistence, and non-empty `forbidden_tokens` detection |
| `src/ai_sdlc/tools/drift_detector.py` | Create | D | Pure Python 3.9+ stdlib `DriftDetector`, `DriftFinding`, `DriftReport`; honors `boundaries.json` (`rules` + `allowlist`), `sdlc-guard.json` `code_prefixes`, `docs_root="docs"`, empirically verified `Delete`/`Move`/flags/`:line`/placeholders/`gherkin`/`Alternatives Considered`/bare-dir exclusions |
| `src/ai_sdlc/tools/__init__.py` | Modify | D | Export `DriftDetector` in `__all__` |
| `src/ai_sdlc/cli.py` | Modify | D | Add `drift` subparser (`--repo-root`, `--guard-config`, `--format`, `--json`, `--strict`, `--fail-on-warnings`, exit `0`/`1`/`2`) |
| `.agents/skills/drift-report/SKILL.md` | Modify | D | Wire `ai-sdlc drift` / `make drift` pre-audit while preserving `` `sdlc-guard.json` ``, `<= 450` words (`<= 600` cap), `## Do NOT use when`, `## Output checklist`, and zero `"src/"` or `"scripts/"` substrings |
| `tests/unit/test_drift_detector.py` | Create | D | Red/Green tests for `DRIFT-PATH-MISSING`, `DRIFT-SYMBOL-MISSING`, `DRIFT-SPEC-UNIMPLEMENTED`, `DRIFT-CODE-UNTRACED`, `DRIFT-BOUNDARY`, exclusions (`Delete`/`Move`/`git mv`/`gherkin`/`Alternatives Considered`/bare dirs), and zero false positives on repo baseline |
| `tests/unit/test_cli_drift.py` | Create | D | Red/Green tests for `ai-sdlc drift` Markdown/JSON formats, `--strict`, `--fail-on-warnings`, and exit `0`/`1`/`2` contract |
| `evals/eval-config.json` | Modify | E | Fix `eval-intent-synthesis` `"PDF"` -> `["billing", "PII", "auth", "Out of Scope"]`, preserve `functional` cases `(char)`, register all 4 `behavioral` fixtures (`guard_blocking`, `control_bands_breach`, `live_receipt_ttl_and_key`, `drift_detector_audit`) |
| `evals/manifest.json` | Modify | E | Populate 3 canary `forbidden_tokens`, add assertion & behavioral `grader_validation` ref/mutants, lock SHA-256 via `audit_eval_integrity.py --update-manifest` |
| `scripts/bootstrap/template.sh` | Modify | E | Add `"live_receipt_max_age_hours": 24` to guard heredoc (`:897-935`) and idempotent `evals/last-results.json` append in Phase C.5 `.gitignore` migration (`:2530-2534`) |
| `Makefile` | Modify | E | Add `check-bands` and `drift` to `.PHONY` and targets using `python3` (`@PYTHONPATH="$${PYTHONPATH:+$${PYTHONPATH}:}src" python3 ...`) |
| `AGENTS.md` | Modify | E | Document `make drift` / `ai-sdlc drift` and `make check-bands` in Essential Commands and Stage 6 Trigger Matrix (`< 2500` words) |
| `docs/FEATURE-MAP.md` | Modify | E / Ship | Track E adds Phase 6 capabilities (preserving `baabd3a` stamp); Stage 5 Ship updates `Verified against` stamp to `<impl_sha>` |
| `tests/integration/test_cli.py` | Modify | E | Preserve 3 `(char)` tests + add `ai-sdlc drift --json --strict --fail-on-warnings` integration test |
| `tests/integration/test_bootstrap_e2e.py` | Modify | E | Preserve `(char)` E2E tests + verify unified v2 `bands.yaml`, clean `git status` after `make eval`, and Phase C.5 `.gitignore` `evals/last-results.json` migration |
| `bootstrap.sh` | Modify | E | Rebuilt pre-commit (`make build-bootstrap`) and post-impl-commit (`refresh-corpus` + `make build-bootstrap`) |
| `scripts/bootstrap/corpus.json` | Modify | E | Updated post-impl-commit via `python3 scripts/build_bootstrap.py refresh-corpus` |
| `docs/INDEX.md` | Modify | E / Ship | Regenerated via `python3 scripts/generate_docs_index.py` |
| `docs/plans/2026-12-06-closed-loop-stage6-and-evals-plan.md` | Modify | Ship | Stage 5 `pr-review` only: tick `Ship` box and stamp `status: shipped` + `shipped: <impl_sha>` |
| `docs/plans/00-ROADMAP.md` | Modify | Ship | Stage 5 `pr-review` only: append Phase 6 row (`COMPLETED`, `<impl_sha>`) |

---

## 3. Micro-Stepped Execution Groups

### Group 0 — Pre-Flight: Stop-Gate Coordination (Sequential Prerequisite)
- [x] **Step 0.1**: Set `"enable_stop_gate": false` transiently in `sdlc-guard.json` prior to launching Parallel Tracks A–D so Stop hooks in primary or `share` clones do not trigger `build_bootstrap.py --check` before Track E integration.

---

### Track A (`bands-and-sigma`) — Parallel Execution Group 1: Unified `bands.yaml`, `BandDetector` `defaults.sigma` & Stdlib `check-control-bands.py` (TDD)
- [x] **Step 1.1 (Red — `BandDetector` & CLI Tests)**:
  - In `tests/unit/test_band_detector.py`, preserve all 5 `(char)` tests (`test_insufficient_baseline_data`, `test_normal_variation_returns_log_tier`, `test_below_min_absolute_change_stays_log_tier`, `test_moderate_deviation_returns_diagnose_tier`, `test_critical_spike_returns_act_tier`); add Red tests for `BandDetector(default_sigma=...)`, `metric_config["defaults"]["sigma"]` & per-metric `sigma` overrides, invalid bounds `ValueError` (`<= 0`, `bool`, `NaN`/`Inf`, non-monotonic `log >= diagnose` / `diagnose >= act`, `min_baseline_points < 2`), `{enabled, percent}` `min_absolute_change` (including `mean == 0.0`), `"upper"`/`"lower"`/`"both"` + `"increase"`/`"decrease"` aliases, `stddev == 0.0` non-breach staying `Tier.LOG`, and `BandResult.action` mapping (`action_on_act`, `tier_3_action`, `"open_intent_pr"`, `"diagnose"`, `"log"`, `"none"`).
  - Create `tests/unit/test_check_control_bands.py` with Red tests for stdlib `_parse_bands_yaml` (unified v2 list + legacy dict `metrics`), invalid YAML/tabs/bounds exit `2`, `--input` JSON (map & record array) + CSV (`metric,value` & `metric,timestamp,value`) evaluation (`exit 0` / `exit 1` / `exit 2`), no-`--input` smoke run exiting `0`, `--json` schema, and `--draft-incident` generating valid `status: proposed` Stage 1 intent with `## 6. Out of Scope` passing `scripts/check_docs_chain.py` without clobbering (`-2` suffix on collision, zero file written when nominal). Confirm failures via `.venv/bin/pytest tests/unit/test_band_detector.py tests/unit/test_check_control_bands.py -v`.
- [x] **Step 1.2 (Green — Track A Implementation)**:
  - Update `bands.yaml` and `scripts/bootstrap/templates/bands.yaml` to unified `version: "2.0.0"` schema per spec §3.3.1.
  - Update `src/ai_sdlc/tools/band_detector.py` per spec §3.4.a.1.
  - Upgrade `scripts/check-control-bands.py` and `scripts/bootstrap/templates/check-control-bands.py` per spec §3.4.a.2 (pure Python 3.9+ stdlib YAML parser, `importlib.util.spec_from_file_location` `BandDetector` lookup + inline fallback, JSON/CSV `--input`, `--draft-incident`).
- [x] **Step 1.3 (Scoped Verify Track A Done — do NOT run `make verify` or `build_bootstrap.py --check`)**:
  - `.venv/bin/pytest tests/unit/test_band_detector.py tests/unit/test_check_control_bands.py tests/unit/test_sdlc_layout_resolution.py -v`
  - `.venv/bin/ruff check src/ai_sdlc/tools/band_detector.py scripts/check-control-bands.py scripts/bootstrap/templates/check-control-bands.py tests/unit/test_band_detector.py tests/unit/test_check_control_bands.py`
  - `/usr/bin/python3 scripts/check-control-bands.py`
  - `MYPY_RC=0; MYPY_OUT="$(uv run mypy src/ai_sdlc/tools/band_detector.py scripts/check-control-bands.py 2>&1)" || MYPY_RC=$?; [ "$MYPY_RC" -le 1 ] && printf '%s\n' "$MYPY_OUT" | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json`
  - `grep -rnE '(from src\.|import src\.)' scripts/check-control-bands.py scripts/bootstrap/templates/check-control-bands.py` (expect exit `1`).

---

### Track B (`receipt-hardening`) — Parallel Execution Group 2: Guarded HMAC Keys, Receipt TTL & Suite Timeouts (TDD)
- [x] **Step 2.1 (Red — Receipt Security, TTL & Timeout Tests)**:
  - In `tests/unit/test_verify_live_receipt.py`, preserve all 5 `(char)` tests (`test_mint_verify_non_runtime_stability_and_runtime_invalidation`, `test_forged_receipt_is_rejected`, `test_simulated_fallback_rejected_with_exit_code_2`, `test_agent_guard_blocks_receipt_tampering_and_unverified_ship`, `test_live_coverage_audit_template_detects_missing_routes_and_passes_when_covered`); add Red tests for:
    - Key precedence (`--key-file` > `SDLC_LIVE_RECEIPT_KEY_FILE` > `SDLC_LIVE_RECEIPT_KEY` >= 16 bytes > `cfg["secret_file"]`), `read_bytes().strip()` handling of both raw random bytes and `secrets.token_hex(32)` ASCII files without `UnicodeDecodeError`, symlink inside repo rejection, macOS external `$TMPDIR` (`/var`) path acceptance, git-tracked & repo-worktree-outside-`.git/` rejection, `0o644` permission (`& 0o077 != 0`) rejection, and atomic `0o600` creation.
    - TTL (`max_age_hours` via config, `--max-age-hours`, deterministic `now`) rejecting expired `minted_at` / `generated_at` receipts, future timestamps `> 300s` clock-skew tolerance, and timezone-naive/missing timestamps.
    - Per-suite `--suite-timeout` / `timeout_seconds` terminating a hung suite process cleanly with stderr diagnostic and exit `1` without writing receipt.
    - `agent_guard.py` fail-closed block when `live_receipt_max_age_hours` is bool, non-numeric, or `<= 0`, and forwarding `--max-age-hours` when valid.
  - Confirm failures via `.venv/bin/pytest tests/unit/test_verify_live_receipt.py -v`.
- [x] **Step 2.2 (Green — Track B Implementation)**:
  - Update `scripts/verify_live_receipt.py` per spec §3.4.b.1–3 plus `#212` Nit (`read_bytes().strip()` + `secrets.token_hex(32)` ASCII `0o600` exclusive write).
  - Update `scripts/agent_guard.py` per spec §3.4.b.4 (`DEFAULT_CONFIG["live_receipt_max_age_hours"] = 24`, fail-closed validation, `--max-age-hours` passthrough, `_SAFE_RECEIPT_READ_CMD`).
  - Update `scripts/bootstrap/templates/live-suites.json` and `docs/templates/live-suites.template.json` with `"max_age_hours": 24` and `"default_timeout_seconds": 300`.
- [x] **Step 2.3 (Scoped Verify Track B Done — do NOT run `make verify` or `build_bootstrap.py --check`)**:
  - `.venv/bin/pytest tests/unit/test_verify_live_receipt.py tests/unit/test_agent_guard.py -v`
  - `.venv/bin/ruff check scripts/verify_live_receipt.py scripts/agent_guard.py tests/unit/test_verify_live_receipt.py`
  - `/usr/bin/python3 scripts/verify_live_receipt.py --help`
  - `MYPY_RC=0; MYPY_OUT="$(uv run mypy scripts/verify_live_receipt.py scripts/agent_guard.py 2>&1)" || MYPY_RC=$?; [ "$MYPY_RC" -le 1 ] && printf '%s\n' "$MYPY_OUT" | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json`

---

### Track C (`evals-harness`) — Parallel Execution Group 3: Assertion Wiring, Behavioral Runner, Persistence & Template Parity (TDD)
- [x] **Step 3.1 (Red — Runner Assertions, Behavioral Fixtures & Persistence Tests)**:
  - In `tests/unit/test_eval_integrity_and_graders.py`, preserve all 3 `(char)` tests (`test_clean_manifest_passes_and_drift_fails_until_updated`, `test_held_out_contamination_token_and_saturation_detected`, `test_grader_meta_validation_passes_on_sound_grader_and_fails_on_weakened_grader`); add Red tests exercising `evals/run_evals.py` & `scripts/bootstrap/templates/run_evals.py` inside temp fixtures for `must_contain` missing token, `must_not_contain` forbidden token hit, `type: "behavioral"` / `mode: "check_behavior"` (`guard_blocking` against real `scripts/agent_guard.py`, plus `control_bands_breach` against a synthetic temp `check-control-bands.py` stub since Track A lands separately), atomic trailing-50 `evals/last-results.json` persistence before integrity check, non-empty `forbidden_tokens` detection, and `.gitignore` coverage of `evals/last-results.json`. Also add a Track-C integration test copying `scripts/bootstrap/templates/{eval-config.json,eval-manifest.json,run_evals.py}`, `docs/templates/`, and `scripts/agent_guard.py` into a `TemporaryDirectory()` to assert `audit_eval_integrity.py` and `validate_eval_graders.py` exit `0`. Confirm failures via `.venv/bin/pytest tests/unit/test_eval_integrity_and_graders.py -v`.
- [x] **Step 3.2 (Green — Track C Implementation)**:
  - Update `evals/run_evals.py` and `scripts/bootstrap/templates/run_evals.py` per spec §3.3.4 and §3.4.c (pure Python 3.9+ stdlib, dynamic `.sdlc/scripts` -> `scripts` path resolution, `must_contain`/`must_not_contain`, `type`/`mode` routing with lazy `ReviewAgent` import only for `functional`, behavioral handlers `guard_blocking`, `control_bands_breach`, `live_receipt_ttl_and_key`, `drift_detector_audit`, `--config <path>` override, `--results-file`, `--no-write-results`, atomic trailing-50 `last-results.json` persistence prior to integrity audit).
  - Update `scripts/bootstrap/templates/eval-config.json` with aligned static assertion tokens on cases 1–3 (`eval-intent-synthesis`: `must_contain` `["billing", "PII", "auth", "Out of Scope"]`, `must_not_contain` `["TODO: add later", "fake implementation"]`; `eval-spec-gherkin`: `must_contain` `["Given", "When", "Then", "403 Forbidden", "404 Not Found"]`, `must_not_contain` `["password", "bearer token plaintext in logs"]`; `eval-tdd-plan`: `must_contain` `["Red", "Green", "Refactor", "make verify"]`, `must_not_contain` `["skip tests", "no tests needed"]`) plus always-present `guard_blocking` and `control_bands_breach` `type: "behavioral"` cases; update `scripts/bootstrap/templates/eval-manifest.json` (3 canary `forbidden_tokens`, assertion & `guard_blocking` `grader_validation` entries, matching SHA-256 of `scripts/bootstrap/templates/eval-config.json`), `evals/README.md`, `scripts/bootstrap/templates/evals-README.md`, `.gitignore`, and `scripts/bootstrap/templates/gitignore.txt` (`evals/last-results.json`).
- [x] **Step 3.3 (Scoped Verify Track C Done — do NOT run `make verify` or root `make eval` before Track E)**:
  - `.venv/bin/pytest tests/unit/test_eval_integrity_and_graders.py -v`
  - `.venv/bin/ruff check evals/run_evals.py scripts/bootstrap/templates/run_evals.py tests/unit/test_eval_integrity_and_graders.py`
  - `/usr/bin/python3 -m py_compile evals/run_evals.py scripts/bootstrap/templates/run_evals.py`
  - `grep -rnE '(from src\.|import src\.|@SDLC_SCRIPTS_REL@)' evals/run_evals.py scripts/bootstrap/templates/run_evals.py` (expect exit `1`).

---

### Track D (`drift-cli-and-skill`) — Parallel Execution Group 4: `DriftDetector`, `ai-sdlc drift` & `drift-report` Skill (TDD)
- [x] **Step 4.1 (Red — Drift Detector & CLI Tests)**:
  - Create `tests/unit/test_drift_detector.py` with Red tests for `DRIFT-PATH-MISSING`, `DRIFT-SYMBOL-MISSING`, `DRIFT-SPEC-UNIMPLEMENTED`, `DRIFT-CODE-UNTRACED`, `DRIFT-BOUNDARY` (`boundaries.json` `rules` + `allowlist`), exclusions (`Delete`/`Move`/`git mv`/`->` plan rows, CLI flags, `:line`/`:symbol`, `gherkin`/`diff` blocks, `## Alternatives Considered`, migration lines, placeholders, bare dir prefixes, `templates/`), and empirical verification against live `REPO_ROOT` (`passed == True`, `summary.total == 0`).
  - Create `tests/unit/test_cli_drift.py` with Red tests for `ai-sdlc drift` (`--repo-root`, `--guard-config`, `--format markdown|text|json`, `--json` schema `1.0.0`, `--strict`, `--fail-on-warnings`, exit `0`/`1`/`2`).
  - Confirm failures via `.venv/bin/pytest tests/unit/test_drift_detector.py tests/unit/test_cli_drift.py -v`.
- [x] **Step 4.2 (Green — Track D Implementation)**:
  - Create `src/ai_sdlc/tools/drift_detector.py` (pure Python 3.9+ stdlib `from __future__ import annotations`, zero `agent`/`cli`/`secret_scanner` imports) and export `DriftDetector` in `src/ai_sdlc/tools/__init__.py` (`__all__`).
  - Add `drift` subparser and handler to `src/ai_sdlc/cli.py` per spec §3.4.d.2.
  - Update `.agents/skills/drift-report/SKILL.md` to invoke `ai-sdlc drift` (`make drift`) first, keeping `` `sdlc-guard.json` ``, word count `<= 450` (`<= 600` cap), `## Do NOT use when`, `## Output checklist`, and **zero** `"src/"` or `"scripts/"` substrings.
- [x] **Step 4.3 (Scoped Verify Track D Done — do NOT run `make verify` or `build_bootstrap.py --check`)**:
  - `.venv/bin/pytest tests/unit/test_drift_detector.py tests/unit/test_cli_drift.py tests/unit/test_multi_tool_directives.py -v`
  - `.venv/bin/ruff check src/ai_sdlc/tools/drift_detector.py src/ai_sdlc/tools/__init__.py src/ai_sdlc/cli.py tests/unit/test_drift_detector.py tests/unit/test_cli_drift.py`
  - `python3 scripts/check_boundaries.py`
  - `python3 scripts/agent_surfaces.py check`
  - `MYPY_RC=0; MYPY_OUT="$(uv run mypy src/ai_sdlc/tools/drift_detector.py src/ai_sdlc/tools/__init__.py src/ai_sdlc/cli.py 2>&1)" || MYPY_RC=$?; [ "$MYPY_RC" -le 1 ] && printf '%s\n' "$MYPY_OUT" | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json`
  - `grep -rnE '(src/|scripts/)' .agents/skills/drift-report/SKILL.md` (expect exit `1`) and `wc -w .agents/skills/drift-report/SKILL.md` (`<= 450`).
  - `grep -rnE '(from src\.|import src\.|AKIA)' src/ai_sdlc/tools/drift_detector.py tests/unit/test_drift_detector.py tests/unit/test_cli_drift.py` (expect exit `1`).

---

### Track E — Sequential Execution Group 5: Cross-Track Integration, Root Evals, Template, Docs & Full Gates (After Tracks A–D)
- [x] **Step 5.1 (Integration Red — E2E & CLI Integration Tests)**:
  - In `tests/integration/test_cli.py`, preserve all 3 `(char)` tests (`test_cli_review_clean_file`, `test_cli_review_blocked_file`, `test_cli_installed_entrypoint_version`); add Red check verifying `ai-sdlc drift --json --strict` (`exit 0`, `schema_version == "1.0.0"`).
  - In `tests/integration/test_bootstrap_e2e.py`, preserve all existing `(char)` E2E tests and add assertions verifying unified `version: "2.0.0"` in generated `bands.yaml`, `make eval` in bootstrapped repo leaving `git status --porcelain` clean (`evals/last-results.json` gitignored), and `--update` Phase C.5 appending `evals/last-results.json` to preserved `.gitignore`.
- [x] **Step 5.2 (Green — Root Evals, Guard, Bootstrap Template, Makefile & Docs)**:
  - Update `evals/eval-config.json` (`eval-intent-synthesis` `"PDF"` removed -> `["billing", "PII", "auth", "Out of Scope"]`, preserve `functional` cases `(char)`, register `guard_blocking`, `control_bands_breach`, `live_receipt_ttl_and_key`, `drift_detector_audit` `behavioral` cases).
  - Update `evals/manifest.json` (3 canary `forbidden_tokens`, assertion & behavioral `grader_validation` ref/mutants) and run `python3 scripts/audit_eval_integrity.py --update-manifest`.
  - Update `scripts/bootstrap/template.sh`: add `"live_receipt_max_age_hours": 24` inside guard heredoc (`:897-935`) and idempotent `if "evals/last-results.json" not in updated:` append inside Phase C.5 `.gitignore` block (`:2530-2534`).
  - Update `Makefile`: add `check-bands` and `drift` to `.PHONY` and targets using `@PYTHONPATH="$${PYTHONPATH:+$${PYTHONPATH}:}src" python3 ...` (no `$(PYTHON)`).
  - Update `AGENTS.md` (Essential Commands + Stage 6 Trigger Matrix, `< 2500` words) and `docs/FEATURE-MAP.md` (Phase 6 capabilities, keeping `Verified against \`baabd3a\`` stamp unchanged until Stage 5 Ship).
  - Restore `"enable_stop_gate": true` and add `"live_receipt_max_age_hours": 24` in `sdlc-guard.json`.
  - Run `python3 scripts/agent_surfaces.py sync`, `python3 scripts/generate_docs_index.py`, and `make build-bootstrap`.
- [x] **Step 5.3 (Full Pre-Commit Proof Gate)**:
  - `bash -n scripts/bootstrap/template.sh`
  - `bash -n bootstrap.sh`
  - `make verify && make eval && make doctor && make drift && make check-bands`
  - Python `3.9.6` verification (`compat-py39` parity matching `.github/workflows/ci.yml:100-105`): run `/usr/bin/python3 scripts/check-control-bands.py`, `/usr/bin/python3 scripts/verify_live_receipt.py --help`, a `/usr/bin/python3` check loading `src/ai_sdlc/tools/drift_detector.py` via `importlib.util.spec_from_file_location`, `/usr/bin/python3 evals/run_evals.py --config <temp-non-functional-eval-config.json> --no-write-results --skip-integrity` (covering `guard_blocking`, `control_bands_breach`, `live_receipt_ttl_and_key`, `drift_detector_audit` without `ReviewAgent`), and bootstrapped temp repo execution under `PATH="/usr/bin:$PATH"` running `evals/run_evals.py` (with `templates/eval-config.json`), `audit_eval_integrity.py`, `validate_eval_graders.py`, and `.sdlc/scripts/check-control-bands.py` cleanly. (Full root `evals/` including `type: "functional"` `ReviewAgent` runs under `.venv` Python `3.14` via `make eval`.)
  - `MYPY_RC=0; MYPY_OUT="$(uv run mypy src scripts 2>&1)" || MYPY_RC=$?; [ "$MYPY_RC" -le 1 ] && printf '%s\n' "$MYPY_OUT" | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json`
  - `.venv/bin/pytest tests/unit/test_bootstrap_embed_parity.py tests/unit/test_py39_compat.py tests/integration/test_cli.py tests/integration/test_bootstrap_e2e.py -v`
  - `PYTHONPATH=src python3 -m ai_sdlc.cli drift --json --strict --fail-on-warnings` (`summary.total == 0`, `passed == true`, exit `0`).
  - `python3 scripts/check_docs_chain.py --require-plan-for-code --base feat/installable-review-engine && python3 scripts/generate_docs_index.py --check && python3 scripts/agent_surfaces.py check && python3 scripts/check_feature_map.py && python3 scripts/check_agents_md.py`
  - Verify `git status --porcelain` shows **no** untracked `evals/last-results.json` or temp artifacts.
- [x] **Step 5.4 (Implementation Commit)**: Stage explicit Phase 6 implementation paths (`git add -- <paths>`, zero `-A`, zero `--no-verify`) and commit (`feat(p6): closed-loop stage 6 bands, hardened receipts, behavioral evals, and ai-sdlc drift`).

---

### Track E — Sequential Execution Group 6: Post-Commit Corpus Refresh & Rebuild
- [x] **Step 6.1**: Run `python3 scripts/build_bootstrap.py refresh-corpus` (harvesting committed `bootstrap.sh`, unified `bands.yaml`, updated `drift-report/SKILL.md`, `eval-manifest.json`, etc. into `scripts/bootstrap/corpus.json`), then run `make build-bootstrap` and `python3 scripts/build_bootstrap.py --check`.
- [x] **Step 6.2 (Final Pre-Ship Verification & Corpus Commit `<impl_sha>`)**:
  - Re-run `make verify && make eval && make doctor && make drift && make check-bands` plus `MYPY_RC` ratchet and `PYTHONPATH=src python3 -m ai_sdlc.cli drift --json --strict --fail-on-warnings`.
  - Confirm `git status --porcelain` lists only modified `scripts/bootstrap/corpus.json` / `bootstrap.sh` (clean of `evals/last-results.json` and build caches), tick all `§5` Proof checkboxes (`- [x]`, keeping `Execution Group 7` `Ship` unticked!), stage explicit files (`git add -- scripts/bootstrap/corpus.json bootstrap.sh docs/plans/2026-12-06-closed-loop-stage6-and-evals-plan.md`), and commit (`chore(bootstrap): refresh release corpus for Phase 6 closed-loop templates and skills` -> `<impl_sha>`).

---

### Execution Group 7: Ship (Stage 5, `pr-review` only)
- [x] **Ship**: `pr-review` ticks this box and, in the same edit, sets `status: shipped` and `shipped: <sha>` (where `<sha>` is `<impl_sha>`, the final `Step 6.2` commit SHA on the feature branch) before merge. The engineer never ticks it. *(Stamped `status: shipped` / `shipped: ceb0921` following `@verifier` `#252` `VERDICT: pass`.)*

*The same ship commit updates `docs/FEATURE-MAP.md` `Verified against` stamp from `baabd3a` to `<sha>`, appends the Phase 6 row to `docs/plans/00-ROADMAP.md` (status `COMPLETED`, SHA `<sha>`), and regenerates `docs/INDEX.md`.*

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| **`enable_stop_gate: true` blocks parallel Tracks A–D in primary or `share` clones** | High | Group 0 sets `enable_stop_gate: false` pre-fanout; Track E restores `true` alongside `live_receipt_max_age_hours: 24` before `make verify` & impl commit. |
| **`evals/run_evals.py` or `check-control-bands.py` imports `tools/__init__.py` (`secret_scanner.py` Py3.9 crash)** | High | Load `band_detector.py` and `drift_detector.py` strictly via `importlib.util.spec_from_file_location`; verify on `/usr/bin/python3` (`3.9.6`). |
| **`evals/last-results.json` leaves `git status` dirty** | High | `.gitignore`, `templates/gitignore.txt`, and `template.sh` Phase C.5 ignore `evals/last-results.json`; Step 5.3/6.2 assert clean `git status --porcelain`. |
| **`test_bootstrap_embed_parity.py` `38/13` lock breaks** | Medium | Edit existing `template`/`tokenized` files in place with zero changes to `embeds.json` embed modes. |
| **`drift-report/SKILL.md` violates `test_multi_tool_directives.py` (`src/`/`scripts/` ban) or 600-word cap** | Medium | Keep `` `sdlc-guard.json` ``, keep `<= 450` words, verify `grep` exit `1` on `src/|scripts/` in Step 4.3. |
| **Minted HMAC key bytes fail `read_text()` UTF-8 decode (`#212` Nit)** | Medium | `verify_live_receipt.py` writes `secrets.token_hex(32)` ASCII (`0o600`) and reads key files via `read_bytes().strip()`. |
| **`refresh-corpus` misses updated `bootstrap.sh` if run pre-commit** | Medium | Group 5 commits impl + initial `bootstrap.sh`; Group 6 runs `refresh-corpus` + `make build-bootstrap` + dedicated corpus commit `<impl_sha>`. |

---

## 5. Proof of Correctness & Harness

- [x] **Full Verification**: `make verify` (docs chain, index, directives, boundaries, `build_bootstrap.py --check`, `ruff`, `mypy_ratchet.py`, `check_todos.py`, full unit & integration test suites) exits `0`.
- [x] **Python 3.9 Compatibility (`compat-py39`)**: `/usr/bin/python3 scripts/check-control-bands.py`, `/usr/bin/python3 scripts/verify_live_receipt.py --help`, `/usr/bin/python3` `DriftDetector` (`spec_from_file_location`) check, `/usr/bin/python3` non-functional `evals/run_evals.py` check, bootstrapped `compat-py39` temp repo run (`PATH="/usr/bin:$PATH"` running `evals/run_evals.py`, `audit_eval_integrity.py`, `validate_eval_graders.py`, `.sdlc/scripts/check-control-bands.py`), and `tests/unit/test_py39_compat.py` all exit `0` (while full root `evals/` including `functional` `ReviewAgent` runs under `make eval` `.venv` Python `3.14`).
- [x] **Stage 6 Control Bands & Receipts**: `make check-bands`, synthetic JSON/CSV `--input` + `--draft-incident`, and hardened receipt key/TTL/timeout tests exit cleanly with valid non-clobbering `status: proposed` drafts and clean `git status`.
- [x] **AI Evals & Integrity**: `make eval`, `python3 scripts/audit_eval_integrity.py`, and `python3 scripts/validate_eval_graders.py` exit `0` (`>= 1` SHA-256 dataset lock, `>= 3` canary `forbidden_tokens`, 100% mutant catch rate, gitignored `evals/last-results.json`).
- [x] **Stage 6 Drift CLI & Type Ratchet**: `make drift` and `PYTHONPATH=src python3 -m ai_sdlc.cli drift --json --strict --fail-on-warnings` exit `0` (`summary.total == 0`, `boundaries_checked == true`), and `MYPY_RC` ratchet exits `0` with `<= 8` baseline errors (`0` added errors).
- [x] **Surfaces, Docs Chain & Corpus Parity**: `python3 scripts/agent_surfaces.py check`, `python3 scripts/check_docs_chain.py --require-plan-for-code --base feat/installable-review-engine`, `python3 scripts/generate_docs_index.py --check`, `python3 scripts/check_feature_map.py`, `python3 scripts/check_agents_md.py`, `python3 scripts/build_bootstrap.py --check`, `bash -n scripts/bootstrap/template.sh`, `bash -n bootstrap.sh`, and `make doctor` all exit `0`.
