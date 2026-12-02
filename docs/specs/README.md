# Stage 2: Technical Specifications (`specs/`)

This directory houses all Stage 2 technical design and requirements specifications.

## 🎯 Rules
1. **Direct Linkage & YAML Front Matter**: Every new spec (`YYYY-MM-DD-<slug>-design.md`) carries YAML front matter (`slug`, `kind: spec`, `status`) and links to an `accepted` intent in `docs/intent/`.
2. **Hard Confirm for Design**: Every new design spec starts at `status: draft` and pauses for explicit human confirmation (`status: approved`). `scripts/agent_guard.py` and `scripts/check_docs_chain.py` block plan creation and code edits while any design spec sits at `status: draft`.
3. **Gherkin Acceptance Criteria**: Every capability must define unambiguous `Given / When / Then` testable scenarios.
4. **Mermaid Architecture & Sequence Diagrams**: Every new design spec must include a Mermaid architecture diagram (`flowchart`) in Section 3.1 and a Mermaid `sequenceDiagram` in Section 3.2 for complicated multi-step, async, cross-service, or branching flows (or state explicit `N/A` in Section 3.2 for trivial single-hop CRUD). `scripts/check_docs_chain.py` enforces this gate via `require_spec_mermaid` and `spec_mermaid_since` in `sdlc-guard.json`.
5. **Institutional Skill Application**: Specs must apply corporate security, brand, and UX skills during generation.
6. **Adversarial Spec Validation**: Run the `spec-validator` subagent (3-skeptic majority review) to detect ambiguities and holes before writing plans.

## 📄 File Naming Convention
- `YYYY-MM-DD-<slug>-design.md` (Required for all new designs, e.g., `2026-12-01-claims-status-design.md`)
- `NNN-feature-name.md` (Legacy grandfathered specs `000`–`012` prior to YAML front-matter adoption)
