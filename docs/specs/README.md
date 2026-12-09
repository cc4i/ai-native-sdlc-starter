# Stage 2a: Technical Specifications (`specs/`)

This directory houses all Stage 2a technical design and requirements specifications.

## 🎯 Rules
1. **Direct Linkage & YAML Front Matter**: Every new spec (`YYYY-MM-DD-<slug>-design.md`) carries YAML front matter (`slug`, `kind: spec`, `status`) and links to an `accepted` intent in `docs/intent/`.
2. **Hard Confirm for Design**: Every new design spec starts at `status: draft` and pauses for human confirmation (`status: approved`). `scripts/agent_guard.py` and `scripts/check_docs_chain.py` block plan creation and code edits while any design spec sits at `status: draft`. On any clear affirmative human reply in chat ("yes", "ok", "looks good", etc.), the agent flips `status: draft` to `status: approved` (AGENTS.md rule 2); `approved_by` and `approved_on` stamps are optional unless `require_approval_stamp: true` is enabled.
3. **Gherkin Acceptance Criteria**: Every capability must define unambiguous `Given / When / Then` testable scenarios.
4. **Mermaid Architecture & Sequence Diagrams**: Every new design spec must include a Mermaid architecture diagram (`flowchart`) in Section 3.1 and a Mermaid `sequenceDiagram` in Section 3.2 for complicated multi-step, async, cross-service, or branching flows (or state explicit `N/A` in Section 3.2 for trivial single-hop CRUD). `scripts/check_docs_chain.py` enforces this gate via `require_spec_mermaid` and `spec_mermaid_since` in `sdlc-guard.json`.
5. **Institutional Skill Application**: Specs must apply corporate security, brand, and UX skills during generation.
6. **Adversarial Spec Review**: Run `.agents/skills/adversarial-review/SKILL.md` (stateless Goldfish review; bounded `max 2` passes with settled-findings lock and claim-minimality) before writing plans.
7. **Optional Companion Plugins Convention**: Any future spec integrating an external plugin or optional CLI companion MUST register it in `docs/references/companion-plugins.md` (with install commands per agent and SDLC stage mapping), remain strictly non-blocking when absent, and surface install reminders via the standard `bootstrap.sh` completion banner and scaffolded `README.md` section rather than vendoring plugin code.
8. **Alternatives Considered & Risk Accountability**: Every new design spec MUST document non-trivial rejected options in `## 4. Alternatives Considered & Trade-Offs` and failure mitigations in `## 5. Risks, Failure Modes & Mitigations`. `scripts/check_docs_chain.py` enforces non-empty `Alternatives Considered` sections via `require_spec_alternatives` and `spec_alternatives_since` in `sdlc-guard.json` (`.sdlc/guard.json`).

## 📄 File Naming Convention
- `YYYY-MM-DD-<slug>-design.md` (Required for all new designs, e.g., `2026-12-01-claims-status-design.md`)
- Legacy numbered specs (`000`–`012`) predate YAML front matter and are grandfathered.
