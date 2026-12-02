---
slug: spec-template-mermaid-diagrams
kind: intent
status: accepted
---

# Intent: Add Mermaid Architecture and Sequence Diagrams to Design Spec Template

**Author**: Agent (requested by User)  
**Date**: 2026-12-02  
**Status**: Accepted  
**Target Milestone**: v1.1-evolution  

---

## 1. Problem Statement

- **Current State**: [`docs/templates/spec.template.md`](../templates/spec.template.md) currently jumps directly to JSON schemas (`3.1 Data Models & Schemas`) and REST/gRPC/Event endpoint bullet points (`3.2 API Contracts`) inside Section 3 (`Architecture & Interface Contracts`), with no visual system topology or request-flow sequence section.
- **User Pain / Friction**: When specifications cover multi-component services, asynchronous jobs/webhooks, authentication boundaries, or branching error paths, reviewers and implementing agents must reconstruct architecture and step-by-step call order mentally from prose and flat route descriptions. Under Hard Confirm for Design, human reviewers need clear visual diagrams in Stage 2 specs before approving implementation plans.
- **Impact & Urgency**: Adding structured Mermaid architecture and sequence diagram sections to the design spec template and synchronizing authoring prompts, rules, evals, and `bootstrap.sh` / `scripts/bootstrap.sh` establishes consistent visual clarity across `project-start` and every newly bootstrapped repository.

---

## 2. Proposed Outcome

1. Add a mandatory **System Architecture Diagram (Mermaid)** subsection (`3.1`, using a valid `flowchart` example) inside `docs/templates/spec.template.md` under Section 3 (`Architecture & Interface Contracts`).
2. Add a **Sequence Diagram for Complex Flows (Mermaid)** subsection (`3.2`, using a valid `sequenceDiagram` example with `autonumber` and `alt`/`else` branching) for complicated multi-step, async, cross-service, or branching auth/error flows, with an explicit `N/A` rule for trivial single-hop CRUD flows already clear from `3.1`.
3. Synchronize spec authoring rules and instructions (`docs/specs/README.md`, `.gemini/skills/spec-architect/SKILL.md` mirrored at `.agents/skills/spec-architect/SKILL.md`, `.claude/commands/spec-architect.md`, `.gemini/agents/architect.md`), continuous AI regression evals (`evals/eval-config.json` + SHA-256 lock in `evals/manifest.json`), feature surface map (`docs/FEATURE-MAP.md`), and byte-identical `bootstrap.sh` / `scripts/bootstrap.sh` alongside unit and E2E integration tests.

---

## 3. Affected Users & Systems

- **Target Personas / Users**: Human tech leads and developers reviewing Stage 2 specs at Hard Confirm for Design, plus autonomous coding agents across Antigravity, Claude Code, DeepSeek Harness (DSH), Codex, and Cursor.
- **Affected Systems / Services**:
  - Spec template & documentation: `docs/templates/spec.template.md`, `docs/specs/README.md`, `docs/FEATURE-MAP.md`
  - Agent skills, commands & definitions: `.gemini/skills/spec-architect/SKILL.md`, `.claude/commands/spec-architect.md`, `.gemini/agents/architect.md`
  - Continuous evals & integrity lock: `evals/eval-config.json`, `evals/manifest.json`, `evals/run_evals.py`
  - Docs-chain gate & configuration: `scripts/check_docs_chain.py`, `sdlc-guard.json`, `tests/unit/test_check_docs_chain.py`
  - Standalone bootstrapper & test suite: `bootstrap.sh`, `scripts/bootstrap.sh`, `tests/unit/test_multi_tool_directives.py`, `tests/integration/test_bootstrap_e2e.py`
- **Third-Party Dependencies**: Native Markdown Mermaid fenced code blocks (` ```mermaid `) rendered natively on GitHub and Markdown viewers (no external image binaries or rendering daemons required).

---

## 4. Constraints & Boundaries

- **Backward Compatibility with Evals**: Must preserve all existing `required_sections` in `evals/eval-config.json` (`User Stories & Acceptance Criteria`, `Architecture & Interface Contracts`, `Policy, Security & Quality Constraints`).
- **Bootstrap Parity**: `bootstrap.sh` and `scripts/bootstrap.sh` MUST remain byte-identical (`bash -n` clean and `test_bootstrap_e2e.py` green).
- **Em-Dash Cleanliness**: Keep zero em-dashes in updated templates and generated spec scaffolding so repositories configured with `forbid_em_dash: true` stay compatible.
- **No Raw Local Paths or Secrets**: Zero workstation home-directory paths, secrets, or real PII in template Mermaid examples or embedded snippets.
- **Out of Scope**:
  - Retrofitting existing historical/shipped specifications under `docs/specs/` prior to `spec_mermaid_since: "2026-12-02"`.

---

## 5. Open Questions & Assumptions

1. **Design Review Resolution (A+B Approved on 2026-12-02)**: Resolved to implement **Option A + Option B**, enforcing Mermaid diagram presence across `docs/templates/spec.template.md`, `evals/eval-config.json`, agent skills/prompts, and `scripts/check_docs_chain.py` using bounded cutoff `spec_mermaid_since: "2026-12-02"` in `project-start` and `spec_mermaid_since: ""` in `bootstrap.sh`.
2. **Assumption**: Complex flows warranting a `sequenceDiagram` include multi-service orchestration, async queues/webhooks, retry/timeout handling, or branching authorization/error paths, whereas single-hop CRUD endpoints may mark Subsection `3.2` as `N/A: single-hop flow covered by Section 3.1`.

---

## 6. Approval & Handover

- **Product Owner Review**: [x] Accepted directly from user requirement on 2026-12-02
- **Ready for Stage 2 (Design)**: [`docs/specs/2026-12-02-spec-template-mermaid-diagrams-design.md`](../specs/2026-12-02-spec-template-mermaid-diagrams-design.md)
