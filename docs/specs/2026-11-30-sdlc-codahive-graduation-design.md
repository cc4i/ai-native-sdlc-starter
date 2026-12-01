---
slug: sdlc-codahive-graduation
kind: spec
status: approved
---

# Spec: Graduate Battle-Tested SDLC Controls from CodaHive (Tiers 1-3)

**Linked Intent**: [2026-11-30-sdlc-codahive-graduation-intent.md](../intent/2026-11-30-sdlc-codahive-graduation-intent.md)  
**Author**: Antigravity Architect  
**Date**: 2026-11-30  
**Status**: Approved  

---

## 1. Overview & Scope

- **Summary**: Harden `project-start` and its standalone `bootstrap.sh` with 14 deterministic, stdlib-only SDLC enforcement controls, configurable governance ratchets, operational recipes, and opt-in verification addons graduated from CodaHive's production SDLC usage.
- **Target Users**: Developers, code owners, CI pipelines, and multi-agent coding harnesses (Antigravity, Claude Code, DeepSeek Harness, OpenAI Codex, Cursor, GitHub Copilot).
- **In Scope**:
  - **Phase 1 (Tier 1 Core Controls)**:
    1. Dual-harness `PreToolUse` guard (`scripts/agent_guard.py`, `.claude/settings.json`, `.gemini/hooks.json`).
    2. YAML front matter contract, date+slug naming (`YYYY-MM-DD-<slug>-<kind>.md`), grandfathering of `000`-`012`, and `scripts/check_docs_chain.py`.
    3. Conflict-free `scripts/generate_docs_index.py` -> `docs/INDEX.md` with `--check`.
    4. `scripts/check_agents_md.py` validating directives and `README.md` (paths, Python/ruff/mypy pins, case-exact Git tracking, word ceiling).
    5. Knowledge routing taxonomy + `docs/references/lessons.md`.
    6. Upgraded read-only verifier subagent (`.claude/agents/verifier.md`, `.gemini/agents/auditor.md`) + behavioral `tdd` skill (`.gemini/skills/tdd/`, `.agents/skills/tdd/`).
    7. `.gitignore` `.claude/*` denylist/allowlist + CI personal-config & home-path leak gate.
  - **Phase 2 (Tier 2 Configurable Controls & Operational Recipes)**:
    8. `docs/FEATURE-MAP.md` + config-driven `scripts/check_feature_map.py` (`sdlc-surface.json`).
    9. Monotonic `scripts/mypy_ratchet.py`.
    10. Config-driven AST `scripts/check_affected_tests.py` (Python AST + TypeScript reverse-import graph).
    11. Config-driven AST architectural boundary ratchet (`scripts/check_boundaries.py`, `boundaries.json`).
    12. Operational recipes (`docs/plans/README.md` spec-amendment-on-removal rule, `.env.example` parity test template, concurrent test-DB `flock` recipe, hardened CI patterns).
  - **Phase 3 (Tier 3 Opt-In Addons & `bootstrap.sh` Packaging)**:
    13. Opt-in cryptographic live verification receipt verifier (`scripts/verify_live_receipt.py`, `schema_version: 2`, `live-suites.json`) and static route/OpenAPI coverage audit template.
    14. Opt-in eval SHA-256 lock + held-out anti-contamination gate (`scripts/audit_eval_integrity.py`) and reference-solution + planted-fault mutant grader validator (`scripts/validate_eval_graders.py`).
    15. Synchronized `bootstrap.sh` and `scripts/bootstrap.sh` scaffolding Tiers 1-2 by default and exposing Tier 3 via `--with-live-gate` and `--with-eval-integrity`.
- **Out of Scope**:
  - Replacing `project-start`'s multi-agent directive files with a single symlinked `agents.md`.
  - Enabling house prose style bans (`no em dashes`, `no Co-Authored-By`) by default.
  - Importing CodaHive product/domain code (Digital People, Roundtable, Vanguard, Harbor 42-task benchmarks, internal corporate proxy checks).

---

## 2. User Stories & Acceptance Criteria (Gherkin Scenarios)

### Story 1: Dual-Harness PreToolUse Guard & Hard Pause Before Code (Tier 1)

**As a** tech lead governing human and AI contributors across Claude Code and Antigravity  
**I want** deterministic `PreToolUse` blocking rules on shell commands and file edits  
**So that** agents cannot self-approve plans, write code without an active plan, push directly to `main`, or squash-merge `shipped:` SHAs  

#### Scenario 1.1: Block creating a non-draft plan and editing code while a plan is draft
```gherkin
Given a repository with `scripts/agent_guard.py` configured in `.claude/settings.json` and `.gemini/hooks.json`
When an agent attempts to create `docs/plans/YYYY-MM-DD-foo-phase-1.md` with `status: in-progress`
Then the guard denies the write (exit 2 + stderr for Claude Code; JSON `{"decision": "deny"}` for Antigravity)
And when `docs/plans/YYYY-MM-DD-foo-phase-1.md` exists with `status: draft`
And an agent attempts to edit `src/cli.py`
Then the guard denies the edit instructing the agent to pause for human approval
```

#### Scenario 1.2: Close the skip-the-plan loophole (including zero-plan cold starts)
```gherkin
Given `docs/plans/` contains zero YAML-front-matter plans (cold start) OR only plans whose status is neither `approved` nor `in-progress`
When an agent attempts to write or edit a file matching configured `code_prefixes` (`src/`, `app/`, `backend/`, `frontend/`, `packages/`, `lib/`, `cmd/`, `pkg/`, `services/`, `scripts/`, `README.md`, `AGENTS.md`) via file tools or shell redirection, OR creates a new plan lacking YAML front matter
Then the guard denies the edit and instructs the agent to create a `status: draft` plan and obtain approval
```

#### Scenario 1.3: Allow code edits once a plan is approved or in-progress
```gherkin
Given `docs/plans/` has zero `status: draft` plans and at least one plan with `status: approved` or `status: in-progress`
When an agent edits `src/cli.py`
Then the guard allows the edit (exit 0 for Claude Code; JSON `{"decision": "allow"}` for Antigravity)
```

#### Scenario 1.4: Block unsafe git staging, `--no-verify`, direct main commits/pushes, and history-rewriting PR merges
```gherkin
Given an agent issues a shell command via `Bash` or `run_command`
When the command contains `git add -A`, `git add .`, `git commit -am "x"`, `git commit -va`, `git commit --no-verify`, `git commit -n`, `git push --no-verify`, `git commit` on `main`, `git push` on `main`, `git push origin feat:main`, or `gh pr merge --squash` / `--rebase`
Then the guard denies the command with remediation instructions
And when the command is `git add -- src/cli.py`, `git commit -m "discuss git add -A, --no-verify, and gh pr merge --squash"`, or `gh pr merge --merge`
Then the guard allows the command
```

#### Scenario 1.5: Fail open on malformed input or missing git repository
```gherkin
Given `scripts/agent_guard.py` receives invalid JSON or runs outside a git worktree
When evaluated
Then it returns allow without crashing so parsing bugs never deadlock agent loops
```

#### Scenario 1.6: Hard confirm for design before creating plans or editing code
```gherkin
Given an agent creates a new design spec under `docs/specs/`
When the file lacks YAML front matter or specifies `status` other than `draft`
Then `scripts/agent_guard.py` denies creation so every design begins at `status: draft`
And while any spec in `docs/specs/` sits at `status: draft` (or a plan's `parent:` spec is not `status: approved`)
When an agent attempts to create a plan in `docs/plans/` or edit any file in `code_prefixes`
Then `scripts/agent_guard.py` denies the action and instructs the agent to obtain explicit human confirmation on the design first
And `scripts/check_docs_chain.py` rejects any non-abandoned plan whose parent spec is still `status: draft`
```

---

### Story 2: YAML Front Matter & State-Machine Docs Chain Verification (Tier 1)

**As a** maintainer reviewing multi-PR artifact history  
**I want** `scripts/check_docs_chain.py` to enforce front matter, cross-artifact state consistency, `shipped:` SHA reachability, citations, and plan checkboxes  
**So that** `docs/` stays machine-verifiable without third-party dependencies  

#### Scenario 2.1: Enforce state machines and cross-artifact consistency on YAML artifacts
```gherkin
Given `docs/{intent,specs,plans,reports}` contain `YYYY-MM-DD-<slug>-<kind>.md` artifacts with YAML front matter
When `python3 scripts/check_docs_chain.py` runs
Then it exits 0 if every YAML artifact has valid `slug`, `kind`, and `status`, every plan `parent` resolves to a spec with matching `slug` (or literal `none`), no intent with a downstream spec/plan remains `proposed` or `rejected`, and no `in-progress`/`shipped` plan points at a `draft` spec
And it exits 1 with exact file-level error messages whenever any of those invariants is violated
```

#### Scenario 2.2: Bound legacy `000`-`012` grandfathering cleanly
```gherkin
Given existing legacy artifacts `000-*.md` through `012-*.md` without YAML front matter
When `python3 scripts/check_docs_chain.py` runs
Then only legacy `NNN-*.md` files with `NNN <= legacy_max_number` (default `12` in this repo; `-1` in newly bootstrapped projects) are grandfathered cleanly
And all `013-*.md` through `999-*.md` files and all `YYYY-MM-DD-*.md` files without YAML front matter fail with exit 1
```

#### Scenario 2.4: Enforce branch-delta and staged-diff plan traceability (`--require-plan-for-code`)
```gherkin
Given a repository containing historical `000`-`012` artifacts and previously `shipped` YAML plans on `main`
When a branch or staged diff modifies any file matching `code_prefixes` in `sdlc-guard.json` without an active (`approved` or `in-progress`) or newly branch-shipped YAML plan
Then `python3 scripts/check_docs_chain.py --require-plan-for-code` exits 1 across `.githooks/pre-commit`, `scripts/agent_guard.py`, and CI
And docs-only diffs (such as stamping a plan `status: shipped`) exit 0 cleanly
And `bootstrap.sh` activates `git config core.hooksPath .githooks` automatically after initial commits
```

#### Scenario 2.3: Verify `shipped:` commit reachability, citations, and bidirectional plan checkboxes
```gherkin
Given a plan with `status: shipped`
When `shipped:` names a non-hex string, an unknown SHA, or a commit unreachable from `HEAD` (in a non-shallow git checkout)
Then `scripts/check_docs_chain.py` exits 1
And when a `shipped` plan contains any unticked `- [ ]` task box, it exits 1
And when a non-shipped plan has at least one `- [x]` box and zero `- [ ]` boxes, it exits 1
And when any tracked file cites a `docs/{intent,specs,plans}/...md` path that does not exist on disk, it exits 1
And on a shallow clone (`git rev-parse --is-shallow-repository == true`), SHA reachability degrades gracefully with a clear stdout notice instead of false failures
```

---

### Story 3: Conflict-Free Artifact Index & Self-Verifying Directives (Tier 1)

**As a** contributor working across parallel branches  
**I want** an auto-generated `docs/INDEX.md` and automated verification of directive files and `README.md`  
**So that** index files never cause merge conflicts and documentation never rots silently  

#### Scenario 3.1: Generate and lock-check `docs/INDEX.md` without global totals lines
```gherkin
Given YAML-front-matter artifacts under `docs/{intent,specs,plans,reports}`
When `python3 scripts/generate_docs_index.py` runs
Then it writes `docs/INDEX.md` grouped alphabetically by `slug`, omitting any global aggregate count line inside the markdown file
And `python3 scripts/generate_docs_index.py --check` exits 0 when `docs/INDEX.md` matches the rendered output and exits 1 when stale
```

#### Scenario 3.2: Verify directive paths, Python/tool version pins, case-exact Git tracking, and word ceiling
```gherkin
Given `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `DSH.md`, `CODEX.md`, `README.md`, and `pyproject.toml`
When `python3 scripts/check_agents_md.py` runs
Then it exits 1 if any backticked repo-rooted path in those files does not exist on disk
And it exits 1 if any claimed Python version disagrees with `pyproject.toml` `requires-python` or if `[tool.ruff] target-version` / `[tool.mypy] python_version` disagrees with `requires-python`
And it exits 1 if any required directive file is missing from `git ls-files -s` with exact uppercase spelling
And it exits 1 if any primary directive file exceeds the configured `WORD_CEILING`
```

---

### Story 4: Upgraded Verifier, Behavioral TDD Skill & Personal Config Hygiene (Tier 1)

**As a** team sharing `.claude/`, `.gemini/`, and `.agents/` configurations  
**I want** strict read-only verification rules, behavioral TDD guidelines, a post-mortems ledger, and `.gitignore` + CI leak guards  
**So that** tests verify public behavior, verifiers never hand-wave, and personal configs never leak to Git  

#### Scenario 4.1: Enforce `.claude/` team-vs-personal hygiene in `.gitignore` and CI
```gherkin
Given `.gitignore` denies `.claude/*` and re-allows `.claude/settings.json`, `.claude/hooks/`, `.claude/skills/`, `.claude/agents/`, and `.claude/commands/`
When CI runs the zero-dependency `docs` job in `.github/workflows/artifact-integrity.yml`
Then CI fails if `.claude/settings.local.json` is tracked or any tracked file under `.claude/`, `.gemini/`, `.agents/`, or `docs/` contains `/Users/<name>` or `/home/<name>`
```

#### Scenario 4.2: Preserve knowledge routing and behavioral TDD assets
```gherkin
Given `docs/references/lessons.md`, `.claude/agents/verifier.md`, upgraded `.gemini/agents/auditor.md`, and `tdd/{SKILL.md,mocking.md,tests.md}` mirrored in `.gemini/skills/tdd/` and `.agents/skills/tdd/`
When `make verify` and unit tests run
Then all required skill front matter, agent directives, and `lessons.md` structure assertions pass
```

---

### Story 5: Configurable Feature Map, Type Ratchet, Affected Tests & Boundary Ratchet (Tier 2)

**As a** team scaling a codebase beyond its initial scaffold  
**I want** declarative, config-driven gates for product surface docs, `mypy` errors, affected unit tests, and layer import boundaries  
**So that** quality gates scale cleanly without hardcoding project-specific paths in scripts  

#### Scenario 5.1: Enforce `docs/FEATURE-MAP.md` updates with native git-trailer waivers and exit code split
```gherkin
Given `sdlc-surface.json` defines `registry_paths` (any change fires) and `surface_dirs` (add/delete fires, excluding tests) mapped to sections in `docs/FEATURE-MAP.md`
When a branch changes a triggered path without updating `docs/FEATURE-MAP.md` and without a `Feature-map: none - <reason>` git trailer
Then `python3 scripts/check_feature_map.py` exits 1 naming the exact target map section
And when a commit carries `Feature-map: none - internal refactor only` in its trailer paragraph (parsed via `git log --format=%(trailers:...)`), it exits 0
And when a bare `Feature-map: none` without a reason is supplied, it exits 1
And when `docs/FEATURE-MAP.md` itself is missing or has an unreachable `Verified against <sha>` stamp, it exits 3 (failing CI without falsely blaming an unrelated branch in `agent_guard.py`)
```

#### Scenario 5.2: Monotonic `mypy` ratchet drops line numbers and message text
```gherkin
Given raw `mypy` output piped to `python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json`
When no `file\terror-code` count exceeds the baseline
Then it exits 0 (and suggests `--update` if baselined errors were fixed)
And when any `file\terror-code` count increases above the baseline (or appears in a clean file not in the baseline)
Then it exits 1 listing only the newly introduced `(file, code)` signatures
```

#### Scenario 5.3: AST-resolved affected test discovery and layer boundary enforcement
```gherkin
Given `scripts/check_affected_tests.py` inspects `git diff -U0` changed lines against configured Python and TypeScript workspaces
When a Python function or TypeScript module is modified
Then `--dry-run` selects the unit tests referencing modified Python AST symbols or importing modified TS modules (via reverse-import BFS)
And `scripts/check_boundaries.py --check` enforces `boundaries.json` forbidden cross-layer Python AST imports against a monotonic legacy allowlist, exiting 1 on any new violation
```

---

### Story 6: Opt-In Tier 3 Addons & Standalone `bootstrap.sh` Packaging (Tier 3)

**As a** developer bootstrapping a new full-stack or AI-agent repository  
**I want** `bootstrap.sh` to install Tiers 1-2 by default and Tier 3 addons via `--with-live-gate` and `--with-eval-integrity`  
**So that** minimal services stay lean while web and AI apps get cryptographic live receipts and grader meta-validation with one flag  

#### Scenario 6.1: Cryptographic live receipt binding to dependency-closure hashes (`--with-live-gate`)
```gherkin
Given `live-suites.json` defines live E2E suites and their runtime input globs
When `scripts/verify_live_receipt.py --mint` runs after a passing live suite run
Then it writes a nonce-authenticated `schema_version: 2` receipt containing per-suite `input_sha256` hashes
And editing an unrelated doc or unit-test file keeps the suite receipt valid (`--verify` exits 0)
And editing a runtime file in the suite's closure invalidates that suite (`--verify` exits 1)
And direct tampering with the receipt file is blocked by `scripts/agent_guard.py` when live-gate mode is enabled
```

#### Scenario 6.2: Eval dataset SHA-256 lock, anti-contamination scan, and planted-mutant grader gate (`--with-eval-integrity`)
```gherkin
Given `evals/manifest.json` locks SHA-256 hashes of eval datasets and lists `held_out_contamination_tokens`
When `python3 scripts/audit_eval_integrity.py` runs
Then it exits 0 when dataset hashes match and zero contamination tokens appear in production code/prompts/skills, and exits 1 on hash drift or token leakage
And when `python3 scripts/validate_eval_graders.py` runs
Then it verifies 100% pass on reference cases and 100% catch rate on planted-fault mutants, exiting 1 if any mutant slips through
```

#### Scenario 6.3: Standalone `bootstrap.sh` default and opt-in flag verification
```gherkin
Given an empty temporary directory
When `bash bootstrap.sh <tmp> --name="Demo" --stack=python` runs
Then the bootstrapped repo contains all Tier 1 and Tier 2 controls and passes `make verify` and `make eval`
And when `bash bootstrap.sh <tmp> --name="DemoAI" --stack=python --with-live-gate --with-eval-integrity` runs
Then the bootstrapped repo additionally includes `scripts/verify_live_receipt.py`, `live-suites.json`, `scripts/audit_eval_integrity.py`, `scripts/validate_eval_graders.py`, and `evals/manifest.json`, and passes `make verify` and `make eval`
```

---

## 3. Architecture & Interface Contracts

### 3.1 Declarative Configuration Contracts

All Tier 2 and Tier 3 scripts are pure Python 3.14 stdlib and read JSON configuration files from repo root (so CI runs them before `uv sync` / `npm ci` without PyYAML):

1. **`sdlc-guard.json`** (optional overrides for `scripts/agent_guard.py`):
```json
{
  "code_prefixes": ["src/", "scripts/", "README.md", "AGENTS.md"],
  "protected_paths": [],
  "screenshot_dir": ".playwright-mcp/",
  "forbid_em_dash": false,
  "forbid_coauthored_by": false,
  "enable_feature_map_gate": true,
  "enable_affected_tests_gate": false,
  "enable_live_receipt_gate": false,
  "live_receipt_path": ".playwright-mcp/live-verification-receipt.json"
}
```

2. **`sdlc-surface.json`** (config for `scripts/check_feature_map.py`):
```json
{
  "map_path": "docs/FEATURE-MAP.md",
  "registry_triggers": [
    { "path": "src/cli.py", "section": "CLI Commands" },
    { "path": "Makefile", "section": "Developer Commands" }
  ],
  "surface_dir_triggers": [
    { "path": "scripts/", "section": "Automation & Gates" }
  ]
}
```

3. **`boundaries.json`** (config for `scripts/check_boundaries.py`):
```json
{
  "rules": [
    {
      "name": "domain-no-cli-import",
      "source_roots": ["src/tools"],
      "forbidden_prefixes": ["src.cli"]
    }
  ],
  "allowlist": {}
}
```

4. **`live-suites.json`** (opt-in Tier 3 config for `scripts/verify_live_receipt.py`):
```json
{
  "schema_version": 2,
  "receipt_path": ".playwright-mcp/live-verification-receipt.json",
  "non_runtime_prefixes": ["docs/", "tests/", ".github/", ".playwright-mcp/"],
  "suites": {
    "smoke": {
      "test_file": "tests/live/test_live_smoke.py",
      "input_globs": ["src/**/*.py", "tests/live/test_live_smoke.py"]
    }
  }
}
```

5. **`evals/manifest.json`** (opt-in Tier 3 config for `scripts/audit_eval_integrity.py`):
```json
{
  "dataset_version": "1.0.0",
  "dataset_sha256": "<sha256>",
  "files": {
    "evals/eval-config.json": "<sha256>"
  },
  "held_out_contamination_tokens": [],
  "scan_dirs": ["src", ".gemini/skills", ".agents/skills"],
  "saturation_threshold": 5,
  "tasks": []
}
```

### 3.2 CLI Exit-Code Contracts

| Script | Exit 0 | Exit 1 | Exit 2 | Exit 3 |
|---|---|---|---|---|
| `scripts/agent_guard.py` (Claude Code) | Allow | - | Deny (reason on stderr) | - |
| `scripts/agent_guard.py` (Antigravity) | JSON `allow` or `deny` | - | - | - |
| `scripts/check_docs_chain.py` | Clean | Chain violation(s) | - | - |
| `scripts/generate_docs_index.py --check` | Up to date | Stale index | - | - |
| `scripts/check_agents_md.py` | Clean | Broken path / version / casing / ceiling | - | - |
| `scripts/check_feature_map.py` | Clean / waived | Branch owes map update (blocks `gh pr create`) | - | Map missing or invalid stamp (CI-only) |
| `scripts/mypy_ratchet.py` | Zero new errors | New errors above baseline | Bad args | - |
| `scripts/check_affected_tests.py` | Affected checks pass / none found | Test or lint failure | - | - |
| `scripts/check_boundaries.py --check` | Zero new violations | New boundary violation(s) | - | - |
| `scripts/verify_live_receipt.py` | Receipt valid | Missing / stale / tampered receipt | Disallowed simulated fallback | - |
| `scripts/audit_eval_integrity.py` | Clean | Hash drift or contamination hit | - | - |
| `scripts/validate_eval_graders.py` | 100% ref pass & 100% mutant catch | Reference failure or uncaught mutant | - | - |

### 3.3 Artifact Chain & Naming Contract

- Legacy artifacts matching `^[0-9]{3}-.*\.md$` (`000`-`012`) are grandfathered: they are never required to carry YAML front matter retroactively.
- New artifacts match `^\d{4}-\d{2}-\d{2}-[a-z0-9-]+-(?:intent|design|phase-\d+|report)\.md$` (or `^\d{4}-\d{2}-\d{2}-.*\.md$` with required YAML `slug`, `kind`, `status`, plus `parent` / `shipped` for plans).
- `scripts/new-intent.sh` defaults to creating `docs/intent/YYYY-MM-DD-<slug>-intent.md` with YAML front matter (`slug`, `kind: intent`, `status: proposed`).

---

## 4. Policy, Security & Quality Constraints

- [x] **Zero Third-Party Dependencies in Gate Scripts**: Every script in `scripts/` runs on stock Python 3.14 stdlib so CI's `docs` job executes before `uv sync`.
- [x] **Fail-Open Hook Invariant**: `scripts/agent_guard.py` never exits non-zero on JSON parse errors, timeouts, or missing optional config files; only deterministic policy matches deny.
- [x] **Zero Workstation Path / Secret Leakage**: CI scans tracked `.claude/`, `.gemini/`, `.agents/`, and `docs/` for `/Users/<name>` or `/home/<name>` and rejects tracked `.claude/settings.local.json`.
- [x] **Bidirectional Gate Tests**: Every gate script ships with tests proving both violation rejection (must block) and neighboring legitimate inputs (must allow).
- [x] **Bootstrap Parity**: `bootstrap.sh` and `scripts/bootstrap.sh` remain byte-identical and verified in `tempfile.TemporaryDirectory()` by automated tests.
- [x] **Backward Compatibility**: All existing 33+ tests in `tests/` and existing cases in `evals/eval-config.json` continue to pass cleanly.

---

## 5. Adversarial Review & Sign-Off

- **Spec Gate Verdict**: [x] Approved by human tech lead (@chuancc)
- **Sign-off**: [x] Approved on 2026-11-30
- **Ready for Stage 3 (Build)**:
  - Phase 1 (Tier 1): `docs/plans/2026-11-30-sdlc-codahive-graduation-phase-1.md`
  - Phase 2 (Tier 2): `docs/plans/2026-11-30-sdlc-codahive-graduation-phase-2.md`
  - Phase 3 (Tier 3): `docs/plans/2026-11-30-sdlc-codahive-graduation-phase-3.md`
