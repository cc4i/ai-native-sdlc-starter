# Stage 2: Technical Specifications (`specs/`)

This directory houses all Stage 2 technical design and requirements specifications.

## 🎯 Rules
1. **Direct Linkage & YAML Front Matter**: Every new spec (`YYYY-MM-DD-<slug>-design.md`) carries YAML front matter (`slug`, `kind: spec`, `status`) and links to an `accepted` intent in `docs/intent/`.
2. **Hard Confirm for Design**: Every new design spec starts at `status: draft` and pauses for explicit human confirmation (`status: approved`). `scripts/agent_guard.py` and `scripts/check_docs_chain.py` block plan creation and code edits while any design spec sits at `status: draft`.
3. **Gherkin Acceptance Criteria**: Every capability must define unambiguous `Given / When / Then` testable scenarios.
4. **Institutional Skill Application**: Specs must apply corporate security, brand, and UX skills during generation.
5. **Adversarial Spec Validation**: Run the `spec-validator` subagent (3-skeptic majority review) to detect ambiguities and holes before writing plans.

## 📄 File Naming Convention
- `YYYY-MM-DD-<slug>-design.md` (Required for all new designs, e.g., `2026-12-01-claims-status-design.md`)
- `NNN-feature-name.md` (Legacy grandfathered specs `000`–`012` prior to YAML front-matter adoption)
