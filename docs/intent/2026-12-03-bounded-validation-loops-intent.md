---
slug: bounded-validation-loops
kind: intent
status: accepted
---

# Intent: Bounded Validation Loops & Claim-Minimality Across Repository Gates (V1, V2, V5, V6)

**Author**: Maintainer / Architect Agent  
**Date**: 2026-12-03  
**Status**: Accepted  
**Target Milestone**: v2.1.0-hardening  

---

## 1. Problem Statement
Several repo-side validation gates in `project-start` can enter infinite or self-amplifying fix-validate cycles where addressing one finding introduces new prose, defensive guards, or test examples that trigger fresh findings:

- **Current State**:
  - **V1 (Stateless Cumulative AI PR Review)**: `.github/workflows/ai-pr-review.yml`, `src/cli.py`, `src/agent/gemini_reviewer.py`, and `src/agent/semantic_reviewer.py` run a stateless LLM review at `temperature: 0.2` over the full cumulative diff (`origin/main...HEAD`) on every `synchronize` push and exit `1` on subjective `"Consider"` findings (`Severity.IMPORTANT -> CHANGES_REQUESTED`).
  - **V2 (Unbounded Native Adversarial Review & Stale Validator Pointers)**: `.gemini/skills/adversarial-review/SKILL.md`, `.gemini/agents/auditor.md`, and `.claude/agents/verifier.md` require stateless Goldfish claim verification without a round cap, settled-findings lock, churn halt, or claim-minimality constraint, while `docs/specs/README.md`, `docs/plans/README.md`, `docs/templates/spec.template.md`, and `REVIEW.md` still reference removed global `spec-validator`, `plan-validator`, and `implementation-validator` names.
  - **V5 (Post-Shipped PR Fix Cycle)**: Once a branch plan is stamped `status: shipped`, follow-up PR review commits are blocked on code edits by `scripts/agent_guard.py` and on `--staged` commits by `scripts/check_docs_chain.py`, forcing a 6-step un-ship, untick, commit, re-stamp, index-regen, and CI-retrigger loop.
  - **V6 (Global Test-Literal Citations & Full-Doc Spec Substring Matching)**: `scripts/check_docs_chain.py:check_citations` fails on illustrative dated `docs/{intent,specs,plans}/YYYY-MM-DD-*.md` strings in tracked tests and `docs/reviews/` logs, while `src/tools/spec_matcher.py` flags `"404"` or `"auth"` anywhere in a spec (including `Out of Scope` and `Alternatives Considered`).
- **User Pain / Friction**: Authors fixing a PR comment or tightening documentation add claims or code hunks that invite another round of subjective review failures, stale plan locks, or spurious citation/matcher blocks.
- **Impact & Urgency**: High. Fixes are strictly local to `project-start` and its `bootstrap.sh` / `scripts/bootstrap.sh` mirrors and can land without breaking existing deterministic quality gates.

---

## 2. Proposed Outcome

- Make subjective semantic Pass 2 `"Consider"` findings non-blocking by default (`PASS` with advisory findings reported), while preserving Pass 1 deterministic blockers and an explicit `--strict-semantic-consider` opt-in.
- Add hard convergence bounds (max 2 passes, settled-findings lock on `CONTEST` / `DECLINE`, forward claim-minimality & churn halt), caller-side EGM limits (`max 1 re-audit`, advisory drift), and updated native reviewer references across skills, agents, and docs.
- Allow follow-up PR fixes on feature branches whose plan was newly stamped `status: shipped` on that branch (via branch-ancestry proof), without weakening fail-closed enforcement on `main` or branches with only historical `shipped` plans.
- Scope `check_citations` away from test fixtures and review reports, scope `SpecComplianceTool` to Gherkin acceptance sections, and synchronize all updated scripts/skills/docs into byte-identical `bootstrap.sh` / `scripts/bootstrap.sh`.

---

## 3. Affected Users & Systems

- **Target Personas / Users**: Repository maintainers, contributors responding to PR reviews, and AI coding agents operating under Antigravity, Claude Code, DSH, Codex, and Cursor.
- **Affected Systems / Services**:
  - `src/cli.py`, `src/agent/gemini_reviewer.py`, `src/agent/semantic_reviewer.py`, `src/tools/spec_matcher.py`, `.github/workflows/ai-pr-review.yml`
  - `.gemini/skills/adversarial-review/SKILL.md`, `.gemini/agents/auditor.md`, `.claude/agents/verifier.md`
  - `scripts/agent_guard.py`, `scripts/check_docs_chain.py`, `bootstrap.sh`, `scripts/bootstrap.sh`
  - `docs/references/operational-recipes.md`, `docs/specs/README.md`, `docs/plans/README.md`, `docs/templates/spec.template.md`, `REVIEW.md`, `docs/FEATURE-MAP.md`
- **Third-Party Dependencies**: None added (pure Python 3.14 stdlib and existing reviewer adapters). Optional external `egm` plugin remains non-blocking.

---

## 4. Constraints & Boundaries

- **Security & Privacy**: Deterministic Pass 1 checks (`SecretScannerTool` secrets and `AstSecurityCheckerTool` `eval`/`exec`/silent `except: pass`) and semantic Pass 2 `BLOCKER` findings (`Important` / `Blocker`) MUST continue failing `review-pr` (`exit 1`).
- **Performance**: All deterministic gates remain zero-dependency Python 3.14 stdlib scripts with sub-second execution on typical diffs.
- **Backward Compatibility**:
  - Preserve direct fail-closed checks on `main`/`master` and on branches whose only `shipped` plans predate `merge-base(base, HEAD)`.
  - Preserve `test_dead_citation_in_tracked_file_fails` behavior for non-test tracked files (`src/`, `scripts/`, `notes.py`, `docs/{intent,specs,plans,references}/`, root docs).
  - Preserve existing `Severity.IMPORTANT` severity mapping inside `GeminiReviewer`, `ClaudeReviewer`, and `OpenAIReviewer` so unit tests asserting finding severities stay intact while `src/cli.py` controls CI blocking escalation.
- **Out of Scope**:
  - Modifying files outside the repository (external plugins or user-global configs).
  - Disabling CI AI PR review, removing `eval` integrity checks, or altering opt-in Tier 3 gates (`V7` remains disabled by default).
  - Refactoring upstream `egm` plugin source code.

---

## 5. Open Questions & Assumptions

1. **Assumption**: Semantic Pass 2 findings with JSON `"severity": "Consider"` still map to `Severity.IMPORTANT` on `ReviewReport.findings` inside `GeminiReviewer` / `BaseSemanticReviewer`, while `src/cli.py` separates Pass 1 deterministic blockers from Pass 2 advisory `Severity.IMPORTANT` items unless `--strict-semantic-consider` is supplied.
2. **Assumption**: Tracking test files (under `tests/`, `test/`, `test_*.py`, `*.test.*`, `*.spec.*`) and `docs/reviews/` reports out of `check_citations` eliminates synthetic test-fixture false positives without hiding broken links in documentation or production code.

---

## 6. Approval & Handover
- **Product Owner Review**: [x] Accepted by User on 2026-12-03 ("want an intent/spec/plan PR to implement the 4 repo-side fixes (V1, V2, V5, V6)")
- **Ready for Stage 2 (Design)**: [`docs/specs/2026-12-03-bounded-validation-loops-design.md`](../specs/2026-12-03-bounded-validation-loops-design.md)
