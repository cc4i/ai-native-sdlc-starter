---
name: spec-architect
description: Transform an approved intent.md into an unambiguous, testable technical spec.md with Gherkin acceptance criteria, API contracts, and edge cases.
---

# Spec Architect Skill

Use this skill to convert `intent/NNN-title.md` into a formal `specs/NNN-title.md`.

## 🎯 Process
1. **Read Intent**: Parse problem, constraints, and open questions from the linked intent artifact.
2. **Apply Architectural & Security Standards**:
   - Apply `secure-api-design` skill rules.
   - Enforce authentication, rate limiting, and zero-PII logging.
3. **Draft Architecture Diagrams (Mermaid)** & **Gherkin Scenarios**:
   - Include a Mermaid system architecture diagram (`flowchart`) in Section 3.1 showing component boundaries, trust boundaries, and data stores.
   - Include a Mermaid sequence diagram (`sequenceDiagram`) in Section 3.2 for complicated multi-step, async, cross-service, or branching flows (or state explicit `N/A: single-hop flow covered by Section 3.1` for trivial single-hop CRUD).
   - Every feature requirement MUST contain testable `Given / When / Then` acceptance criteria covering:
     - Happy path flow.
     - Unauthorized / forbidden access flow.
     - Malformed input / boundary condition flow.
     - Downstream failure / timeout flow.
4. **Format & Save**: Format strictly using `docs/templates/spec.template.md` and save to `docs/specs/YYYY-MM-DD-[feature-slug]-design.md` with YAML front matter (`status: draft`).
