# Stage 2b: Implementation Plans (`plans/`)

This directory houses all Stage 2b implementation plans and the release roadmap. Plans are executed in Stage 3 (Build).

## 🎯 Rules
1. **Plan Before Code**: Never implement non-trivial code changes without an approved plan in `docs/plans/`.
2. **Hard Pause Before Implementation**: A newly written plan stops at `status: draft` until the user explicitly approves it (`status: approved`) and it is promoted to `status: in-progress`. Never write code in the same turn that drafts the plan. On approval, the front matter gains `approved_by` and `approved_on` (AGENTS.md rule 2), validated by `check_docs_chain.py` when `require_approval_stamp` is on.
3. **Micro-Stepped Tasks**: Break work into small, atomic execution groups with explicit `Red -> Green -> Refactor` TDD steps.
4. **Traceability & YAML Front Matter**: Every new plan carries YAML front matter (`slug`, `kind: plan`, `status`, `parent`) pointing to a valid `docs/specs/` file. `scripts/check_docs_chain.py` enforces the status state machine (`draft -> approved -> in-progress -> shipped` with reachable `shipped: <sha>`).
5. **Spec-Amendment-on-Removal**: Removing, renaming, or retiring an existing user-facing feature, CLI command, API endpoint, or invariant requires amending the parent spec first (marking the retired behavior with `status: superseded` or explicit removal criteria) before executing the deletion plan.
6. **Dropped-Task Idiom**: When a planned task is intentionally skipped after approval, never silently delete it or leave it unchecked on a `shipped` plan. Mark it `- [x] <Task> - DROPPED: <reason>` so `check_docs_chain.py` sees the accounting trail.
7. **Feature-Map Accounting**: Once `docs/FEATURE-MAP.md` exists, every new `shipped` plan must account for it explicitly (either updating `docs/FEATURE-MAP.md` or noting `- [x] Update docs/FEATURE-MAP.md - N/A (<reason>)`).
8. **Adversarial Plan Review**: Run `.agents/skills/adversarial-review/SKILL.md` or the `verifier` subagent (`.agents/agents/verifier.md`) (bounded `max 2` passes) to catch ordering bugs and false codebase assumptions.
9. **Living Document**: Tick Build tasks as you complete them. Stage 5 (`pr-review`) ticks the Ship box and stamps `status: shipped` + `shipped: <short-sha>` in the same edit on the feature branch before merging; commits on `main` are blocked and a fully ticked plan that is not `shipped` fails `make verify`.
10. **File Change Map Scope & Zero-Decision Rule**: Declare every target file under `## 2. File Change Map` with `Create | Modify | Delete` change types and leave zero unresolved design decisions in the plan. When `enforce_plan_file_boundary: true` is set in `sdlc-guard.json` (`.sdlc/guard.json`), `scripts/agent_guard.py` enforces this map as an explicit `code_prefixes` write allowlist.

## 📄 File Naming Convention
- `00-ROADMAP.md` (Release milestones and progress tracking)
- `YYYY-MM-DD-<slug>-plan.md` (Required for all new plans, e.g., `2026-11-30-claims-status-plan.md`; multi-phase work uses `-phase-N.md`)
- Legacy numbered plans (`000`–`012`) predate YAML front matter and are grandfathered.
