---
name: spec-architect
description: "Stage 2a (Spec). Transform an accepted intent into an unambiguous, testable docs/specs/YYYY-MM-DD-<slug>-design.md at status draft, with Mermaid diagrams, Gherkin acceptance criteria, Author-Decides options, Alternatives Considered, and Risks."
---

# Spec Architect Skill

Use this skill to convert `docs/intent/YYYY-MM-DD-[feature-slug]-intent.md` into a formal `docs/specs/YYYY-MM-DD-[feature-slug]-design.md`. Invoke it as `/spec-architect` in Claude Code or Cursor.

## 🎯 Process
1. **Intent Reconciliation**: Read the linked intent artifact and verify whether goals, scope boundaries, and constraints agree. Surface any contradiction before authoring architecture.
2. **Author Decides Architecture (Up to 3 Options)**:
   - Evaluate up to 3 concrete architectural approaches and select one decisive recommendation without hiding trade-offs.
   - Record every non-trivial declined option and the author's concrete rejection rationale under `## 4. Alternatives Considered & Trade-Offs`.
   - Document operational failure modes and mitigations in `## 5. Risks, Failure Modes & Mitigations`.
3. **Apply Security, Mermaid Diagrams & Gherkin Scenarios**:
   - Apply `secure-api-design` skill rules (auth, rate limiting, zero-PII logging).
   - Include a Mermaid system architecture diagram (`flowchart`) in Section 3.1 showing component boundaries, trust boundaries, and data stores.
   - Include a Mermaid sequence diagram (`sequenceDiagram`) in Section 3.2 for complicated multi-step, async, cross-service, or branching flows (or state explicit `N/A: single-hop flow covered by Section 3.1` for trivial single-hop CRUD).
   - Every requirement MUST contain testable `Given / When / Then` acceptance criteria covering happy paths, auth/forbidden failures, malformed/boundary inputs, and timeouts.
4. **Zero-Decision Readiness & Save**:
   - Resolve schema, route, and edge-case choices inside the spec so downstream plans obey the Zero-Decision Rule.
   - Format strictly using `docs/templates/spec.template.md` and save to `docs/specs/YYYY-MM-DD-[feature-slug]-design.md` with YAML front matter (`status: draft`).
5. **Review & Hard Confirm**: Run the `adversarial-review` skill (or the `verifier` subagent) on the draft, apply fixes, regenerate `docs/INDEX.md` with `python3 scripts/generate_docs_index.py`, then ask the human to approve. On any clear affirmative reply ("yes", "ok", "looks good", etc.), flip `status: draft` to `status: approved` (AGENTS.md rule 2; add `approved_by`/`approved_on` only if `require_approval_stamp: true`). Plans and code edits stay blocked while any spec is `draft`.

## Do NOT use when
- The intent is not `accepted` (→ `intent-capture`).
- An approved spec already covers the change (→ `plan-author`).
- A restorative bug fix changes no contract (→ `bug-fix`).
- Reviewing someone else's spec (→ `adversarial-review`).

## Output checklist
- [ ] `status: draft`, slug equals the intent's.
- [ ] §3.1 flowchart and §3.2 sequence (or explicit N/A).
- [ ] Gherkin for every requirement, including failure cases.
- [ ] §4 Alternatives and §5 Risks filled.
- [ ] Zero open decisions.
- [ ] `adversarial-review` run (max 2 passes) with every finding dispositioned.
- [ ] `docs/INDEX.md` regenerated.
- [ ] Human asked to approve.
