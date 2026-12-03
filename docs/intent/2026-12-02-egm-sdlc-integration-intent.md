---
slug: egm-sdlc-integration
kind: intent
status: accepted
---

# Intent: Elephant-Goldfish Model (EGM) 3-Layer Hybrid SDLC Integration

**Author**: User & Agent  
**Date**: 2026-12-02  
**Status**: Accepted  
**Target Milestone**: v1.1-evolution  

---

## 1. Problem Statement

- **Current State**: `project-start` enforces deterministic lifecycle gates (`scripts/agent_guard.py`, `scripts/check_docs_chain.py`, Hard Confirm for Design and Plan, and Mermaid spec diagrams), while upstream authoring and review skills (`intent-capture`, `spec-architect`, `adversarial-review`) rely on concise prompts that permit in-thread self-review, lack a mandatory rejected-alternatives rubric, lack a Paraphrase-First comprehension check, lack Zero-Decision plan audits and structured finding resolution, lack semantic spec-to-code drift detection, and do not mechanically enforce a plan's `File Change Map` write boundary.
- **User Pain / Friction**: Single-session authoring creates confirmation bias, vague specs pass into planning without documented trade-offs or failure-mode checks, implementers can edit files outside an approved plan ("Weeds Syndrome"), and checked-in specs can silently diverge from evolving source code.
- **Impact & Urgency**: Integrating the complementary review, comprehension, readiness, and drift disciplines of the Elephant-Goldfish Model (EGM `v0.1.1`) via a lean 3-layer hybrid preserves `bootstrap.sh` minimalism while closing upstream spec/plan blindness and making plan write boundaries mechanically enforceable.

---

## 2. Proposed Outcome

Implement a 3-layer hybrid integration across `project-start` and its standalone bootstrappers (`bootstrap.sh` / `scripts/bootstrap.sh`):

1. **Layer 1 (Optional Plugin Composition)**: Document an integration recipe in [`docs/references/operational-recipes.md`](../references/operational-recipes.md) mapping EGM companion plugin commands (`/egm:egm-brainstorm`, `/egm:egm-review` presets `Feature spec only` on `docs/specs/` and `Implementation plan only` on `docs/plans/`, `/egm:egm-resolve`, `/egm:egm-bootstrap`, `/egm:egm-drift-report`) cleanly onto `project-start`'s 3-artifact SDLC lifecycle without vendoring EGM's 7 skills, 10 agents, or 5 standards.
2. **Layer 2 (Native Lightweight Primitives)**:
   - Upgrade [`docs/templates/spec.template.md`](../templates/spec.template.md) with `Alternatives Considered` and `Risks, Failure Modes & Mitigations`, upgrade [`docs/templates/plan.template.md`](../templates/plan.template.md) with `Target Scope & File Boundary` (`Create`/`Modify`/`Delete`) and Zero-Decision criteria, and lock new template checks in `evals/eval-config.json` + `evals/manifest.json`.
   - Upgrade `.gemini/skills/adversarial-review/SKILL.md` (mirrored at `.agents/skills/adversarial-review/SKILL.md`), `.gemini/skills/spec-architect/SKILL.md`, `.claude/commands/spec-architect.md`, `.gemini/agents/auditor.md`, and `.claude/agents/verifier.md` with stateless Goldfish isolation, Paraphrase-First comprehension verification, Intent Reconciliation, Author Decides Architecture (up to 3 balanced options), Zero-Decision & Non-Existent Reference plan verification, `not run` accounting for failed reviewers, and 4-way finding resolution (`PROPOSE FIX` / `CONTEST` / `ESCALATE` / `DECLINE`).
   - Add a compact native `.gemini/skills/drift-report/SKILL.md` (mirrored via `.agents/skills`) and `.claude/commands/drift-report.md` auditing `docs/specs/*.md` against `src/` for Missing Features, Incomplete Models, Logic Shortcuts, and Architectural Divergence.
3. **Layer 3 (Deterministic Mechanical Gates & Bootstrap Parity)**:
   - Add opt-in `enforce_plan_file_boundary` (`false` default) in `scripts/agent_guard.py` + `sdlc-guard.json` parsing `## 2. File Change Map` from active plans to restrict `code_prefixes` writes to approved target paths/globs.
   - Add bounded `require_spec_alternatives` + `spec_alternatives_since` (`"2026-12-03"` in `project-start` so existing shipped specs stay green; `""` in `bootstrap.sh` for day-1 enforcement on new projects) in `scripts/check_docs_chain.py`.
   - Synchronize `docs/FEATURE-MAP.md`, byte-identical `bootstrap.sh` / `scripts/bootstrap.sh`, unit tests (`tests/unit/test_agent_guard.py`, `tests/unit/test_check_docs_chain.py`, `tests/unit/test_multi_tool_directives.py`), and E2E bootstrap verification (`tests/integration/test_bootstrap_e2e.py`).

---

## 3. Affected Users & Systems

- **Target Personas / Users**: Human tech leads and developers reviewing specs/plans at Hard Confirm gates, plus AI agents across Antigravity, Claude Code, DeepSeek Harness (DSH), Codex, and Cursor.
- **Affected Systems / Services**:
  - Documentation & templates: `docs/references/operational-recipes.md`, `docs/templates/spec.template.md`, `docs/templates/plan.template.md`, `docs/specs/README.md`, `docs/plans/README.md`, `docs/FEATURE-MAP.md`
  - Agent skills, commands & definitions: `.gemini/skills/adversarial-review/SKILL.md`, `.gemini/skills/spec-architect/SKILL.md`, `.gemini/skills/drift-report/SKILL.md`, `.claude/commands/spec-architect.md`, `.claude/commands/drift-report.md`, `.gemini/agents/auditor.md`, `.claude/agents/verifier.md`, `CLAUDE.md`, `GEMINI.md`, `DSH.md`
  - Evals & deterministic gates: `evals/eval-config.json`, `evals/manifest.json`, `sdlc-guard.json`, `scripts/agent_guard.py`, `scripts/check_docs_chain.py`
  - Bootstrapper & tests: `bootstrap.sh`, `scripts/bootstrap.sh`, `tests/unit/test_agent_guard.py`, `tests/unit/test_check_docs_chain.py`, `tests/unit/test_multi_tool_directives.py`, `tests/integration/test_bootstrap_e2e.py`
- **Third-Party Dependencies**: Zero new runtime dependencies; EGM plugin itself remains an optional external companion installed separately by the user.

---

## 4. Constraints & Boundaries

- **No Full Plugin Vendoring**: Do NOT copy EGM's 7 skills, 10 persona files, and 5 standards verbatim into `project-start` or `bootstrap.sh`.
- **Preserve 3-Artifact SDLC Chain**: Retain `docs/intent/`, `docs/specs/`, and `docs/plans/` with YAML front matter, Hard Confirm for Design, Hard Confirm for Plan, and `shipped: <sha>`. Do NOT migrate to single-file `docs/designs/FEATURE.md`.
- **Backward Compatibility**: All existing tests (`130 passed`), existing `evals/eval-config.json` assertions, and pre-`2026-12-03` specs in `docs/specs/` remain green.
- **Em-Dash & Hygiene Compliance**: Keep zero em-dashes (`U+2014`) in templates and zero raw workstation home paths or secrets across all artifacts.
- **Out of Scope**: Mandating full 5-stage multi-agent Goldfish swarms on small 1-file bug fixes, or modifying upstream files inside `~/.gemini/config/plugins/egm`.

---

## 5. Open Questions & Assumptions

1. **Delivery Scope Choice**: Confirm whether to ship all 3 layers (Layer 1 recipe + Layer 2 templates/skills + Layer 3 mechanical gates) together in Stage 3 (recommended) or split Layers 1+2 ahead of Layer 3.
2. **Plan Boundary Guard Default**: Confirm whether `enforce_plan_file_boundary` in `sdlc-guard.json` defaults to `false` (recommended opt-in to avoid unexpected blocks on broad refactors) or `true` in newly bootstrapped repositories.
3. **Assumption**: Newly authored specs in `project-start` starting `2026-12-03` (`spec_alternatives_since: "2026-12-03"`) will satisfy the `Alternatives Considered` requirement naturally because the updated `spec.template.md` includes it.

---

## 6. Approval & Handover

- **Product Owner Review**: [x] Accepted directly from user confirmation ("sounds good, let's on it") on 2026-12-02
- **Ready for Stage 2 (Design)**: [`docs/specs/2026-12-02-egm-sdlc-integration-design.md`](../specs/2026-12-02-egm-sdlc-integration-design.md)
