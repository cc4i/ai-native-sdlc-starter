---
slug: sdlc-codahive-graduation
kind: plan
status: shipped
parent: docs/specs/2026-11-30-sdlc-codahive-graduation-design.md
shipped: ed472e2
---

# Plan (Phase 1): Tier 1 Core SDLC Enforcement Controls

**Linked Spec**: [2026-11-30-sdlc-codahive-graduation-design.md](../specs/2026-11-30-sdlc-codahive-graduation-design.md)  
**Author**: Antigravity Architect  
**Date**: 2026-11-30  
**Status**: Shipped (`ed472e2`)  

---

## 1. Scope & Strategy

- **Objective**: Implement all 7 universal, zero-dependency Tier 1 SDLC controls graduated from CodaHive: dual-harness `PreToolUse` guard with hard plan-approval pause, YAML front-matter `check_docs_chain.py`, conflict-free `generate_docs_index.py`, `check_agents_md.py`, `docs/references/lessons.md`, upgraded read-only `verifier` / `auditor` + behavioral `tdd` skill, and `.gitignore` / CI personal-config hygiene.
- **Strategy**: Strict TDD (Red -> Green -> Refactor) in 6 atomic execution groups. Keep every new gate script pure Python 3.14 stdlib and verify `make verify && make eval` green after each group.
- **Estimated Execution Groups**: 6 sequential groups.

---

## 2. File Change Map

| Path | Change Type | Purpose / Description |
|---|---|---|
| `sdlc-guard.json` | New | Declarative guard configuration (code prefixes, protected paths, opt-in style flags) |
| `scripts/agent_guard.py` | Modify | Dual-harness Claude Code + Antigravity PreToolUse guard (hard pause, main-branch block, no-squash/rebase merge, protected paths, screenshot containment) |
| `.claude/settings.json` | New | Wire `scripts/agent_guard.py` into Claude Code `PreToolUse` (`Bash\|Write\|Edit\|NotebookEdit`) |
| `.gemini/hooks.json` | Modify | Expand `PreToolUse` matcher to cover file write/edit tools in addition to `run_command` |
| `tests/unit/test_agent_guard.py` | Modify | Expand to full bidirectional (must-block + neighboring must-allow) tests for both Claude Code and Antigravity payloads |
| `docs/templates/{intent,spec,plan,review,incident-intent}.template.md` | Modify | Add YAML front matter headers while preserving all sections required by `evals/eval-config.json` |
| `scripts/new-intent.sh` | Modify | Scaffold `docs/intent/YYYY-MM-DD-<slug>-intent.md` with populated YAML front matter |
| `scripts/check_docs_chain.py` | New | Stdlib YAML front matter, state-machine, slug consistency, Git `shipped:` SHA reachability, dead-citation, and bidirectional checkbox gate (grandfathering `000`-`012`) |
| `tests/unit/test_check_docs_chain.py` | New | Bidirectional unit tests in isolated `tempfile.TemporaryDirectory()` git repos |
| `scripts/check-artifacts.sh` | Modify | Delegate strict enforcement to `scripts/check_docs_chain.py` and `scripts/generate_docs_index.py --check` |
| `.githooks/pre-commit` | Modify | Support both `YYYY-MM-DD-*.md` and legacy `NNN-*.md` artifacts and enforce `check_docs_chain.py` |
| `scripts/generate_docs_index.py` | New | Conflict-free `docs/INDEX.md` generator (`--check` CI lockfile mode, zero global totals lines) |
| `docs/INDEX.md` | New | Generated artifact index from YAML front matter |
| `tests/unit/test_generate_docs_index.py` | New | Unit tests verifying deterministic rendering, `--check` drift detection, and absence of global totals lines |
| `scripts/check_agents_md.py` | New | Verify backticked repo paths, Python/ruff/mypy version pins, case-exact Git tracking, and word ceilings across directives and `README.md` |
| `tests/unit/test_check_agents_md.py` | New | Bidirectional tests covering valid/broken paths, version-pin drift (`!=3.13.*,>=3.14`), case checks, and word ceiling |
| `docs/references/lessons.md` | New | Versioned post-mortems and empirical measurements container |
| `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `DSH.md`, `CODEX.md` | Modify | Document 3-way knowledge routing (`hooks` vs `skills` vs `docs/references/lessons.md`) and YAML front-matter workflow without exceeding word ceiling |
| `.claude/agents/verifier.md` | New | Fresh-context read-only verifier subagent with 4 "beyond green" checks and strict epistemic reporting |
| `.gemini/agents/auditor.md` | Modify | Upgrade with the 4 "beyond green" checks and strict reporting contract |
| `.gemini/skills/tdd/{SKILL.md,mocking.md,tests.md}` | New | Behavioral TDD skill (seams, vertical slices, boundary-only mocking, anti-tautology) |
| `.agents/skills/tdd/{SKILL.md,mocking.md,tests.md}` | New | Mirror behavioral TDD skill for DeepSeek Harness / Open Agent standard |
| `.gitignore` | Modify | Add `.claude/*` denylist with explicit team allowlist (`settings.json`, `hooks/`, `skills/`, `agents/`, `commands/`) plus `.playwright-mcp/` and `gha-creds-*.json` |
| `.github/workflows/artifact-integrity.yml` | Modify | Add zero-dependency `docs` job (`fetch-depth: 0`) running all Tier 1 gates and personal-config / home-path leak check (tests run in `verify-chain`) |
| `scripts/verify.sh`, `Makefile` | Modify | Wire `check_docs_chain.py`, `generate_docs_index.py --check`, and `check_agents_md.py` into `make verify` / `make audit` |

---

## 3. Micro-Stepped Execution Groups

### Execution Group 1: Dual-Harness PreToolUse Guard & Hard Pause (TDD)
- [x] **Step 1.1 (Red)**: Expand `tests/unit/test_agent_guard.py` with bidirectional tests covering Claude Code + Antigravity schemas, bundled flags (`git commit -va`), unspaced separators (`git add -A&&`), `main` branch commit/push blocks, `gh pr merge --squash`/`--rebase`, hard pause (non-draft new plan, code edit while draft plan exists, code edit with zero active plans), protected paths, screenshot containment, and fail-open malformed payloads. Verify new tests fail.
- [x] **Step 1.2 (Green)**: Add `sdlc-guard.json`, upgrade `scripts/agent_guard.py`, create `.claude/settings.json`, and expand `.gemini/hooks.json` matchers. Verify `tests/unit/test_agent_guard.py` passes.
- [x] **Step 1.3 (Refactor)**: Keep command regexes anchored at command positions and clean up config loading with stdlib-only fail-open defaults. Run `make verify`.

### Execution Group 2: YAML Front Matter & State-Machine Docs Chain Gate (TDD)
- [x] **Step 2.1 (Red)**: Write `tests/unit/test_check_docs_chain.py` covering YAML shape validation, per-kind state machines, slug consistency (intent left `proposed`, plan outrunning `draft` spec, mismatched parent slug, explicit `parent: none`), real Git `shipped:` SHA reachability + shallow-clone degradation, dead citations, bidirectional plan checkboxes (`- [x] ... - DROPPED:`), and grandfathering of legacy `000`-`012` files. Verify tests fail.
- [x] **Step 2.2 (Green)**: Implement `scripts/check_docs_chain.py`, update `docs/templates/*.template.md` with YAML front matter (preserving all existing sections for `evals/`), update `scripts/new-intent.sh` to emit `YYYY-MM-DD-<slug>-intent.md`, and update `scripts/check-artifacts.sh` + `.githooks/pre-commit`.
- [x] **Step 2.3 (Verify)**: Run `python3 scripts/check_docs_chain.py`, `make verify`, and `make eval`.

### Execution Group 3: Conflict-Free Artifact Index Generator (TDD)
- [x] **Step 3.1 (Red)**: Write `tests/unit/test_generate_docs_index.py` verifying slug grouping, `--check` pass/fail exit codes, and zero aggregate totals lines in rendered markdown. Verify tests fail.
- [x] **Step 3.2 (Green)**: Implement `scripts/generate_docs_index.py` and generate initial `docs/INDEX.md`.
- [x] **Step 3.3 (Verify)**: Run `python3 scripts/generate_docs_index.py --check` and `make verify`.

### Execution Group 4: Self-Verifying Directives & `docs/references/lessons.md` (TDD)
- [x] **Step 4.1 (Red)**: Write `tests/unit/test_check_agents_md.py` verifying repo-path resolution across directives + `README.md`, `python_floor()` on complex `requires-python` specifiers, ruff/mypy pin validation, case-exact `git ls-files -s` tracking, and word ceiling enforcement. Verify tests fail.
- [x] **Step 4.2 (Green)**: Implement `scripts/check_agents_md.py`, create `docs/references/lessons.md`, and update multi-agent directives (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `DSH.md`, `CODEX.md`) with 3-way knowledge routing.
- [x] **Step 4.3 (Verify)**: Run `python3 scripts/check_agents_md.py` and `make verify`.

### Execution Group 5: Upgraded Verifier Subagent & Behavioral TDD Skill
- [x] **Step 5.1 (Red)**: Add unit test assertions in `tests/unit/test_multi_tool_directives.py` verifying `.claude/agents/verifier.md`, upgraded `.gemini/agents/auditor.md` ("beyond green" checks), `docs/references/lessons.md`, and `.gemini/skills/tdd/` + `.agents/skills/tdd/` (`SKILL.md`, `mocking.md`, `tests.md`). Verify new assertions fail.
- [x] **Step 5.2 (Green)**: Author `.claude/agents/verifier.md`, upgrade `.gemini/agents/auditor.md`, and add `tdd/` skill files to `.gemini/skills/tdd/` and `.agents/skills/tdd/`.
- [x] **Step 5.3 (Verify)**: Run `make verify` and `make eval`.

### Execution Group 6: `.gitignore`, CI Hygiene & Phase 1 Verification
- [x] **Step 6.1**: Update `.gitignore` with `.claude/*` team allowlist, `.playwright-mcp/`, and `gha-creds-*.json`.
- [x] **Step 6.2**: Update `.github/workflows/artifact-integrity.yml` to add a fast zero-dependency `docs` job (`fetch-depth: 0`) running `check_docs_chain.py`, `generate_docs_index.py --check`, `check_agents_md.py`, and personal-config / home-path leak checks, plus wire checks into `scripts/verify.sh` and `Makefile`.
- [x] **Step 6.3**: Update `docs/FEATURE-MAP.md` - DEFERRED TO PHASE 2 (Phase 2 creates `docs/FEATURE-MAP.md` and `scripts/check_feature_map.py`; Phase 1 has no feature map file yet).
- [x] **Step 6.4**: Run `make verify && make eval`, regenerate `docs/INDEX.md`, verify zero TODO stubs, and stamp Phase 1 `shipped:` once merged.

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
|---|---|---|
| Hard-pause write gate breaks existing unit tests that create temp files or edit `src/` | High | Isolate guard tests inside `tempfile.TemporaryDirectory()` and make `agent_guard.py` fail open when `docs/plans/` has zero YAML plans |
| Existing `000`-`012` artifacts lack YAML front matter and fail `check_docs_chain.py` | High | Explicitly grandfather `^[0-9]{3}-.*\.md$` files without YAML front matter while strictly validating all `YYYY-MM-DD-*.md` files |
| Existing `evals/eval-config.json` fails on updated templates | Medium | Keep every required heading string in `docs/templates/*.template.md` and run `make eval` after Group 2 |
| `check_agents_md.py` flags illustrative example paths in directives | Medium | Maintain explicit `_NOT_A_PATH` filter for template placeholders (`YYYY-MM-DD`, `NNN-`, `<...>`, URLs) |

---

## 5. Proof of Correctness & Harness

- [x] **Command**: `make verify` exits code 0.
- [x] **Command**: `make eval` exits code 0.
- [x] **Gates**: `python3 scripts/check_docs_chain.py`, `python3 scripts/generate_docs_index.py --check`, and `python3 scripts/check_agents_md.py` all exit code 0.
- [x] **Bidirectional Tests**: All new unit tests in `tests/unit/test_agent_guard.py`, `tests/unit/test_check_docs_chain.py`, `tests/unit/test_generate_docs_index.py`, and `tests/unit/test_check_agents_md.py` pass in both block and allow directions.
- [x] **Zero Anti-Shortcuts**: No `TODO`, `FIXME`, or stub implementations remain.
