---
slug: streamlined-chat-approval
kind: intent
status: accepted
---

# Intent: Streamlined Chat-Based Approval Without Mandatory Stamp Wording

**Author**: Maintainer / Product Owner Agent  
**Date**: 2026-12-09  
**Target Milestone**: v1.3-streamlined-approval  

---

## 1. Problem Statement

- **Current State**: `AGENTS.md` rule 2 (and `scripts/bootstrap/templates/AGENTS.md`) rejects natural affirmative replies (`"ok"`, `"looks good"`, `"continue"`, `"go ahead"`) and requires either naming the artifact with `approve`/`approved`/`promote`/`sign off` or answering `"Approve <path>? [y/N]"` with `"y"`/`"yes"`. Bootstrapped and adopted repos (`emit.py`, `adopt.py`) default to `block_self_promotion: true` and `require_approval_stamp: true`, forcing humans to manually edit files and add `approved_by` / `approved_on` front matter (plus spec §7 sign-off wording). This repo also enforces `require_approval_stamp: true` in `sdlc-guard.json`.
- **User Pain / Friction**: Maintainers must type ritualized approval phrases or manually edit markdown front matter with redundant `approved_by`/`approved_on` wording after already approving a spec, plan, or intent in chat.
- **Impact & Urgency**: Every Stage 1, 2a, and 2b gate across this repo and every bootstrapped/adopted downstream repo incurs unnecessary round-trips and manual file edits.

---

## 2. Proposed Outcome

- Clear affirmative replies in chat (`yes`, `y`, `ok`, `looks good`, `lgtm`, `go ahead`, `proceed`, `sure`, `approve`, and equivalent clear affirmations) count as human approval for intents (`proposed` -> `accepted`), specs (`draft` -> `approved`), and plans (`draft` -> `approved`). Silence, questions, or non-affirmative feedback remain non-approval.
- On approval, the agent flips only the machine-readable YAML `status` field (`draft` -> `approved` for specs/plans; `proposed` -> `accepted` for intents) without requiring `approved_by`, `approved_on`, or spec §7 approval-wording edits.
- Both this repository (`AGENTS.md`, `sdlc-guard.json`, skills, subagents, templates, docs) and `bootstrap.sh` templates/defaults (fresh `init` and brownfield `--adopt`) default to `block_self_promotion: false` and `require_approval_stamp: false`.
- Deterministic draft-blocking in `agent_guard.py`, `.githooks/pre-commit`, `check_docs_chain.py`, and CI remains intact via the `status: draft` -> `approved` state machine.

---

## 3. Affected Users & Systems

- **Target Personas / Users**: Maintainers and developers reviewing intents, specs, and plans across Antigravity/Jetski, Claude Code, Codex, Cursor, GitHub Copilot, and DSH; teams bootstrapping new or adopting existing repos via `bootstrap.sh`.
- **Affected Systems / Services**: Root and template directives (`AGENTS.md`, `scripts/bootstrap/templates/AGENTS.md`), guard configs (`sdlc-guard.json`, bootstrap `emit.py` / `adopt.py` / `update.py` defaults), canonical skills and agents (`.agents/skills/{spec-architect,plan-author,intent-capture}`, `.agents/agents/{architect,product-owner}`, synced `.codex/` and `.github/agents/` adapters), artifact templates and docs READMEs (`docs/templates/{spec,plan}.template.md`, `docs/{specs,plans}/README.md` and bootstrap templates), `bootstrap.sh` packed payload, and unit/integration test suites.
- **Third-Party Dependencies**: None (Python 3.9+ stdlib, POSIX shell, Git).

---

## 4. Constraints & Boundaries

- **Security & Privacy**: Zero workstation home paths in tracked files; deterministic PreToolUse, pre-commit, and CI draft-blocking gates (`require_design_confirm`, `require_plan_before_code`) must stay active; opt-in strict controls (`block_self_promotion: true` and `require_approval_stamp: true`) must remain functional for repos that explicitly configure them.
- **Performance**: No regression to PreToolUse, Stop gate, or `make verify-fast` timings.
- **Backward Compatibility**: Existing historical artifacts in `docs/` that already carry `approved_by` / `approved_on` stamps must continue passing `check_docs_chain.py`; existing downstream user-owned guard configs must not be overwritten unexpectedly during `--update`.
- **Out of Scope**: Removing `status: draft` -> `approved` edits on disk (which would break deterministic hooks, pre-commit, and CI that cannot read chat); removing the `block_self_promotion` or `require_approval_stamp` opt-in mechanisms from `agent_guard.py` or `check_docs_chain.py`; stripping existing approval stamps from historical docs; modifying implementation code or tests during Stage 1.

---

## 5. Open Questions & Assumptions

1. **Missing/corrupt guard config fallback (`DEFAULT_CONFIG["block_self_promotion"]` in `scripts/agent_guard.py`)**: Keep fail-strict `True` when config is missing/unreadable, or align to `False`?
2. **Optional stamp validation when `require_approval_stamp: false`**: Keep `check_docs_chain.py` R2 validating any stamp fields that happen to be present on disk (while not requiring them), or skip stamp validation entirely when disabled?
3. **Template cleanup**: Remove commented `approved_by`/`approved_on` lines from `spec.template.md` / `plan.template.md` and simplify spec §7 sign-off (keeping stamp syntax documented for opt-in strict repos)?
4. **Updater `CREATE` path (`update.py`)**: Ensure newly created guard configs during `--update` match the new `block_self_promotion: false` and `require_approval_stamp: false` defaults while preserving existing user-owned guard configs untouched.

---

## 6. Approval & Handover

- **Product Owner Review**: [x] Accepted by Maintainer on 2026-12-09
- **Ready for Stage 2a (Spec)**: `docs/specs/2026-12-09-streamlined-chat-approval-design.md`
