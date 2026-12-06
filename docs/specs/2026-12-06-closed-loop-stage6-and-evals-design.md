---
slug: closed-loop-stage6-and-evals
kind: spec
status: approved
approved_by: Maintainer
approved_on: 2026-12-06
date: 2026-12-06
owner: architect
parent: docs/intent/2026-12-06-closed-loop-stage6-and-evals-intent.md
---

# Spec: Closed-Loop Stage 6 Operations, Hardened Verification Receipts, Behavioral Evals & Spec-Code Drift Detection

**Linked Intent**: [`2026-12-06-closed-loop-stage6-and-evals-intent.md`](../intent/2026-12-06-closed-loop-stage6-and-evals-intent.md)  
**Author**: Phase 6 Architect (`p6-architect`)  
**Date**: 2026-12-06  
**Status**: Approved  

---

## 1. Overview & Goals

This specification defines the Phase 6 deliverables closing the operational Stage 6 maintenance loop, hardening live verification receipts, upgrading offline evaluations from static presence assertions to behavioral enforcement, and adding a deterministic spec-vs-code drift detector to `ai-sdlc`. Every schema, CLI flag, exit code, fallback invariant, and file boundary below leaves zero architectural or implementation decisions open.

### 1.1 Empirical Premise Verification (`1249e05`)

All four scope items were verified against commit `1249e05` prior to design lock:

| Scope Item | Verified State on `1249e05` | Design Impact & Narrowing / Correction |
| :--- | :--- | :--- |
| **(a) `bands.yaml` + `BandDetector` + `check-control-bands.py`** | Root `bands.yaml` uses `defaults.sigma` + list `metrics`; `scripts/bootstrap/templates/bands.yaml` uses `version: 1.0.0` + dict `metrics: {test_failure_count: ...}`. `BandDetector.evaluate` hardcodes `3.0`/`2.0` ignoring `defaults.sigma`, expects `"increase"`/`"decrease"`, float `min_absolute_change`, `tier_3_action`, and `BandResult.action` values `"diagnose"` / `"open_intent_pr"`. `scripts/check-control-bands.py` hardcodes `sample_baseline`, while `templates/check-control-bands.py` only checks substring `"test_failure_count"`. Stock Python (`python3` 3.14 & `/usr/bin/python3` 3.9.6 for `compat-py39`) has **no `PyYAML`** (`ModuleNotFoundError: No module named 'yaml'`). `tests/unit/test_sdlc_layout_resolution.py` writes a custom dict-shaped `bands.yaml` and copies `band_detector.py` into a synthetic `src/tools/band_detector.py` fixture. Root `Makefile` lacks `make check-bands`. | Unify root and template `bands.yaml` to canonical `version: "2.0.0"` + `defaults.sigma` + list `metrics`. Support both v2 (`"upper"`/`"lower"`/`"both"`, `{enabled, percent}`, `action_on_act`) and legacy (`"increase"`/`"decrease"`, float `min_absolute_change`, `tier_3_action`) in `BandDetector`. Parse `bands.yaml` in `check-control-bands.py` using pure Python 3.9+ stdlib YAML (zero `PyYAML`) while normalizing legacy dict `metrics`. Locate `band_detector.py` via `importlib.util.spec_from_file_location` (`src/ai_sdlc/tools/band_detector.py` or synthetic fixture path `src/tools/band_detector.py`), bypassing `src/ai_sdlc/tools/__init__.py` (PEP-604 union crash on Py3.9 at `secret_scanner.py:332`), with an inline stdlib evaluator fallback for non-Python bootstrapped repos. Add `check-bands` target to root `Makefile`. |
| **(b) `verify_live_receipt.py` hardening** | Pure Python 3.9 stdlib. `_load_or_create_secret` accepts arbitrary paths without symlink, permission (`0o077`), or git-tracking checks, while supporting `SDLC_LIVE_RECEIPT_KEY`. `mint_receipt` writes `"minted_at": now_iso` (not `"generated_at"`) and runs `subprocess.run` without a `timeout`. `verify_receipt` checks HMAC-SHA256, `input_sha256`, nonce, and `--for-pr`/`--for-ship` with **no** `max_age_hours` TTL or future-skew check. Existing tests and `test_bootstrap_e2e.py` use default `"secret_file": ".git/sdlc-live-receipt.key"`. `scripts/bootstrap/templates/guard.json` does not exist; `template.sh:897-935` emits `guard.json`/`sdlc-guard.json` via inline heredoc. | Keep `.git/`-resident default secret files (non-symlink, `0o600` perms) valid; enforce key precedence `--key-file` > `SDLC_LIVE_RECEIPT_KEY_FILE` > `SDLC_LIVE_RECEIPT_KEY` > `cfg["secret_file"]`; reject symlinks inside `repo`, git-tracked keys, worktree keys outside `.git/`, and `mode & 0o077 != 0`. Enforce `max_age_hours` (default `24`) and `+300s` clock-skew tolerance against `receipt.get("minted_at") or receipt.get("generated_at")`; wire `live_receipt_max_age_hours` in `agent_guard.py`, `sdlc-guard.json`, and `scripts/bootstrap/template.sh:897-935` (Track E). Enforce per-suite `timeout_seconds` (default `300`) during `--mint`. |
| **(c) `evals/run_evals.py` & `evals/` harness** | `evals/eval-config.json` uses `"type": "static" \| "functional"` (`ReviewAgent` `input_snippet`/`expected_verdict`) and declares `must_contain`/`must_not_contain` on cases 1–3, currently ignored by `evals/run_evals.py`. `eval-intent-synthesis` asserts `"PDF"` absent from `docs/templates/intent.template.md`. `evals/manifest.json` has `"forbidden_tokens": []`, `"results_file": "evals/last-results.json"`, `"fail_on_saturated": false`, and `grader_validation` (`reference_cases` + `planted_fault_mutants`). Neither `.gitignore` nor `templates/gitignore.txt` ignores `evals/last-results.json`. `template.sh:743-760` (`apply_layout_tokens`) does not substitute tokens inside `evals/run_evals.py`. `test_bootstrap_embed_parity.py` locks `verbatim == 38`, `tokenized == 13` in `embeds.json`. | Align `eval-intent-synthesis` `must_contain` (`["billing", "PII", "auth", "Out of Scope"]`) and enforce `must_contain`/`must_not_contain` cleanly on static cases alongside existing `type: "functional"` (`ReviewAgent`). Add `type: "behavioral"` (`mode: "check_behavior"` alias) fixtures executed in pure Python 3.9+ stdlib (`drift_detector_audit` via `spec_from_file_location`). Resolve helper scripts dynamically in `templates/run_evals.py` (`.sdlc/scripts` then `scripts`, zero `@SDLC_SCRIPTS_REL@` placeholders). Persist `evals/last-results.json` prior to integrity audit; add it to `.gitignore`, `templates/gitignore.txt`, and `template.sh` Phase C. Add non-empty canary `forbidden_tokens`, behavioral `grader_validation` cases/mutants, and keep `embeds.json` at `38/13`. Split Track C (runner + templates + `.gitignore`) cleanly from Track E (root `eval-config.json` + `manifest.json` updates). |
| **(d) `ai-sdlc drift` CLI subcommand** | `src/ai_sdlc/cli.py` exposes `review` and `review-pr`; no `drift` subcommand exists. `boundaries.json:1-35` uses `rules[{name, source_roots, forbidden_prefixes}]` + `allowlist` (matching `scripts/check_boundaries.py`). `sdlc-guard.json` has `code_prefixes` and no `docs_root` key. Approved legacy specs cite `:line`/`:symbol` suffixes, CLI flags, `Move` / `Move / Modify` source paths (`Plan` col 1 + `git mv` / `->` desc), `gherkin` blocks, `Alternatives Considered` names, and bare dir tokens. `test_multi_tool_directives.py:449-452` asserts `drift-report/SKILL.md` contains `` `sdlc-guard.json` `` and forbids `"src/"` or `"scripts/"`. `agent_surfaces.py` caps skills at `<= 600` words and `AGENTS.md` at `<= 2500` words. `mypy-baseline.json` caps at 8 existing errors. Root `Makefile` invokes `python3` directly (no `$(PYTHON)`). | Implement pure Python 3.9+ stdlib `DriftDetector` (`src/ai_sdlc/tools/drift_detector.py`, `tools` layer) + `ai-sdlc drift` CLI (`0` new mypy errors), matching actual `boundaries.json` (`rules` + `allowlist`) and defaulting `docs_root = "docs"`. Apply empirically verified exclusion rules (strip CLI args and `:line`/`:symbol`, collect `Delete` + `Move`/`git mv`/`->` paths, skip `gherkin`/`diff` fences, `Alternatives Considered`, migration lines, placeholders, bare dirs) verified to yield **0 false `DRIFT-PATH-MISSING`, 0 `DRIFT-SYMBOL-MISSING`, 0 `DRIFT-CODE-UNTRACED`, and 0 `DRIFT-SPEC-UNIMPLEMENTED`** on `1249e05`. Wire `drift:` in root `Makefile` using `python3` matching `Makefile:113`, update `drift-report/SKILL.md` (`<= 450` words, `` `sdlc-guard.json` ``, no `"src/"`/`"scripts/"`), `AGENTS.md`, and `docs/FEATURE-MAP.md`. |

---

## 2. Functional Requirements & Acceptance Criteria (Gherkin)

### Capability A: Unified `bands.yaml`, `defaults.sigma` Honoring & Control-Band CLI

```gherkin
Feature: Unified control bands configuration and statistical sigma evaluation

  Scenario: BandDetector honors defaults.sigma, per-metric sigma overrides, and legacy/v2 configs
    Given a BandDetector configured with default_sigma {log: 1.0, diagnose: 1.5, act: 2.5}
    And a baseline of 7 points with mean 10.0 and stddev 1.0
    When evaluating current_value 12.6 for direction "upper" (or "increase") without a per-metric sigma override
    Then BandDetector returns Tier.ACT, action_required true, and action matching metric_config action_on_act/tier_3_action or "open_intent_pr"
    When evaluating current_value 12.6 with a per-metric sigma override {log: 1.0, diagnose: 2.0, act: 3.0}
    Then BandDetector returns Tier.DIAGNOSE, action_required true, and action "diagnose"
    When evaluating with min_absolute_change {enabled: true, percent: 10} (or float scalar) and relative change below threshold
    Then escalation is suppressed to Tier.LOG with action "log" and action_required false

  Scenario: BandDetector rejects invalid sigma bounds and insufficient baseline thresholds
    Given a sigma configuration where diagnose <= log, act <= diagnose, any sigma <= 0, boolean, or non-finite
    When constructing BandDetector or calling evaluate with that sigma config
    Then ValueError is raised with a clear validation diagnostic
    When min_baseline_points is less than 2
    Then ValueError is raised without performing division

  Scenario: check-control-bands parses unified bands.yaml and ingests JSON or CSV input on Python 3.9 stdlib
    Given a unified bands.yaml (version 2.0.0 with defaults.sigma and list metrics) in an environment without PyYAML
    And a JSON or CSV metric series file passed via --input
    When running python3 scripts/check-control-bands.py --input <path>
    Then the baseline and current values are evaluated for every matching configured metric
    And exit code is 0 when no metric triggers Tier.ACT, or 1 when any metric triggers Tier.ACT

  Scenario: check-control-bands preserves legacy dict bands.yaml and no-input smoke runs
    Given a legacy dict-shaped bands.yaml (metrics mapped by name with target or thresholds)
    When running python3 scripts/check-control-bands.py with no --input flag and no metric source files on disk
    Then schema validation and baseline self-check succeed cleanly with exit code 0

  Scenario: check-control-bands fails closed on malformed input or unknown schema errors
    Given a missing --input file path, malformed JSON/CSV, missing required metric/value columns, or negative sigma in bands.yaml
    When running python3 scripts/check-control-bands.py
    Then diagnostics are written to stderr and the process exits with code 2

  Scenario: check-control-bands --draft-incident generates non-clobbering Stage 1 incident intent on ACT breach
    Given an evaluated metric breaching Tier.ACT with action_on_act "draft_intent"
    And an existing docs/intent/<YYYY-MM-DD>-incident-daily-llm-cost-usd-intent.md on disk
    When running python3 scripts/check-control-bands.py --input <breach-file> --draft-incident
    Then a new Stage 1 incident intent is created at docs/intent/<YYYY-MM-DD>-incident-daily-llm-cost-usd-2-intent.md
    And its YAML front matter has kind: intent, status: proposed, and slug matching the filename stem
    And it includes a deterministic Out of Scope section and passes check_docs_chain.py without overwriting the existing file
    And when no metric breaches Tier.ACT, no file is created even with --draft-incident
```

### Capability B: Hardened Live Verification Receipts

```gherkin
Feature: Hardened HMAC key guarding, receipt TTL enforcement, and suite timeouts

  Scenario: Key resolution follows precedence and guards against tracked, worktree, symlinked, and permissive key files
    Given verify_live_receipt.py resolving key via --key-file > SDLC_LIVE_RECEIPT_KEY_FILE > SDLC_LIVE_RECEIPT_KEY > cfg["secret_file"]
    When --key-file or SDLC_LIVE_RECEIPT_KEY_FILE points outside the repository worktree with mode 0600 (no symlink in path or inside repo)
    Or default .git/sdlc-live-receipt.key inside .git metadata is used with mode 0600
    Or SDLC_LIVE_RECEIPT_KEY supplies a non-empty inline secret of at least 16 bytes
    Then key loading or creation succeeds cleanly with 0600 permissions and zero secret bytes in output
    When key path is a symlink (itself or any component inside repo), is tracked by git, lies inside repo worktree outside .git/, or has permissions (mode & 0077 != 0)
    Then verify_live_receipt.py rejects the key path with a BLOCKED stderr diagnostic and exits 1

  Scenario: Receipt verification enforces max_age_hours TTL and rejects future timestamps
    Given a valid HMAC-signed live verification receipt whose minted_at timestamp is 25 hours old
    When running verify_live_receipt.py --verify with max_age_hours 24 (via config, --max-age-hours, or agent_guard.py)
    Then verification fails with an expired-TTL diagnostic and exits 1
    Given a receipt with minted_at more than 300 seconds in the future or missing/naive timezone info
    When running verify_live_receipt.py --verify
    Then verification fails with a timestamp-skew/invalid-timestamp diagnostic and exits 1
    Given agent_guard.py configured with non-positive, boolean, or non-numeric live_receipt_max_age_hours
    When running a live-receipt-gated git/gh/ship action
    Then agent_guard.py fails closed with an invalid live_receipt_max_age_hours diagnostic

  Scenario: Suite execution enforces per-suite command timeouts during --mint
    Given a live-suites.json suite configured with timeout_seconds 1 (or --suite-timeout 1) whose command sleeps 5 seconds
    When running verify_live_receipt.py --mint
    Then the hung suite process is terminated on timeout
    And stderr names the suite and timeout limit clearly
    And verify_live_receipt.py exits 1 without writing or overwriting live-verification-receipt.json
```

### Capability C: Upgraded `evals/` Behavioral Harness & Clean-Tree Persistence

```gherkin
Feature: Assertion enforcement, behavioral eval fixtures, non-empty anti-contamination, and gitignored result persistence

  Scenario: run_evals enforces must_contain and must_not_contain alongside static and functional modes
    Given eval-config.json with valid must_contain and must_not_contain assertions (and "PDF" removed from eval-intent-synthesis)
    And existing type "functional" ReviewAgent snippet cases preserved
    When all expected tokens exist and no forbidden tokens appear in the target file
    Then run_evals.py passes the case
    When a required token is absent or a must_not_contain token is injected in a mutant fixture
    Then run_eval_case returns (False, errors) citing the missing or forbidden token

  Scenario: Behavioral eval fixtures validate real harness execution across Python 3.9+ and current Python
    Given type "behavioral" cases in root evals/eval-config.json (guard_blocking, control_bands_breach, live_receipt_ttl_and_key, drift_detector_audit)
    And type "behavioral" cases in bootstrap templates/eval-config.json (guard_blocking, control_bands_breach)
    When running python3 evals/run_evals.py in both .venv and Python 3.9 compat-py39 environments
    Then every behavioral case executes deterministically without PyYAML or PEP-604 union import crashes and exits 0

  Scenario: Eval run history persists to evals/last-results.json before integrity audit without dirtying git status
    Given evals/last-results.json ignored in root .gitignore, bootstrap gitignore.txt, and template.sh Phase C migration
    When running python3 evals/run_evals.py (or make eval)
    Then evals/last-results.json is atomically updated prior to running audit_eval_integrity.py
    And git status --porcelain remains clean

  Scenario: Manifest enforces non-empty forbidden_tokens, grader validation, and accurate SHA-256 dataset locks
    Given evals/manifest.json and bootstrap eval-manifest.json with non-empty canary tokens in anti_contamination.forbidden_tokens, updated SHA-256 locks, and behavioral + assertion reference/mutant grader_validation cases
    When running python3 scripts/audit_eval_integrity.py and python3 scripts/validate_eval_graders.py
    Then audit-eval-integrity verifies >= 1 dataset lock and >= 1 clean held-out token with exit 0
    And validate-eval-graders achieves 100% mutant catch rate
```

### Capability D: Deterministic `ai-sdlc drift` Audit CLI & Skill Wiring

```gherkin
Feature: Deterministic Stage 6 spec-vs-code drift auditing honoring boundaries.json

  Scenario: ai-sdlc drift reports clean status on aligned approved specs, plans, and code
    Given approved docs/specs/*.md, associated docs/plans/*.md, active code_prefixes from sdlc-guard.json, and boundaries.json rules/allowlist
    When running ai-sdlc drift --json
    Then output conforms to schema_version 1.0.0 with summary.error == 0, summary.warning == 0, passed == true, and exit code 0

  Scenario: ai-sdlc drift detects missing declared paths, missing symbols, untraced modules, unimplemented specs, and boundary violations
    Given an approved spec/non-delete plan referencing a missing code_prefixes path, a File Change Map module missing a declared top-level class/function, an unreferenced code file, an approved spec with no plan or code refs, or a layer import violating boundaries.json rules
    When running ai-sdlc drift --format json --strict
    Then JSON output includes DRIFT-PATH-MISSING, DRIFT-SYMBOL-MISSING, DRIFT-BOUNDARY (severity error), and DRIFT-CODE-UNTRACED / DRIFT-SPEC-UNIMPLEMENTED (severity warning) with spec_ref and code_ref pointers
    And --strict exits 1 when summary.error > 0 (or summary.total > 0 with --fail-on-warnings)
    And without --strict, exit code is 0 while printing all drift findings

  Scenario: Historical Delete, Move, and illustrative tokens do not trigger false drift errors
    Given approved historical specs citing paths deleted/moved via Plan Delete/Move rows or git mv/arrow mappings, CLI flags, :line suffixes, gherkin blocks, Alternatives Considered sections, or bare directory prefixes
    When running ai-sdlc drift --strict --fail-on-warnings against commit 1249e05
    Then zero false-positive DRIFT-PATH-MISSING, DRIFT-SYMBOL-MISSING, DRIFT-CODE-UNTRACED, or DRIFT-SPEC-UNIMPLEMENTED errors are emitted

  Scenario: Skill, Makefile, AGENTS.md, and FEATURE-MAP wiring satisfies all repository surface checks
    Given updated .agents/skills/drift-report/SKILL.md (containing `sdlc-guard.json`, <= 600 words, zero "src/" or "scripts/" substrings), root Makefile (check-bands and drift targets using python3), AGENTS.md, and docs/FEATURE-MAP.md
    When running python3 scripts/agent_surfaces.py check, python3 scripts/check_feature_map.py, python3 scripts/check_agents_md.py, and make typecheck
    Then all checks exit 0 with zero new mypy baseline errors
```

---

## 3. Architecture & Technical Design

### 3.1 System Architecture

```mermaid
flowchart TB
  subgraph Stage6["Stage 6 Closed-Loop & Evals"]
    BandsCfg["bands.yaml (unified v2.0.0)"]
    BandsCLI["scripts/check-control-bands.py (stdlib YAML + JSON/CSV)"]
    BandDet["src/ai_sdlc/tools/band_detector.py (defaults.sigma + bounds)"]
    IncDraft["docs/intent/YYYY-MM-DD-incident-*-intent.md"]
    DriftCLI["src/ai_sdlc/cli.py (ai-sdlc drift)"]
    DriftTool["src/ai_sdlc/tools/drift_detector.py"]
    BoundsCfg["boundaries.json & sdlc-guard.json"]
  end

  subgraph Receipts["Hardened Live Verification Gates"]
    KeyStore["Guarded HMAC Key (--key-file / env / .git/)"]
    ReceiptTool["scripts/verify_live_receipt.py (TTL + clock-skew + timeout)"]
    Guard["scripts/agent_guard.py (PreToolUse / Stop)"]
  end

  subgraph Evals["Behavioral Evaluation Harness"]
    EvalCfg["evals/eval-config.json"]
    EvalRun["evals/run_evals.py (assertions + functional + behavioral)"]
    EvalHist["evals/last-results.json (gitignored)"]
    EvalAudit["scripts/audit_eval_integrity.py (forbidden_tokens + SHA-256)"]
  end

  BandsCfg --> BandsCLI
  BandsCLI -->|"spec_from_file_location / fallback"| BandDet
  BandsCLI -->|"--draft-incident on ACT"| IncDraft
  BoundsCfg --> DriftTool
  DriftCLI --> DriftTool
  KeyStore --> ReceiptTool
  ReceiptTool -->|"--verify --max-age-hours"| Guard
  EvalCfg --> EvalRun
  EvalRun --> EvalHist
  EvalRun -.->|"behavioral checks"| Guard
  EvalRun -.->|"behavioral checks"| BandsCLI
  EvalRun -.->|"behavioral checks"| ReceiptTool
  EvalRun -.->|"spec_from_file_location"| DriftTool
  EvalHist --> EvalAudit
  EvalCfg --> EvalAudit
```

### 3.2 Control & Verification Flows

```mermaid
sequenceDiagram
  participant Maintainer as "Maintainer / CI"
  participant Bands as "check-control-bands.py"
  participant Receipt as "verify_live_receipt.py"
  participant Guard as "agent_guard.py"
  participant Evals as "evals/run_evals.py"
  participant Drift as "ai-sdlc drift"

  Maintainer->>Bands: "--input telemetry.json --draft-incident"
  Bands->>Bands: "Parse bands.yaml & validate sigma bounds"
  alt "Metric z >= sigma.act"
    Bands-->>Maintainer: "Write non-clobbering Stage 1 intent (status: proposed), exit 1"
  else "Nominal / LOG"
    Bands-->>Maintainer: "Report LOG / DIAGNOSE status, exit 0"
  end

  Maintainer->>Receipt: "--mint --key-file <guarded-key>"
  Receipt->>Receipt: "Validate non-symlink, non-tracked, 0600 key"
  Receipt->>Receipt: "Run suite commands with per-suite timeout_seconds"
  Receipt-->>Maintainer: "Write signed receipt (UTC minted_at) or abort on timeout"

  Maintainer->>Guard: "git commit / gh pr create / ship"
  Guard->>Receipt: "--verify --max-age-hours <N>"
  Receipt->>Receipt: "Check HMAC, input_sha256, minted_at TTL <= max_age_hours, skew <= 300s"
  Receipt-->>Guard: "Exit 0 (valid) or Exit 1 (expired/tampered/insecure)"

  Maintainer->>Evals: "make eval"
  Evals->>Evals: "Run static assertions, functional & behavioral fixtures (py3.9+ safe)"
  Evals->>Evals: "Persist evals/last-results.json (gitignored), then audit integrity"
  Evals-->>Maintainer: "Exit 0 (clean git status)"

  Maintainer->>Drift: "ai-sdlc drift --format json --strict"
  Drift->>Drift: "Scan docs/specs, docs/plans, code_prefixes, boundaries.json"
  Drift-->>Maintainer: "Emit Markdown/JSON findings & exit 0/1/2"
```

### 3.3 Data Models, Schemas & CLI Contracts

#### 3.3.1 Unified `bands.yaml` Schema (`version: "2.0.0"`)

Both root `bands.yaml` and `scripts/bootstrap/templates/bands.yaml` use this exact schema:

```yaml
version: "2.0.0"

defaults:
  baseline_days: 30
  min_baseline_points: 7
  sigma:
    log: 1.0
    diagnose: 2.0
    act: 3.0
  min_absolute_change:
    enabled: true
    percent: 10

metrics:
  - name: daily_llm_cost_usd # root starter; template uses test_failure_count & coverage_percentage
    description: "Total daily LLM token expenditure across evals and CI runs."
    source: "evals/telemetry.json"
    unit: "USD"
    direction: "upper"       # upper | lower | both (legacy increase | decrease aliased)
    severity: "high"         # low | medium | high | critical
    action_on_act: "draft_intent" # draft_intent | log_only | fail_ci
    # Optional per-metric overrides:
    # min_baseline_points: 7
    # sigma:
    #   log: 1.0
    #   diagnose: 2.0
    #   act: 3.0
```

- **Template `metrics` entries (`scripts/bootstrap/templates/bands.yaml`)**:
  1. `name: test_failure_count`, `source: "ci/test-metrics.json"`, `unit: "count"`, `direction: "upper"`, `severity: "high"`, `action_on_act: "draft_intent"`.
  2. `name: coverage_percentage`, `source: "ci/coverage-metrics.json"`, `unit: "percent"`, `direction: "lower"`, `severity: "medium"`, `action_on_act: "draft_intent"`.
- **Legacy Compatibility Normalization**: If a user-customized `bands.yaml` uses dict-shaped `metrics: { <metric_name>: { target?, upper_threshold_3sigma?, lower_threshold_3sigma?, direction?, sigma?, tier_3_action?, min_absolute_change? } }`, `scripts/check-control-bands.py` converts each entry to canonical list form (`direction`: `"lower"` when `lower_threshold_3sigma` is present without `upper_threshold_3sigma`, otherwise `"upper"`, preserving any `sigma`, `tier_3_action`, and `min_absolute_change` overrides) before evaluation.

#### 3.3.2 `--input <path>` Telemetry Input Schemas (`scripts/check-control-bands.py`)

Accepted JSON shapes (`.json` or `--format json`):
1. **Metric Map**: `{ "<metric_name>": { "current": <float>, "baseline": [<float>, ...] } }` or `{ "<metric_name>": [<float>, ..., <float>] }` (minimum 1 numeric point; last value is `current`, prior values are `baseline`).
2. **Record Array**: `[ { "metric": "<name>", "value": <float>, "timestamp": "<optional ISO-8601>" }, ... ]` (if `timestamp` is present on all records for a metric, sort chronologically before splitting `[0..-2]` as `baseline` and `[-1]` as `current`).

Accepted CSV format (`.csv` or `--format csv`):
- Header row required with columns `metric,value` or `metric,timestamp,value` (order-independent by header name, case-sensitive lowercase).
- Empty CSV, missing required header columns, or non-numeric `value` values fail closed with exit code `2`.

#### 3.3.3 `verify_live_receipt.py` Configuration & CLI Additions

- `live-suites.json` & `docs/templates/live-suites.template.json` schema additions (all optional with safe defaults):
  - `"max_age_hours": 24` (`float > 0`, enforced during `--verify`)
  - `"default_timeout_seconds": 300` (`float > 0`, applied per suite during `--mint`)
  - Per-suite `"timeout_seconds": 60` (`float > 0`, overrides `default_timeout_seconds`)
- CLI flags added to `scripts/verify_live_receipt.py`:
  - `--key-file <path>`: explicit HMAC key path
  - `--max-age-hours <float>`: override `cfg["max_age_hours"]` during `--verify`
  - `--suite-timeout <float>`: override per-suite timeout during `--mint`
- `sdlc-guard.json`, `scripts/bootstrap/template.sh:897-935` heredoc, and `scripts/agent_guard.py` `DEFAULT_CONFIG`:
  - `"live_receipt_max_age_hours": 24`

#### 3.3.4 `eval-config.json` & `evals/last-results.json` Schema

- Supported `evals[]` entry `"type"` (and optional `"mode"` alias) values in `evals/run_evals.py`:
  1. `"static"` (default; optional `"mode": "check_file"`): resolves `target` explicitly if set or by `id` substring (`intent` -> `intent.template.md`, `spec` -> `spec.template.md`, `plan` -> `plan.template.md`, else `AGENTS.md`), verifying `required_sections`, `must_contain`, and `must_not_contain`.
  2. `"functional"`: invokes `ReviewAgent.review_code(input_snippet, file_path="eval_snippet.py")` and asserts `expected_verdict` (`PASS` / `BLOCKED`).
  3. `"behavioral"` (optional `"mode": "check_behavior"`): dispatches `eval_case["behavior"]` (`guard_blocking`, `control_bands_breach`, `live_receipt_ttl_and_key`, `drift_detector_audit`).
- Persisted `evals/last-results.json` schema compatible with `scripts/audit_eval_integrity.py`:

```json
{
  "schema_version": "1.0.0",
  "runs": [
    {
      "timestamp": "2026-12-06T00:00:00+00:00",
      "total": 9,
      "passed": 9,
      "failed": 0,
      "pass_rate": 1.0,
      "cases": [
        {
          "id": "eval-intent-synthesis",
          "type": "static",
          "passed": true,
          "errors": []
        }
      ]
    }
  ]
}
```

Retain at most the trailing `50` entries in `runs` via atomic write (`NamedTemporaryFile` in target dir + `os.replace`).

#### 3.3.5 `ai-sdlc drift` JSON Schema (`schema_version: "1.0.0"`)

```json
{
  "schema_version": "1.0.0",
  "repo_root": "/abs/path/to/repo",
  "specs_scanned": 14,
  "plans_scanned": 12,
  "code_files_scanned": 38,
  "boundaries_checked": true,
  "summary": {
    "error": 0,
    "warning": 0,
    "total": 0
  },
  "passed": true,
  "findings": [
    {
      "rule_id": "DRIFT-PATH-MISSING",
      "severity": "error",
      "category": "missing_declared_path",
      "spec_ref": "docs/specs/example-design.md:§3",
      "code_ref": "src/ai_sdlc/missing.py:1",
      "message": "Approved spec references 'src/ai_sdlc/missing.py' under code_prefixes, which does not exist on disk."
    }
  ]
}
```

### 3.4 Component Specifications (Zero-Decision)

#### (a) Control Bands (`src/ai_sdlc/tools/band_detector.py`, `scripts/check-control-bands.py`, `bands.yaml`)

1. **`BandDetector` (`src/ai_sdlc/tools/band_detector.py`)**:
   - Signature: `BandDetector.__init__(self, default_sigma: Optional[Dict[str, float]] = None, min_baseline_points: int = 7)` and `evaluate(self, current_value: float, baseline_points: List[float], metric_config: dict) -> BandResult` (preserving zero-arg `BandDetector()` calls).
   - Sigma resolution precedence per `evaluate` call:
     1. Base defaults: `{"log": 1.0, "diagnose": 2.0, "act": 3.0}`
     2. Merge `self.default_sigma` (if provided)
     3. Merge `metric_config.get("defaults", {}).get("sigma")` (if dict)
     4. Merge `metric_config.get("sigma")` (if dict)
   - Validation (`_validate_sigma_and_min_points`): Reject `bool` values, non-numeric types, `math.isnan`/`math.isinf`, any threshold `<= 0`, any violation of `sigma["log"] < sigma["diagnose"] < sigma["act"]`, and `min_points < 2` by raising `ValueError`. Validate both in `__init__` (if `default_sigma` or `min_baseline_points` passed) and in `evaluate`.
   - Direction & `min_absolute_change` normalization:
     - Alias `"increase"` -> `"upper"` and `"decrease"` -> `"lower"` alongside `"upper" | "lower" | "both"` (default `"both"` when omitted).
     - `min_absolute_change`:
       - If scalar `int | float` (not `bool`): use `abs_threshold = float(val)`.
       - If dict `{"enabled": bool, "percent": int | float}` (or resolved from `metric_config.get("defaults", {}).get("min_absolute_change")`): when `enabled` is false, `abs_threshold = 0.0`; when `enabled` is true, `abs_threshold = abs(mean) * (float(percent) / 100.0)` (yielding `0.0` safely when `mean == 0.0`).
   - Tier & `BandResult.action` classification (preserving existing `Tier` enum `INSUFFICIENT_DATA | LOG | DIAGNOSE | ACT`):
     - `len(baseline_points) < min_points` -> `Tier.INSUFFICIENT_DATA` (`action="none"` matching existing `band_detector.py`, `action_required=False`).
     - When `stddev == 0.0`: if `current_value == mean` OR non-breach side (`"upper"` with `current_value <= mean`; `"lower"` with `current_value >= mean`), return `Tier.LOG` (`action="log"`, `action_required=False`). Only directional divergence (`"upper"` & `current > mean`; `"lower"` & `current < mean`; `"both"` & `current != mean`) exceeding `abs_threshold` escalates to `Tier.ACT`.
     - Directional `relevant_z`: `"upper"` -> `z_score`, `"lower"` -> `-z_score`, `"both"` -> `abs(z_score)`.
     - Suppression check: if `abs_threshold > 0` and `abs(current_value - mean) < abs_threshold` -> return `Tier.LOG` (`action="log"`, `action_required=False`).
     - `relevant_z >= sigma_act` -> `Tier.ACT` (`action=str(metric_config.get("action_on_act") or metric_config.get("tier_3_action") or "open_intent_pr")`, `action_required=True`).
     - `relevant_z >= sigma_diagnose` -> `Tier.DIAGNOSE` (`action="diagnose"`, `action_required=True`).
     - `relevant_z >= sigma_log` -> `Tier.LOG` (`action="log"`, `action_required=False`, `message` notes `LOG band >= {sigma_log:.2f}σ`).
     - `relevant_z < sigma_log` -> `Tier.LOG` (`action="log"`, `action_required=False`, `message` notes `Within baseline < {sigma_log:.2f}σ`).
2. **Pure Stdlib YAML & Layout Resolution (`scripts/check-control-bands.py` + `scripts/bootstrap/templates/check-control-bands.py`)**:
   - Implement deterministic indentation-based YAML parser (`_parse_bands_yaml`) handling comments (`# ...`), blank lines, nested dicts (`defaults`, `sigma`, `min_absolute_change`), lists of mappings (`metrics: - name: ...`), scalars (`bool`, `int`, `float`, quoted strings), and legacy dict `metrics: { name: { ... } }` while rejecting tabs (`\t`) and malformed indentation with exit `2`. Zero `import yaml` requirement so `compat-py39` and downstream bootstrapped repos never fail.
   - Load `BandDetector` without touching `src/ai_sdlc/tools/__init__.py` by searching candidate module paths `[repo_root / "src" / "ai_sdlc" / "tools" / "band_detector.py", repo_root / "src" / "tools" / "band_detector.py"]` via `importlib.util.spec_from_file_location`. If neither file exists (e.g., non-Python bootstrapped repo), use an identical built-in pure-stdlib `BandEvaluator` fallback enforcing the exact same `defaults.sigma` bounds, direction aliases, and Z-score math.
   - CLI options:
     - `--repo-root <path>` (default `.`)
     - `--config <path>` (default auto-resolved `bands.yaml` or `.sdlc/bands.yaml`)
     - `--input <path>` (optional JSON/CSV series path)
     - `--format auto|json|csv` (default `auto` from extension)
     - `--draft-incident` (creates non-clobbering Stage 1 incident draft on `Tier.ACT` breach)
     - `--output-dir <path>` (defaults strictly to `repo_root / "docs" / "intent"`)
     - `--json` (emit structured machine summary to stdout)
   - Execution & Exit Codes:
     - Invalid config, bad sigma bounds, missing `--input` path, or malformed JSON/CSV -> print diagnostic to stderr, exit `2`.
     - With `--input`: evaluate all configured metrics present in input (fail exit `2` if input contains zero metrics matching `bands.yaml`). Exit `1` if any evaluated metric triggers `Tier.ACT` (`action_on_act != "log_only"`), else exit `0`.
     - Without `--input`: if any configured `metric["source"]` path exists on disk (JSON/CSV), evaluate those existing sources; otherwise execute deterministic config validation + baseline self-check using parsed `defaults.sigma` and exit `0` cleanly.
   - **`--draft-incident` Formatting & Collision Prevention**:
     - Slug generation: lowercase ASCII `[a-z0-9-]+` derived from `f"incident-{metric_slug}"` (collapsing underscores/non-alphanum to `-`).
     - Base path: `<output_dir>/<YYYY-MM-DD>-incident-<metric_slug>-intent.md` (creating `output_dir` with `mkdir(parents=True, exist_ok=True)`). If that path already exists on disk, iterate `-2`, `-3`, ... (`<YYYY-MM-DD>-incident-<metric_slug>-2-intent.md`) until unused; compute `slug` in YAML front matter directly from the chosen filename (`filename` stripping `<YYYY-MM-DD>-` prefix and `-intent.md` suffix).
     - Content uses `docs/templates/incident-intent.template.md` structure with YAML front matter `kind: intent`, `status: proposed`, sections 1–5 (metric name, baseline mean, stddev, `z_score`, `sigma.act`, current value), AND a deterministic `## 6. Out of Scope` section so every drafted incident intent passes `check_docs_chain.py`. Write atomically with `os.O_CREAT | os.O_EXCL`.

#### (b) Live Verification Receipt Hardening (`scripts/verify_live_receipt.py`, `scripts/agent_guard.py`)

1. **Key Precedence, Path & Permission Validation (`_resolve_and_validate_key_secret`)**:
   - Resolution order:
     1. `--key-file <path>` (file-path checks enforced)
     2. `SDLC_LIVE_RECEIPT_KEY_FILE` env var if non-empty (file-path checks enforced)
     3. `SDLC_LIVE_RECEIPT_KEY` env var if non-empty (inline secret already supported at `verify_live_receipt.py:104-106`; skips filesystem path/perm checks when inline, must be `>= 16` UTF-8 bytes after `.strip()`, else exit `1`)
     4. `cfg.get("secret_file", ".git/sdlc-live-receipt.key")` (file-path checks enforced)
   - Symlink Guard (on file-based keys): inspect `os.path.islink(candidate)` AND every intermediate component strictly relative inside `repo` (skipping system mount parents outside `repo` so macOS `$TMPDIR` `/var -> /private/var` is never falsely flagged); reject any symlink with `verify-live-receipt: BLOCKED: key path must not be a symlink`.
   - Containment & Tracking Guard:
     - Resolve `repo_resolved = repo.resolve()` and `git_dir_resolved = (repo / ".git").resolve()`.
     - Resolve `key_resolved = candidate.parent.resolve() / candidate.name`.
     - If `(repo / ".git").exists()`, run `git -C <repo> ls-files --error-unmatch <candidate>`; if exit code is `0`, reject (`BLOCKED: key file is tracked by git`).
     - Reject any `key_resolved` that falls inside `repo_resolved` UNLESS it lies inside `git_dir_resolved` (`.git/` metadata). External paths (e.g. `~/.config/ai-sdlc/` or `$TMPDIR`) and `.git/` paths are allowed.
   - Permissions Guard:
     - When `create=True` and key does not yet exist: ensure parent dir exists (`0o700` outside `.git/`), generate 32 random bytes (`secrets.token_bytes(32)`), write via `os.open(key_resolved, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)`.
     - When key already exists: inspect `os.stat(key_resolved)` (`follow_symlinks=False`), reject non-regular files (`not stat.S_ISREG(st.st_mode)`), empty/short keys (`st.st_size < 16`), and POSIX modes where `stat.S_IMODE(st.st_mode) & 0o077 != 0` (`BLOCKED: insecure key permissions ... expected 0600`).
2. **Timestamp TTL & Future Clock-Skew Check (`_validate_receipt_timestamp`)**:
   - Constant: `_CLOCK_SKEW_TOLERANCE_SECONDS = 300.0`.
   - Resolve `max_age_hours`: CLI `--max-age-hours` (when provided) > `cfg.get("max_age_hours", 24)`. Validate `not isinstance(max_age_hours, bool)` and `float(max_age_hours) > 0`, else fail closed exit `1`.
   - Extract timestamp: `ts_raw = receipt.get("minted_at") or receipt.get("generated_at")` (matching `mint_receipt` field `"minted_at"` with backwards fallback `"generated_at"`). Handle trailing `"Z"` via `.replace("Z", "+00:00")`; reject missing, non-string, unparseable, or timezone-naive (`dt.tzinfo is None`) timestamps with exit `1`.
   - Compute `now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)` and `age_seconds = (now_utc - dt.astimezone(timezone.utc)).total_seconds()`.
   - Reject `age_seconds < -_CLOCK_SKEW_TOLERANCE_SECONDS` (`receipt timestamp is in the future beyond 300s clock-skew tolerance`), exit `1`.
   - Reject `age_seconds > float(max_age_hours) * 3600.0` (`receipt expired: age {age_hours:.2f}h exceeds max_age_hours {max_age_hours}`), exit `1`.
   - Testability signature: `verify_receipt(repo: pathlib.Path, cfg: dict[str, Any], *, for_pr: bool = False, for_ship: bool = False, plan: str | None = None, key_file: str | None = None, max_age_hours: float | None = None, now: datetime | None = None) -> int`.
3. **Per-Suite Execution Timeouts (`mint_receipt`)**:
   - Each suite resolves `timeout_val = cli_timeout if cli_timeout is not None else (suite.get("timeout_seconds") or cfg.get("default_timeout_seconds", 300))`. Reject bool/non-positive `timeout_val`.
   - Pass `timeout=float(timeout_val)` to `subprocess.run(...)`. Catch `subprocess.TimeoutExpired as exc`: print `"verify-live-receipt: ERROR: suite '{name}' timed out after {timeout_val}s"` plus up to 500 chars of sanitized stdout/stderr (no secret values) to stderr and return `1` before writing `receipt_path`.
4. **Guard Integration (`scripts/agent_guard.py`, `sdlc-guard.json`, `scripts/bootstrap/template.sh`)**:
   - Add `"live_receipt_max_age_hours": 24` to `DEFAULT_CONFIG` in `scripts/agent_guard.py` (and `sdlc-guard.json` + `scripts/bootstrap/template.sh:932-934` heredoc in Track E).
   - Validate `cfg.get("live_receipt_max_age_hours", 24)` fail-closed in `agent_guard.py`: if boolean, non-numeric, or `<= 0` (or `NaN`/`Inf`), **block immediately** with clear `invalid live_receipt_max_age_hours` reason without silently dropping `--max-age-hours`. Otherwise pass `["--max-age-hours", str(max_age)]` to `_run_gate_script` invocations of `verify_live_receipt.py --verify`. Update `_SAFE_RECEIPT_READ_CMD` so `--max-age-hours` / `--key-file` / `--verify` diagnostic commands remain permitted cleanly.

#### (c) Evaluation Harness (`evals/` & `scripts/bootstrap/templates/`)

1. **`must_contain` / `must_not_contain` Enforcement & Config Compatibility (`run_evals.py`)**:
   - Inside `run_eval_case(eval_case: dict[str, Any], root_dir: pathlib.Path) -> tuple[bool, list[str]]`:
     - Preserve `eval_type = eval_case.get("type")` defaulting to `"static"` when omitted (`mode == "check_behavior"` aliases `"type": "behavioral"`; `mode == "check_file"` aliases `"type": "static"`).
     - On `"static"` / `"check_file"`: resolve explicit `eval_case["target"]` if provided, otherwise existing routing (`intent` -> `intent.template.md`, `spec` -> `spec.template.md`, `plan` -> `plan.template.md`, else `AGENTS.md`). Verify `required_sections` (case-insensitive), `must_contain`, and `must_not_contain` (exact substring by default, case-insensitive when `case_sensitive: false`).
     - On `"functional"`: preserve existing `ReviewAgent().review_code(snippet, file_path="eval_snippet.py")` assertion (guard lazy import of `ai_sdlc.agent.review_agent` so pure-stdlib behavioral/static checks on `compat-py39` never fail if `functional` is absent).
     - Update `evals/eval-config.json` `eval-intent-synthesis` `must_contain` from `["PDF", "billing", "PII", "auth"]` to `["billing", "PII", "auth", "Out of Scope"]` (matching `docs/templates/intent.template.md`) and verify all static/functional assertions pass.
2. **Behavioral Eval Cases (`type: "behavioral"` / `mode: "check_behavior"`)**:
   - Keep both `evals/run_evals.py` and `scripts/bootstrap/templates/run_evals.py` 100% Python 3.9+ stdlib (`from __future__ import annotations`, no `PyYAML`, no top-level `ai_sdlc.tools.__init__` import).
   - Resolve scripts dynamically inside `templates/run_evals.py` and root `evals/run_evals.py` (`root / ".sdlc" / "scripts" / name` falling back to `root / "scripts" / name` — **zero** `@SDLC_SCRIPTS_REL@` template placeholders).
   - Implement behavioral handlers keyed by `eval_case["behavior"]`:
     - **`guard_blocking`**: Subprocess `PreToolUse` `Write` test against `agent_guard.py` in `tempfile.TemporaryDirectory()`: verifies code-prefix write with draft spec / missing plan exits `2`, and valid intent write exits `0`.
     - **`control_bands_breach`**: Subprocess test against `check-control-bands.py` with synthetic JSON series in `tempfile.TemporaryDirectory()`: verifies `Tier.ACT` breach exits `1`, `--draft-incident --output-dir <tmp>` writes `status: proposed` intent and appends `-2` on second run without overwriting, and nominal series exits `0`.
     - **`live_receipt_ttl_and_key`**: Subprocess test against `verify_live_receipt.py` in `tempfile.TemporaryDirectory()` git repo: verifies `--mint` + `--verify` exits `0`, expired `--max-age-hours` exits `1`, and `0o644` / tracked key exits `1`. (Enabled in root `evals/eval-config.json`; omitted from default `templates/eval-config.json` because optional `--no-live-gate` bootstrapped repos do not install `verify_live_receipt.py`; if invoked explicitly when `enable_live_receipt_gate == false` and script absent, fails only if `enable_live_receipt_gate == true`).
     - **`drift_detector_audit`** *(root `evals/eval-config.json`)*: Loads `src/ai_sdlc/tools/drift_detector.py` via `importlib.util.spec_from_file_location` (works identically on Python 3.9 `compat-py39` and Python 3.14) against a synthetic `TemporaryDirectory()` repo with an approved spec referencing one missing path + one `boundaries.json` violation, verifying `DRIFT-PATH-MISSING` and `DRIFT-BOUNDARY` findings with `strict passed == False`.
     - Every behavioral fixture uses synthetic non-credential inputs (`0` `SecretScannerTool` hits).
3. **Result Persistence Ordering, `.gitignore`, Anti-Contamination Tokens & `grader_validation`**:
   - Execution order in `evals/run_evals.py` `main()`:
     1. Run all configured eval cases (`static`, `functional`, `behavioral`).
     2. Atomically write/append run summary (trailing `50` runs) to `evals/last-results.json` (`--results-file` override; `--no-write-results` opt-out) **before** integrity validation.
     3. Exit `1` if `failed > 0`.
     4. Unless `--skip-integrity` is passed, execute `audit_eval_integrity.py` (`saturation.fail_on_saturated: false` remains configured cleanly) and `validate_eval_graders.py`.
   - Ignore `evals/last-results.json` in root `.gitignore`, `scripts/bootstrap/templates/gitignore.txt`, and `scripts/bootstrap/template.sh` Phase C `.gitignore` migrator (idempotent append).
   - Populate `anti_contamination.forbidden_tokens` in both `evals/manifest.json` (Track E) and `scripts/bootstrap/templates/eval-manifest.json` (Track C) with 3 non-empty canary tokens (`"__AI_SDLC_EVAL_CANARY_STAGE6_ALPHA__"`, `"__AI_SDLC_EVAL_CANARY_BANDS_BRAVO__"`, `"__AI_SDLC_EVAL_CANARY_DRIFT_CHARLIE__"`). Add `grader_validation` entries covering assertions and behaviors: `reference_cases` (`ref-intent-assertions` with `type: "static"`, `must_contain: ["Problem Statement", "Out of Scope"]`, `must_not_contain: ["fake implementation"]`; and `ref-guard-blocking-behavior` with `type: "behavioral"`, `behavior: "guard_blocking"`), plus `planted_fault_mutants` (`mutant-missing-must-contain` with `type: "static"`, `id: "eval-intent-mutant"`, `must_contain: ["NONEXISTENT_TOKEN_404"]`; `mutant-forbidden-must-not-contain` with `type: "static"`, `id: "eval-intent-mutant"`, `must_not_contain: ["Problem Statement"]`; and `mutant-unknown-behavior` with `type: "behavioral"`, `behavior: "nonexistent_behavior_404"`), and update SHA-256 dataset locks (`--update-manifest` in Track E for root `evals/manifest.json`; exact SHA-256 of `scripts/bootstrap/templates/eval-config.json` in Track C for `scripts/bootstrap/templates/eval-manifest.json`).
   - Preserve `test_bootstrap_embed_parity.py` lock counts (`verbatim == 38`, `tokenized == 13`) in `scripts/bootstrap/embeds.json`.

#### (d) `ai-sdlc drift` CLI Subcommand & Wiring

1. **`DriftDetector` (`src/ai_sdlc/tools/drift_detector.py`, `tools` layer)**:
   - Pure Python 3.9+ stdlib (`from __future__ import annotations`, `ast`, `dataclasses`, `json`, `pathlib`, `re`). Must NOT import `ai_sdlc.agent`, `ai_sdlc.cli`, `secret_scanner`, or third-party dependencies (`0` new mypy errors, loadable via `spec_from_file_location` on Python 3.9).
   - Export `DriftDetector`, `DriftFinding`, and `DriftReport` in `drift_detector.py`, and re-export `DriftDetector` in `src/ai_sdlc/tools/__init__.py` (`__all__`).
   - **Audit Rules & Zero-False-Positive Pipeline**:
     1. Resolve guard config (`--guard-config`, `sdlc-guard.json`, or `.sdlc/guard.json`) for `code_prefixes` (default `["src/", "scripts/"]`), set `docs_root = "docs"` (`repo_root / "docs"`), and load `boundaries.json` (`rules[{name, source_roots, forbidden_prefixes}]` + `allowlist`) matching `scripts/check_boundaries.py`.
     2. Collect approved specs (`docs/specs/*.md`, excluding `README.md` and `*template*`, matching `status: approved` front matter or `**Status**: Approved` header) and plans (`docs/plans/*.md`, excluding `README.md`, `00-ROADMAP.md`, `*template*`).
     3. Build **Moved / Deleted Path Exclusion Set** from all `approved`, `in-progress`, and `shipped` (`COMPLETED`) plans: col-1 backticked paths whose `Change Type` contains `Delete` or `Move`, `git mv <old> <new>` and `` `<old>` -> `<new>` `` / `` `<old>` → `<new>` `` source paths in the `Purpose / Description` column, and legacy `src/<rel>` for `src/ai_sdlc/<rel>` `Move` rows.
     4. **Approved Specs vs Disk (`DRIFT-PATH-MISSING`, `error`)**: Scan approved specs line by line, skipping ````gherkin``` / ````diff``` fenced blocks, `## Alternatives Considered` sections, and migration/deprecation prose lines (`→`, ` -> `, or `\b(Moved to|Replaced by|Removed|Superseded|legacy|Delete)\b`). For each backticked token: take first whitespace-separated segment, strip `:line` / `:symbol` suffix, skip tokens matching globs/placeholders (`*?<>[]{}`, `...`, single-char filenames like `scripts/x`), skip bare directory prefixes (ending with `/` or lacking a filename extension in the final segment unless exact root filename in `code_prefixes`), and flag remaining `code_prefixes` paths that neither exist on disk nor appear in the Moved/Deleted set (`spec_ref="<spec>:<line>"`, `code_ref="<path>:1"`).
     5. **Declared Python Symbols (`DRIFT-SYMBOL-MISSING`, `error`)**: On non-excluded lines with exactly 1 `.py` path under `code_prefixes` and explicit backticked `` `class Name` `` or `` `def name` `` declarations, verify via `ast.parse` that those symbols exist in the target file.
     6. **Unreferenced Approved Specs (`DRIFT-SPEC-UNIMPLEMENTED`, `warning`)**: Approved specs with zero matching plan (`parent` / filename / stem match) AND zero existing referenced `code_prefixes` files.
     7. **Untraced Code Modules (`DRIFT-CODE-UNTRACED`, `warning`)**: Collect `.py` / `.sh` / `.ts` / `.js` / `.go` / `.rs` files under `code_prefixes` (excluding `__init__.py`, `__pycache__/`, `.venv/`, `tests/`, `templates/`), flagging files whose repo-relative path never appears in any approved spec or active/approved/shipped plan.
     8. **Boundary Layer Audit (`DRIFT-BOUNDARY`, `error`)**: Execute `boundaries.json` `rules` + `allowlist` AST import checks across `rules[].source_roots` identically to `scripts/check_boundaries.py`.
2. **CLI Integration (`src/ai_sdlc/cli.py`)**:
   - Subparser `drift` with `--repo-root`, `--guard-config`, `--format markdown|text|json` (default `markdown`), `--json` (`store_true`), `--strict` (`store_true`, exits `1` when `summary.error > 0`), and `--fail-on-warnings` (`store_true`, exits `1` under `--strict` when `summary.total > 0`). Invalid `--repo-root` or malformed config exits `2`.
3. **Repository Wiring**:
   - `.agents/skills/drift-report/SKILL.md`: Direct agents to execute `ai-sdlc drift` (`make drift` / `python3 -m ai_sdlc.cli drift`) first, then audit semantic drift across `code_prefixes` from `` `sdlc-guard.json` ``. Retain `` `sdlc-guard.json` ``, keep `<= 450` words (`<= 600` cap), keep `## Do NOT use when` and `## Output checklist`, and contain **zero** `"src/"` or `"scripts/"` substrings (`tests/unit/test_multi_tool_directives.py:449-452`).
   - Root `Makefile`: Add `check-bands` and `drift` to `.PHONY` and targets:
     - `check-bands:` `@PYTHONPATH="$${PYTHONPATH:+$${PYTHONPATH}:}src" python3 scripts/check-control-bands.py`
     - `drift:` `@PYTHONPATH="$${PYTHONPATH:+$${PYTHONPATH}:}src" python3 -m ai_sdlc.cli drift`
   - `AGENTS.md`: Document `make drift` / `ai-sdlc drift` and `make check-bands` in Essential Commands and Stage 6 of SDLC Trigger Matrix (`< 2500` words; valid backticked paths).
   - `docs/FEATURE-MAP.md`: Add Phase 6 closed-loop capabilities matching disk paths (`check_feature_map.py`).

### 3.5 Parallel Track Split, Stop-Gate Protocol & Integration Order

#### Coordinator Pre-Flight & Stop-Gate Protocol (`sdlc-guard.json`)
`sdlc-guard.json` enables `enable_stop_gate: true`, causing `agent_guard.py` Stop hooks to run `build_bootstrap.py --check` in **both** the primary worktree and any `workspace: "share"` clone (`agent_guard.py:3858-3905`). Modifying packed scripts/templates temporarily causes `build_bootstrap.py --check` drift until Track E rebuilds `bootstrap.sh`:
1. **Coordinator Pre-Flight**: Temporarily sets `"enable_stop_gate": false` in `sdlc-guard.json` on the working branch before spawning Tracks A–D (required regardless of whether `workspace: "share"` is used).
2. **Parallel Execution (Tracks A, B, C, D)**: Run simultaneously on 100% file-disjoint sets. None of Tracks A–D touch `sdlc-guard.json`, root `evals/eval-config.json`, root `evals/manifest.json`, `scripts/bootstrap/template.sh`, `scripts/bootstrap/corpus.json`, `bootstrap.sh`, `Makefile`, `AGENTS.md`, `docs/FEATURE-MAP.md`, or `docs/INDEX.md`.
3. **Sequential Integration (Track E)**: Runs after Tracks A–D land, completing root eval registration, `template.sh` heredoc + Phase C `.gitignore` updates, corpus refresh, bootstrap rebuild, surface sync, `sdlc-guard.json` update (`"live_receipt_max_age_hours": 24` and `"enable_stop_gate": true` restored with zero unintended diff), and full verification.

#### File-Disjoint Ownership Matrix

| Track | Scope | Mode | Exclusive File Ownership (`Create \| Modify`) | Track-Local Gates |
| :--- | :--- | :--- | :--- | :--- |
| **Track A (`bands-and-sigma`)** | Scope (a) | Parallel | `bands.yaml` (Modify), `src/ai_sdlc/tools/band_detector.py` (Modify), `scripts/check-control-bands.py` (Modify), `scripts/bootstrap/templates/bands.yaml` (Modify), `scripts/bootstrap/templates/check-control-bands.py` (Modify), `tests/unit/test_band_detector.py` (Modify), `tests/unit/test_check_control_bands.py` (Create) | `pytest tests/unit/test_band_detector.py tests/unit/test_check_control_bands.py tests/unit/test_sdlc_layout_resolution.py`, `/usr/bin/python3 scripts/check-control-bands.py`, `mypy` on `band_detector.py` |
| **Track B (`receipt-hardening`)** | Scope (b) | Parallel | `scripts/verify_live_receipt.py` (Modify), `scripts/agent_guard.py` (Modify — receipt TTL/key validation & args only), `scripts/bootstrap/templates/live-suites.json` (Modify), `docs/templates/live-suites.template.json` (Modify), `tests/unit/test_verify_live_receipt.py` (Modify) | `pytest tests/unit/test_verify_live_receipt.py tests/unit/test_agent_guard.py`, `/usr/bin/python3 scripts/verify_live_receipt.py` smoke check |
| **Track C (`evals-harness`)** | Scope (c) runner + bootstrap templates | Parallel | `evals/run_evals.py` (Modify), `evals/README.md` (Modify), `scripts/bootstrap/templates/eval-config.json` (Modify), `scripts/bootstrap/templates/eval-manifest.json` (Modify), `scripts/bootstrap/templates/run_evals.py` (Modify), `scripts/bootstrap/templates/evals-README.md` (Modify), `.gitignore` (Modify), `scripts/bootstrap/templates/gitignore.txt` (Modify), `tests/unit/test_eval_integrity_and_graders.py` (Modify) | `pytest tests/unit/test_eval_integrity_and_graders.py` (`--skip-integrity` / synthetic temp fixture tests for `must_contain`, `guard_blocking`, `last-results.json`), `/usr/bin/python3` syntax/compat check |
| **Track D (`drift-cli-and-skill`)** | Scope (d) core | Parallel | `src/ai_sdlc/tools/drift_detector.py` (Create), `src/ai_sdlc/tools/__init__.py` (Modify), `src/ai_sdlc/cli.py` (Modify), `.agents/skills/drift-report/SKILL.md` (Modify), `tests/unit/test_drift_detector.py` (Create), `tests/unit/test_cli_drift.py` (Create) | `pytest tests/unit/test_drift_detector.py tests/unit/test_cli_drift.py tests/unit/test_multi_tool_directives.py`, `scripts/mypy_ratchet.py`, `python3 scripts/check_boundaries.py`, strict drift check on repo |
| **Track E (`integration-bootstrap`)** | Root evals + bootstrap + docs + gates | Sequential (after A+B+C+D) | `evals/eval-config.json` (Modify: fix `"PDF"`, add all 4 behavioral fixtures), `evals/manifest.json` (Modify: 3 canary `forbidden_tokens`, behavioral `grader_validation`, `--update-manifest`), `sdlc-guard.json` (Modify: `live_receipt_max_age_hours: 24`, restore `enable_stop_gate: true`), `scripts/bootstrap/template.sh` (Modify: `live_receipt_max_age_hours: 24` heredoc + Phase C `.gitignore` `evals/last-results.json`), `scripts/bootstrap/corpus.json` (`refresh-corpus`), `bootstrap.sh` (`make build-bootstrap`), `Makefile` (Modify: `check-bands`, `drift`), `AGENTS.md` (Modify), `docs/FEATURE-MAP.md` (Modify), `docs/INDEX.md` (`generate_docs_index.py`), `tests/integration/test_cli.py` (Modify), `tests/integration/test_bootstrap_e2e.py` (Modify) | Full `make verify`, `make typecheck`, `make eval`, `/usr/bin/python3 evals/run_evals.py`, `make check-bands`, `make drift`, `PYTHONPATH=src python3 -m ai_sdlc.cli drift --json --strict --fail-on-warnings`, `make doctor`, `python3 scripts/agent_surfaces.py check`, `tests/unit/test_bootstrap_embed_parity.py`, clean `git status --porcelain` |

---

## 4. Alternatives Considered & Trade-Offs

| Decision | Chosen Option | Rejected Option 1 | Rejected Option 2 | Rationale for Choice |
| :--- | :--- | :--- | :--- | :--- |
| **YAML parsing in `check-control-bands.py`** | Pure Python 3.9+ stdlib parser (`_parse_bands_yaml`) supporting canonical list and legacy dict `metrics` | Adding `PyYAML` as a hard requirement for `scripts/` | Replacing `bands.yaml` with `bands.json` | Stock Python 3.9 (`compat-py39`) and minimal downstream environments lack `PyYAML`, and existing users/tests expect `bands.yaml` (including legacy dict shapes). Stdlib YAML parsing eliminates runtime deps while preserving full schema compatibility. |
| **Bypassing Python 3.9 `tools/__init__.py` crash** | Load `band_detector.py` and `drift_detector.py` via `importlib.util.spec_from_file_location` in 3.9 scripts + inline fallback for bootstrapped repos | Rewriting all `src/ai_sdlc/` modules including `models/` for Python 3.9 | Dropping behavioral evals on `compat-py39` via conditional skips | `pyproject.toml:14` targets `requires-python = ">=3.14"` for the installable `ai_sdlc` package, while `compat-py39` validates `scripts/` and `evals/` on Python 3.9. Direct module loading avoids importing `tools/__init__.py` (`secret_scanner.py` PEP-604 syntax) and guarantees zero skipped assertions. |
| **HMAC key storage & validation** | External `--key-file` / `SDLC_LIVE_RECEIPT_KEY_FILE` + `SDLC_LIVE_RECEIPT_KEY` + `.git/sdlc-live-receipt.key` (`0o600`, non-symlink), rejecting tracked or worktree keys outside `.git/` | Banning `.git/` keys entirely and requiring external HOME/KMS keys only | Storing HMAC secret inside a `.gitignore`d repo worktree file outside `.git/` | Existing unit tests, `test_bootstrap_e2e.py`, and CI `compat-py39` expect `--mint` to work automatically with `.git/sdlc-live-receipt.key`, which git never tracks. Rejecting worktree keys outside `.git/` prevents accidental commits while preserving zero-friction tests. |
| **Stage 6 historical refactor handling in `ai-sdlc drift`** | Exclude paths marked `Delete`/`Move` (including `git mv` and `->` descriptions) in approved/in-progress/shipped plans, CLI flags, `:line` suffixes, `gherkin`/`diff` blocks, `Alternatives Considered`, and bare dir prefixes; verify `0` false positives empirically on `1249e05` | Treating every raw backticked path across `000..007` specs as a fatal `error` | Ignoring older specs completely via hardcoded date cutoffs | Phase 1–5 legitimately relocated `intent/` and `src/` modules (`git mv src/cli.py src/ai_sdlc/cli.py`). Respecting `Delete`/`Move` plan mappings prevents false positives against legitimate shipped refactors without hiding genuine missing targets in active specs. |

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Likelihood | Impact | Mitigation Strategy |
| :--- | :--- | :--- | :--- |
| **Behavioral eval fixtures trigger `SecretScannerTool` (`make review-pr`)** | High | High | Never commit real or regex-matching API key / PEM literals inside `evals/` or fixtures. Target `agent_guard.py`, `check-control-bands.py`, `verify_live_receipt.py`, and `DriftDetector` behaviors using synthetic non-secret payloads (`0` `SecretScannerTool` hits). |
| **Legacy dict `bands.yaml` in `test_sdlc_layout_resolution.py` or customized repos breaks after schema unification** | Medium | High | `_parse_bands_yaml` normalizes dict-shaped `metrics` cleanly alongside canonical `version: "2.0.0"` list `metrics`; no-`--input` runs with absent telemetry files exit `0`. |
| **`evals/last-results.json` dirties `git status --porcelain` during `make eval` / `make verify` / `--update`** | High | High | Add `evals/last-results.json` simultaneously to root `.gitignore`, `scripts/bootstrap/templates/gitignore.txt`, and `scripts/bootstrap/template.sh` Phase C `.gitignore` migrator. |
| **`drift-report/SKILL.md` edit trips `test_multi_tool_directives.py` or Rule 11 word cap** | Medium | Medium | Explicitly forbid `"src/"` and `"scripts/"` substrings in `drift-report/SKILL.md`, preserve `` `sdlc-guard.json` ``, keep total word count `<= 450` (cap `600`), and verify `test_multi_tool_directives.py` + `agent_surfaces.py check`. |
| **`embeds.json` embed mode drift breaks `test_bootstrap_embed_parity.py` (`38` verbatim / `13` tokenized)** | Medium | High | Modify existing `template` / `tokenized` files in place without changing `embeds.json` embed modes or counts; run `test_bootstrap_embed_parity.py` and `build_bootstrap.py` in Track E. |
| **Stop-gate (`enable_stop_gate: true`) blocks parallel workers A–D before Track E rebuilds `bootstrap.sh`** | High | Medium | Coordinator sets `enable_stop_gate: false` pre-fanout (mandatory even with `workspace: "share"`), then Track E runs `refresh-corpus` + `make build-bootstrap` and restores `enable_stop_gate: true`. |
| **Non-empty `forbidden_tokens` collides with existing code/docs in `scan_dirs`** | Medium | Medium | Choose unique canary strings prefixed `__AI_SDLC_EVAL_CANARY_...__` absent from `scan_dirs`; verify `python3 scripts/audit_eval_integrity.py` exits `0`. |

---

## 6. Policy, Security & Quality Constraints

### 6.1 Security Review Checklist (`SEC-01`..`SEC-24` Applicability)

- **`SEC-01`..`SEC-08` (Auth / Sessions / RBAC)**: N/A — local offline CLI tools (`check-control-bands.py`, `verify_live_receipt.py`, `evals/run_evals.py`, `ai-sdlc drift`), no HTTP server, session tokens, or user auth flows introduced.
- **`SEC-09` (Secret Storage & HMAC Key Guarding)**: Applies to `verify_live_receipt.py`. HMAC keys MUST be created with `0o600` POSIX permissions via exclusive atomic creation, reject symlinks (inside `repo` and at target path without falsely blocking macOS `$TMPDIR` `/var` mount), reject group/world-readable modes (`& 0o077 != 0`), reject git-tracked or repo-worktree keys outside `.git/`, validate inline `SDLC_LIVE_RECEIPT_KEY` length `>= 16` bytes, and NEVER print key bytes to stdout/stderr.
- **`SEC-10`..`SEC-12` (Input Validation & Boundary Containment)**: Applies to `check-control-bands.py`, `verify_live_receipt.py`, `agent_guard.py`, and `drift_detector.py`. Validate numeric finiteness (`not math.isnan/isinf`), strict sigma bounds (`0 < log < diagnose < act`), fail-closed positive TTL/timeouts (`> 0`, rejecting `bool`/non-numeric), timezone-aware ISO timestamps (`minted_at` / `generated_at`) with `<= 300s` future skew tolerance, CSV/JSON schema headers, and repo-root path containment.
- **`SEC-13`..`SEC-18` (Execution Safety & Dependency Hygiene)**: Pure Python 3.9+ stdlib for all `scripts/` and `evals/run_evals.py` (`subprocess.run` invoked with explicit `timeout_seconds` during `--mint` and zero `eval`/`exec`/`yaml.load`). Atomic writes (`os.replace`) for `evals/last-results.json` and exclusive `O_EXCL` creation for `--draft-incident` so existing intents are never overwritten.
- **`SEC-19`..`SEC-24` (Observability, Logging Hygiene & Supply Chain)**: Diagnostics never expose HMAC secrets or sensitive env vars; `audit_eval_integrity.py` enforces dataset SHA-256 locks and non-empty `forbidden_tokens`; `boundaries.json` `rules` + `allowlist` enforcement guarantees `drift_detector.py` (`tools`) never imports `agent` or `cli`.

### 6.2 Mandatory Verification Gates (Post-Track E)

1. `make verify` — exits `0` (zero lint warnings, zero mypy errors above 8-error `mypy-baseline.json` ceiling, docs chain, surface parity, bootstrap parity, unit & integration tests).
2. `make eval` (plus `/usr/bin/python3 evals/run_evals.py` on Python 3.9) — exits `0`, persists `evals/last-results.json` prior to integrity audit, leaves `git status --porcelain` clean.
3. `python3 scripts/audit_eval_integrity.py` and `python3 scripts/validate_eval_graders.py` — exit `0` (`>= 1` dataset SHA-256 lock, `>= 3` held-out tokens clean, 100% mutant catch rate).
4. `make check-bands` (plus `/usr/bin/python3 scripts/check-control-bands.py` with synthetic JSON/CSV + `--draft-incident` verification) — exit `0` nominal, `1` on breach with valid `status: proposed` draft intent, `2` on invalid input.
5. `PYTHONPATH=src python3 -m ai_sdlc.cli drift --json --strict --fail-on-warnings` & `make drift` — exit `0` with aligned repo findings (`summary.total == 0`) and `boundaries_checked: true`.
6. `python3 scripts/agent_surfaces.py check`, `python3 scripts/check_docs_chain.py`, `python3 scripts/generate_docs_index.py --check`, `make doctor`, `make review-pr` — all exit `0`.

---

## 7. Review & Sign-Off

- [x] Stateless Goldfish adversarial spec review completed (`.agents/skills/adversarial-review/SKILL.md`) (Pass 1 `#208`, Pass 2 `#212` `VERDICT: pass`).
- [x] All Blocker/Important findings resolved or explicitly deferred (9/9 verified in Pass 2 `#212`).
- [x] Human approval recorded in front matter (`status: approved`, `approved_by: Maintainer`, `approved_on: 2026-12-06` — explicit chat instruction) prior to authoring `[YYYY-MM-DD]-closed-loop-stage6-and-evals-plan.md`.
