---
slug: egm-sdlc-integration
kind: plan
status: shipped
shipped: 835c75b
parent: docs/specs/2026-12-02-egm-sdlc-integration-design.md
---

# Plan: Elephant-Goldfish Model (EGM) 3-Layer Hybrid SDLC Integration

**Linked Spec**: [`docs/specs/2026-12-02-egm-sdlc-integration-design.md`](../specs/2026-12-02-egm-sdlc-integration-design.md)  
**Author**: Architect / Engineer Agent  
**Date**: 2026-12-03  
**Status**: Completed  

---

## 1. Scope & Strategy

- **Objective**: Integrate EGM `v0.1.1` disciplines across Layers 1, 2, and 3 while actively enabling EGM workflows inside `project-start` itself for immediate hands-on SDLC testing (`enforce_plan_file_boundary: false` default per decision A5).
- **Strategy**: Strict TDD across 4 sequential execution groups (Wave A Layers 1+2 & repo enablement, Wave B Layer 3 deterministic gates, Bootstrap parity & E2E tests, Verification & Shipped stamp) keeping all existing 139 tests green.
- **Estimated Execution Groups**: 4 groups.

---

## 2. File Change Map

*Target Scope & File Boundary Discipline (`Create | Modify | Delete`)*

| Path | Change Type | Purpose / Description |
| :--- | :--- | :--- |
| `docs/references/operational-recipes.md` | Modify | Add Recipe 4 mapping EGM commands onto Stages 1-6 plus `project-start` test-drive walkthrough |
| `docs/references/companion-plugins.md` | Modify | Mark EGM active in `project-start` and link Recipe 4 walkthrough |
| `README.md` | Modify | Surface `/drift-report` and active EGM companion workflow commands for `project-start` |
| `CLAUDE.md` | Modify | Surface `/drift-report` and active EGM SDLC testing instructions |
| `GEMINI.md` | Modify | Surface `drift-report` and active EGM SDLC testing instructions |
| `DSH.md` | Modify | Surface `drift-report` skill cleanly under word ceiling |
| `docs/templates/spec.template.md` | Modify | Add `Alternatives Considered` and `Risks, Failure Modes & Mitigations` sections |
| `docs/templates/plan.template.md` | Modify | Upgrade `File Change Map` (`Create \| Modify \| Delete`) and Zero-Decision Rule |
| `docs/specs/README.md` | Modify | Add Rule 8 Alternatives Considered & Risk Accountability |
| `docs/plans/README.md` | Modify | Document File Change Map (`Create \| Modify \| Delete`) boundary hygiene and Zero-Decision Rule |
| `.gemini/skills/adversarial-review/SKILL.md` | Modify | Add stateless Goldfish isolation, Paraphrase-First, Zero-Decision, `not run`, 4-way resolution |
| `.gemini/skills/spec-architect/SKILL.md` | Modify | Add Intent Reconciliation, Author Decides Architecture (up to 3 options), and Risks guidance |
| `.claude/commands/spec-architect.md` | Modify | Align slash command with Intent Reconciliation, Alternatives, and Risks |
| `.gemini/agents/architect.md` | Modify | Align architect persona with Alternatives, Risks, and Zero-Decision plan rules |
| `.gemini/skills/drift-report/SKILL.md` | Create | New skill auditing checked-in specs against implementation drift |
| `.claude/commands/drift-report.md` | Create | New Claude slash command `/drift-report` |
| `.gemini/agents/auditor.md` | Modify | Add explicit `not run` accounting and Zero-Decision / Non-Existent Reference verification |
| `.claude/agents/verifier.md` | Modify | Add explicit `not run` vs verified separation and Zero-Decision / reference audit |
| `evals/eval-config.json` | Modify | Lock `Alternatives Considered`, `Risks, Failure Modes & Mitigations`, `Zero-Decision`, `Create \| Modify \| Delete` |
| `evals/manifest.json` | Modify | Refresh SHA-256 lock via `audit_eval_integrity.py --update-manifest` |
| `sdlc-guard.json` | Modify | Add `enforce_plan_file_boundary: false`, `require_spec_alternatives: true`, `spec_alternatives_since: "2026-12-03"` |
| `scripts/agent_guard.py` | Modify | Parse active plan `## 2. File Change Map` and enforce opt-in `enforce_plan_file_boundary` |
| `scripts/check_docs_chain.py` | Modify | Implement bounded `check_spec_alternatives` gate with `spec_alternatives_since` cutoff |
| `bootstrap.sh` | Modify | Synchronize Wave A + Wave B updates (`spec_alternatives_since: ""`, `drift-report`, new templates/skills) |
| `scripts/bootstrap.sh` | Modify | Byte-identical mirror of `bootstrap.sh` |
| `docs/FEATURE-MAP.md` | Modify | Document EGM 3-layer skills, active EGM test-drive, `check_spec_alternatives`, and `enforce_plan_file_boundary` |
| `tests/unit/test_agent_guard.py` | Modify | Add TDD unit tests for opt-in `File Change Map` write boundary |
| `tests/unit/test_check_docs_chain.py` | Modify | Add TDD unit tests for `check_spec_alternatives` cutoff & placeholder handling |
| `tests/unit/test_multi_tool_directives.py` | Modify | Add unit checks for `drift-report`, enhanced skills/templates, and active EGM docs |
| `tests/integration/test_bootstrap_e2e.py` | Modify | Assert `drift-report`, `Alternatives Considered` enforcement, and new `guard.json` keys in fresh scaffold |

---

## 3. Micro-Stepped Execution Groups

### Execution Group 1: Wave A - Layer 1 Recipe, Active Repo EGM Enablement, Layer 2 Templates, Skills & Evals
- [x] **Step 1.1**: Append Recipe 4 & active `project-start` EGM test-drive walkthrough to `docs/references/operational-recipes.md`; update `docs/references/companion-plugins.md`, `README.md`, `CLAUDE.md`, `GEMINI.md`, and `DSH.md`.
- [x] **Step 1.2**: Upgrade `docs/templates/spec.template.md`, `docs/templates/plan.template.md`, `docs/specs/README.md`, and `docs/plans/README.md`.
- [x] **Step 1.3**: Upgrade `adversarial-review`, `spec-architect`, `auditor.md`, `verifier.md`, `architect.md`, and add `drift-report` skill & `/drift-report` command.
- [x] **Step 1.4**: Update `evals/eval-config.json`, refresh `evals/manifest.json` via `python3 scripts/audit_eval_integrity.py --update-manifest`, and run `make eval`.

### Execution Group 2: Wave B - Layer 3 Deterministic Gates (TDD)
- [x] **Step 2.1 (Red)**: Add failing tests in `tests/unit/test_agent_guard.py`, `tests/unit/test_check_docs_chain.py`, and `tests/unit/test_multi_tool_directives.py`.
- [x] **Step 2.2 (Green)**: Implement opt-in `enforce_plan_file_boundary` in `scripts/agent_guard.py`, `check_spec_alternatives` in `scripts/check_docs_chain.py`, and config flags in `sdlc-guard.json`. Verify unit tests, `test_tools.py`, and `ruff check .` pass cleanly.

### Execution Group 3: Bootstrap Sync, Feature Map & E2E Tests
- [x] **Step 3.1**: Synchronize updated templates, docs, skills, commands, directives, `eval-config.json`, `agent_guard.py`, `check_docs_chain.py`, and `guard.json` (`spec_alternatives_since: ""`) into `bootstrap.sh` and `scripts/bootstrap.sh`; confirm `cmp -s` and `bash -n`.
- [x] **Step 3.2**: Update `tests/integration/test_bootstrap_e2e.py` and `docs/FEATURE-MAP.md`.

### Execution Group 4: Verification, Commit, Shipped Stamp & Open PR #2
- [x] **Step 4.1**: Run `make verify`, `make eval`, `python3 scripts/check_docs_chain.py --require-plan-for-code --base main`, and `uv run python -m src.cli review-pr --base main`.
- [x] **Step 4.2**: Commit implementation explicitly, stamp this plan `status: shipped` with `shipped: <sha>`, update `docs/FEATURE-MAP.md` & `docs/INDEX.md`, verify green, commit stamp, push branch, and create PR #2 via `gh` with CI checks green.

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| Retroactive failure on pre-existing specs under Alternatives check | High | Set `spec_alternatives_since: "2026-12-03"` in repo `sdlc-guard.json` while setting `""` in `bootstrap.sh` |
| `File Change Map` path/glob formatting variance causes false denials | Medium | Normalize `./` prefixes, strip backticks, support dir prefixes and `fnmatch` globs; keep `enforce_plan_file_boundary: false` default |
| Modifying `evals/eval-config.json` invalidates SHA-256 manifest lock | Medium | Re-lock via `python3 scripts/audit_eval_integrity.py --update-manifest` and verify with `make eval` |
| `README.md` or directive updates trip `test_readme_cleanliness.py` or `check_agents_md.py` | Medium | Preserve required badges/`ONBOARDING.md` links, avoid ASCII directory trees, and verify all backticked paths resolve |

---

## 5. Proof of Correctness & Harness

- [x] **Sync**: `cmp -s bootstrap.sh scripts/bootstrap.sh` and `bash -n bootstrap.sh` exit 0.
- [x] **Verify**: `make verify` exits code 0 (`ruff check .`, docs chain, index, directive checks, boundaries, feature map, unit + E2E suite).
- [x] **Eval**: `make eval` exits code 0 (5/5 evals, SHA-256 manifest, reference + mutant graders).
- [x] **PR Review Gate**: `uv run python -m src.cli review-pr --base main` reports `Verdict: PASS`.
- [x] **Traceability**: `python3 scripts/check_docs_chain.py --require-plan-for-code --base main` exits code 0.
