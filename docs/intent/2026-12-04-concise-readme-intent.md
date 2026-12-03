---
slug: concise-readme
kind: intent
status: accepted
---

# Intent: Concise, Attention-Grabbing README

**Author**: Maintainer + Antigravity
**Date**: 2026-12-04
**Target Milestone**: v1.1

---

## 1. Problem Statement

- **Current State**: `README.md` is 238 lines with 32 links. The six stages are explained three times (a 52-line ASCII diagram, a stage table, and a seven-part walkthrough). Quick Start is the last section (line 207). The GitHub admin setup and `make verify` internals sit in the README although `ONBOARDING.md` and `AGENTS.md` already cover them.
- **User Pain / Friction**: A newcomer reads about 200 lines before the first command, and maintainers keep three copies of the stage description in sync (the docs audit found drift caused by exactly this).
- **Impact & Urgency**: The README is the first page visitors see on GitHub; length and repetition reduce adoption.

---

## 2. Proposed Outcome

- A README of roughly 90–110 lines that shows the value in the first screen and the first command within the first 40 lines.
- Each stage is described once in the README (one Mermaid diagram plus one merged table); detail lives in `ONBOARDING.md` and `AGENTS.md` and is linked, not copied.
- All links and backtick paths still resolve, and no content is lost from the repository as a whole.

---

## 3. Affected Users & Systems

- **Target Personas / Users**: first-time visitors, adopters bootstrapping a project, contributors.
- **Affected Systems / Services**: `README.md` only (documentation).
- **Third-Party Dependencies**: GitHub Mermaid rendering.

---

## 4. Constraints & Boundaries

- **Security & Privacy**: none.
- **Performance**: none.
- **Backward Compatibility**: keep the badge anchors that point inside the README valid; keep every claim true to current code (retired-name test, `check_agents_md.py`).
- **Out of Scope**: rewriting `ONBOARDING.md` or `AGENTS.md`; changing the README that `bootstrap.sh` generates for new projects; adding a LICENSE.

---

## 5. Open Questions & Assumptions

1. Diagram: Mermaid flowchart (maintainer accepted the recommended option).
2. The "Traditional vs AI-native" comparison column is dropped; a three-bullet "Why" section replaces it (recommended option accepted).

---

## 6. Approval & Handover
- **Product Owner Review**: [x] Approved by maintainer on 2026-12-04 ("go")
- **Next Artifact**: `docs/plans/2026-12-04-concise-readme-plan.md` (`parent: none`; documentation-only change, no design spec)
