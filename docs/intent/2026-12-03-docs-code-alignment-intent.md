---
slug: docs-code-alignment
kind: intent
status: accepted
---

# Intent: Align Live Documentation with Current Code and Fix Bugs Found by the Docs Audit

**Author**: Maintainer (request) / Architect Agent (draft)  
**Date**: 2026-12-03  
**Status**: Accepted  
**Target Milestone**: v2.2.1  

---

## 1. Problem Statement

- **Current State**: A read-only audit of every live markdown file (and the markdown `bootstrap.sh` generates) against `main @ ab0c72b` found about 85 verified mismatches: retired names (`/grill-me`, validator subagents, `auditor`, `NNN-title.md` naming, `-phase-1.md` plans, stages "Plan/Design/Build"), capability claims the code does not implement (multi-provider `make review-pr` by default, auto-drafted incident intents, `@agent fix`, CodeGraph-aware ReviewAgent, ruff/pytest/integrity lock in generated projects), wrong process instructions (stamp a plan shipped after merge, overstated guard coverage), broken links, a stale roadmap, and six real code defects.
- **User Pain / Friction**: Humans and agents follow the docs. Wrong instructions cause blocked commits (shipped stamp on `main`), failing `make verify` (missing INDEX regeneration, all-boxes-ticked plans), and false confidence in gates that do not exist.
- **Impact & Urgency**: Every bootstrapped project inherits the generated-doc errors.

---

## 2. Proposed Outcome

- Every claim in live docs and generated docs matches the code it describes; retired names and naming schemes are gone from live docs.
- The six defects found by the audit are fixed with regression tests: `new-intent.sh` titles with `/ & \`; `gh pr merge -s/-r` not blocked; review reports in `docs/reviews/` never validated or indexed; unfilled spec template passing the Alternatives gate; Claude `NotebookEdit` path not read by the guard; `product-owner` lacking `Bash` for `make new-intent`.
- The roadmap lists every shipped plan.

---

## 3. Affected Users & Systems

- **Target Personas / Users**: maintainers, bootstrapped-project teams, every coding agent reading `AGENTS.md` and skills.
- **Affected Systems / Services**: live docs, `docs/templates/`, `.agents/` skills and subagents, `scripts/new-intent.sh`, `scripts/agent_guard.py`, `scripts/check_docs_chain.py`, `scripts/generate_docs_index.py`, `bootstrap.sh` / `scripts/bootstrap.sh` embeds.
- **Third-Party Dependencies**: none.

---

## 4. Constraints & Boundaries

- **Security & Privacy**: guard changes only widen what is blocked (short merge flags, notebook path).
- **Backward Compatibility**: historical intent/spec/plan/review records stay untouched; `legacy_max_number` grandfathering unchanged.
- **Out of Scope**: implementing the unbuilt features the docs described (auto incident drafting, `@agent fix`, CodeGraph-aware review, multi-provider default review); choosing a project license.

---

## 5. Open Questions & Assumptions

1. Assumption: when a doc describes an unbuilt feature, the doc is corrected rather than the feature built.
2. Assumption: the `LICENSE` badge is removed until the owner adds a license file.

---

## 6. Approval & Handover

- **Product Owner Review**: [x] Requested by maintainer on 2026-12-03 ("audit *.md … align with latest code")
- **Ready for Stage 2a (Spec)**: `docs/specs/2026-12-03-docs-code-alignment-design.md`
