---
name: plan-author
description: "Stage 2b (Plan). Turn an approved spec into a micro-stepped docs/plans/YYYY-MM-DD-<slug>-plan.md at status draft with a Create/Modify/Delete File Change Map, zero unresolved decisions, TDD execution groups, risks, and proof commands."
---

# Plan Author Skill

Use this skill after the human promotes a spec to `status: approved`. Invoke it as `/plan-author` in Claude Code or Cursor.

## 🎯 Process
1. **Read the approved spec end to end**, plus the code it touches. Inspect callers and blast radius (CodeGraph when available, otherwise targeted search).
2. **Write the plan** with `docs/templates/plan.template.md` at `docs/plans/YYYY-MM-DD-[feature-slug]-plan.md`, YAML front matter `status: draft` and `parent: docs/specs/YYYY-MM-DD-[feature-slug]-design.md`.
3. **File Change Map**: list every path with `Create | Modify | Delete` and its purpose. Every cited path, symbol, or endpoint must exist today or be marked `Create`.
4. **Zero-Decision Rule**: settle every name, schema, route, flag, and library choice in the plan. If a choice cannot be made, stop and escalate instead of deferring it to the implementer.
5. **Execution Groups**: sequential groups of `Red -> Green -> Refactor/Verify` steps small enough to finish and verify independently. Each Build group ends with `make verify`. The last group is always the Ship (Stage 5) group with exactly one unticked box.
6. **Risk Matrix & Proof**: list risks with mitigations and the exact commands that prove completion (`make verify`, `make eval`, `python3 scripts/check_docs_chain.py --require-plan-for-code --base main`).
7. **Review & Hard Confirm**: run the `adversarial-review` skill (plan pass), apply fixes, regenerate `docs/INDEX.md` with `python3 scripts/generate_docs_index.py`, then ask the human to approve. On any clear affirmative reply ("yes", "ok", "looks good", etc.), flip `status: draft` to `status: approved` (AGENTS.md rule 2; add `approved_by`/`approved_on` only if `require_approval_stamp: true`).

## Do NOT use when
- The parent spec is `draft` or missing, unless `bug-fix` classified the work as restorative (`parent: none`) (→ `spec-architect`).
- Implementing an approved plan (→ `tdd` with `engineer`).
- The spec needs design changes (→ `spec-architect`).

## Output checklist
- [ ] `status: draft` and `parent` set.
- [ ] File Change Map marks every path Create, Modify, or Delete.
- [ ] Zero decisions.
- [ ] Each group runs Red → Green → Refactor and ends with `make verify`.
- [ ] Final Ship (Stage 5) group with one unticked box.
- [ ] Risk matrix and proof commands.
- [ ] Plan-pass review run.
- [ ] `docs/INDEX.md` regenerated.
- [ ] Human asked to approve.

## Boundaries
- Never start implementation in this skill.
- If a companion planning skill is installed (for example `superpowers` `writing-plans`), its output still lands in this file and template, never in a separate plans folder.
