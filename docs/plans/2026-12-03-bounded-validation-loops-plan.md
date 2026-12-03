---
slug: bounded-validation-loops
kind: plan
status: shipped
shipped: d444c40
parent: docs/specs/2026-12-03-bounded-validation-loops-design.md
---

# Plan: Bounded Validation Loops & Claim-Minimality Across Repository Gates (V1, V2, V5, V6)

**Linked Spec**: [`docs/specs/2026-12-03-bounded-validation-loops-design.md`](../specs/2026-12-03-bounded-validation-loops-design.md)  
**Author**: Architect / Engineer Agent  
**Date**: 2026-12-03  
**Status**: Completed  

---

## 1. Scope & Strategy

- **Objective**: Bound validation loops and claim-expansion across V1 (CI semantic PR review), V2 (native adversarial review skills/agents + caller EGM bounds + stale validator cleanup), V5 (branch-shipped follow-up PR fixes), and V6 (scoped citations and Gherkin-scoped `SpecComplianceTool`), synchronized into `bootstrap.sh` and `scripts/bootstrap.sh`.
- **Strategy**: Strict TDD across 5 sequential execution groups (`Red -> Green -> Verify`) while keeping all existing 142 tests and 5 AI evals green and leaving `enforce_plan_file_boundary: false` unchanged.
- **Estimated Execution Groups**: 5 groups.

---

## 2. File Change Map

*Target Scope & File Boundary (`Create | Modify | Delete`) & Zero-Decision Rule: Every API route, file path, schema change, and choice is settled here before implementation begins.*

| Path | Change Type | Purpose / Description |
| :--- | :--- | :--- |
| `docs/specs/2026-12-03-bounded-validation-loops-design.md` | Modify | Promote spec `status: draft -> approved` and link Stage 3 plan |
| `docs/plans/2026-12-03-bounded-validation-loops-plan.md` | Create | Implementation plan for V1, V2, V5, V6 fixes |
| `src/cli.py` | Modify | Add `--strict-semantic-consider` and extract non-blocking Pass 2 `merge_semantic_report` |
| `src/agent/semantic_reviewer.py` | Modify | Add claim-minimality constraint to `SEMANTIC_REVIEW_SYSTEM_PROMPT` |
| `src/agent/gemini_reviewer.py` | Modify | Add claim-minimality constraint to `GEMINI_REVIEW_SYSTEM_PROMPT` |
| `src/tools/spec_matcher.py` | Modify | Scope keyword checks to `## 2. User Stories & Acceptance Criteria` and `gherkin` blocks |
| `.github/workflows/ai-pr-review.yml` | Modify | Document default non-blocking advisory `"Consider"` behavior |
| `.gemini/skills/adversarial-review/SKILL.md` | Modify | Add `max 2` passes, settled-findings lock, claim-minimality, and Churn Halt |
| `.gemini/agents/auditor.md` | Modify | Add bounded `max 2` pass check and claim-minimality / Churn Halt rules |
| `.claude/agents/verifier.md` | Modify | Add bounded `max 2` pass check and claim-minimality / Churn Halt rules |
| `docs/references/operational-recipes.md` | Modify | Add caller-side EGM bounds (`max 1 re-audit`, diff-only re-check, advisory drift) |
| `docs/specs/README.md` | Modify | Replace stale `spec-validator` reference with bounded `adversarial-review` / `auditor` |
| `docs/plans/README.md` | Modify | Replace stale `plan-validator` reference with bounded `adversarial-review` / `auditor` |
| `docs/templates/spec.template.md` | Modify | Replace stale `spec-validator` reference in Section 7 sign-off line |
| `REVIEW.md` | Modify | Replace stale `implementation-validator` reference; document bounded `@agent fix` & advisory `Consider` |
| `scripts/agent_guard.py` | Modify | Allow branch-shipped follow-up edits using merge-base non-ancestry proof |
| `scripts/check_docs_chain.py` | Modify | Share branch-shipped follow-up proof in `--staged` mode and skip tests/`docs/reviews/` in `check_citations` |
| `bootstrap.sh` | Modify | Synchronize updated templates, docs, skills, agents, `REVIEW.md`, `agent_guard.py`, `check_docs_chain.py` |
| `scripts/bootstrap.sh` | Modify | Byte-identical mirror of `bootstrap.sh` |
| `docs/FEATURE-MAP.md` | Modify | Document `--strict-semantic-consider`, bounded 2-pass review, branch-shipped fixes, scoped matchers |
| `docs/INDEX.md` | Modify | Regenerated artifact index via `generate_docs_index.py` |
| `tests/unit/test_cli_pr.py` | Modify | TDD tests for `merge_semantic_report` and `--strict-semantic-consider` |
| `tests/unit/test_semantic_reviewer.py` | Modify | Assert claim-minimality rule in `SEMANTIC_REVIEW_SYSTEM_PROMPT` |
| `tests/unit/test_gemini_reviewer.py` | Modify | Assert claim-minimality rule in `GEMINI_REVIEW_SYSTEM_PROMPT` |
| `tests/unit/test_tools.py` | Modify | TDD tests for Gherkin-scoped `SpecComplianceTool` ignoring `Out of Scope` / `Alternatives` |
| `tests/unit/test_multi_tool_directives.py` | Modify | Verify V2 convergence rules, caller EGM caps, and zero stale validator names |
| `tests/unit/test_agent_guard.py` | Modify | TDD tests for V5 branch-shipped edit allowance vs historical/main fail-closed denial |
| `tests/unit/test_check_docs_chain.py` | Modify | TDD tests for V5 `--staged` branch-shipped support and V6 test/review citation skip |
| `tests/integration/test_bootstrap_e2e.py` | Modify | Assert V2 bounded convergence & clean validator docs in freshly scaffolded repo |

---

## 3. Micro-Stepped Execution Groups

### Execution Group 1: V1 & V6 in `src/` (TDD)
- [x] **Step 1.1 (Red)**: Add failing tests in `tests/unit/test_cli_pr.py`, `tests/unit/test_semantic_reviewer.py`, `tests/unit/test_gemini_reviewer.py`, and `tests/unit/test_tools.py`.
- [x] **Step 1.2 (Green)**: Implement `--strict-semantic-consider` & `merge_semantic_report` in `src/cli.py`, claim-minimality prompts in `src/agent/{semantic,gemini}_reviewer.py`, workflow note in `.github/workflows/ai-pr-review.yml`, and `_extract_acceptance_scope` in `src/tools/spec_matcher.py`. Verify targeted pytest passes.

### Execution Group 2: V2 Native Review Convergence & Stale Validator Cleanup
- [x] **Step 2.1**: Update `.gemini/skills/adversarial-review/SKILL.md`, `.gemini/agents/auditor.md`, and `.claude/agents/verifier.md` with `max 2` passes, settled-findings lock, claim-minimality, and Churn Halt.
- [x] **Step 2.2**: Update `docs/references/operational-recipes.md`, `docs/specs/README.md`, `docs/plans/README.md`, `docs/templates/spec.template.md`, and `REVIEW.md` to add caller EGM bounds and remove stale validator names. Update `tests/unit/test_multi_tool_directives.py` and verify `make eval` + `check_agents_md.py`.

### Execution Group 3: V5 & V6 in Gate Scripts (TDD)
- [x] **Step 3.1 (Red)**: Add failing tests in `tests/unit/test_agent_guard.py` (branch-shipped follow-up edits vs historical/`main` fail-closed) and `tests/unit/test_check_docs_chain.py` (`--staged` branch-shipped support + scoped `check_citations`).
- [x] **Step 3.2 (Green)**: Implement V5 in `scripts/agent_guard.py` and V5 + V6 in `scripts/check_docs_chain.py`. Verify unit tests, `test_tools.py`, and `ruff check .` pass cleanly.

### Execution Group 4: Bootstrap Parity, E2E Tests & Feature Map
- [x] **Step 4.1**: Sync V2, V5, and V6 changes (preserving layout tokens) into `bootstrap.sh` and copy to `scripts/bootstrap.sh`; verify `cmp -s` and `bash -n`.
- [x] **Step 4.2**: Update `tests/integration/test_bootstrap_e2e.py` and `docs/FEATURE-MAP.md`. Run `uv run pytest tests/integration/test_bootstrap_e2e.py -v`.

### Execution Group 5: Verification, Commits, Shipped Stamp & Open PR
- [x] **Step 5.1**: Run hygiene check, `make verify`, `make eval`, `python3 scripts/check_docs_chain.py --require-plan-for-code --base main`, and `uv run python -m src.cli review-pr --base main`.
- [x] **Step 5.2**: Commit implementation explicitly, stamp this plan `status: shipped` with `shipped: <sha>`, update `docs/FEATURE-MAP.md` & `docs/INDEX.md`, verify green, commit stamp, push branch, and open PR with CI green.

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| Advisory `Consider` still needs strict opt-in in some CI setups | Low | Expose `--strict-semantic-consider` on `review-pr` while keeping advisory Pass 2 non-blocking by default |
| Branch-shipped check unlocks historical `shipped` plans | High | Require non-`main` branch, 0 drafts, `approved` parent spec, valid hex SHA reachable from `HEAD`, and NOT ancestor of `merge-base` |
| Changing `check_citations` breaks existing citation regression test | Medium | Only skip test directories/files and `docs/reviews/`, keeping `notes.py`, `src/`, `scripts/`, and non-review `docs/` enforced |
| Pre-existing `test_agent_guard.py` `shipped` test breaks | Medium | That fixture has no `shipped` SHA and no feature branch off `main`, so it continues denying cleanly |

---

## 5. Proof of Correctness & Harness

- [x] **Sync**: `cmp -s bootstrap.sh scripts/bootstrap.sh` and `bash -n bootstrap.sh` exit 0.
- [x] **Verify**: `make verify` exits code 0 (`ruff check .`, docs chain, index, directive checks, boundaries, feature map, full pytest suite).
- [x] **Eval**: `make eval` exits code 0 (`5/5` evals, SHA-256 lock, reference + mutant graders).
- [x] **PR Review Gate**: `uv run python -m src.cli review-pr --base main` reports `Verdict: PASS`.
- [x] **Traceability**: `python3 scripts/check_docs_chain.py --require-plan-for-code --base main` exits code 0.
