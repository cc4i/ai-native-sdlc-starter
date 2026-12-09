---
name: intent-capture
description: "Stage 1 (Intent). Scaffold, interview, and formalize a raw idea, bug, or incident into docs/intent/YYYY-MM-DD-<slug>-intent.md. Use whenever a new feature, requirement, bug report, or metric anomaly arrives. Replaces the former grill-me and new-intent commands."
---

# Intent Capture Skill

Use this skill when a user or team member brings an idea, problem, bug, or incident to the repository. Invoke it as `/intent-capture` in Claude Code or Cursor, or ask any agent to "capture the intent".

## 🎯 Process
1. **Scaffold**: Run `make new-intent TITLE="<Feature Name>"` (or `bash scripts/new-intent.sh "<Feature Name>"`). It creates `docs/intent/YYYY-MM-DD-<slug>-intent.md` from `docs/templates/intent.template.md`. For metric anomalies from `bands.yaml`, use `docs/templates/incident-intent.template.md` instead.
2. **Grill Loop**: Ask targeted questions, at most 3 per turn, like an experienced product analyst:
   - What specific problem does this solve, and for whom?
   - What is the current workaround, and what does it cost?
   - What does a successful outcome look like (measurable if possible)?
   - What are the hard security, latency, privacy, or compliance constraints?
   - What is explicitly OUT of scope for this iteration?
   - Which edge cases and data flows could break it?
3. **Synthesize**: Fill every template section. Record unresolved items under `## 5. Open Questions & Assumptions`; never invent answers.
4. **Index**: regenerate `docs/INDEX.md` with `python3 scripts/generate_docs_index.py`; `make verify` fails while the index is stale.
5. **Handoff**: Ask the human to review and accept the intent. On any clear affirmative reply ("yes", "ok", "looks good", etc.), set `status: accepted` (AGENTS.md rule 2) and move to Stage 2a (`spec-architect`).

## Do NOT use when
- An intent for this slug is already `accepted` (→ `spec-architect`).
- The request is a reproducible defect (→ `bug-fix`, which calls this skill for its intent).
- The user asks for design, libraries, or code (→ `spec-architect` / `plan-author`).

## Output checklist
- [ ] File at `docs/intent/YYYY-MM-DD-<slug>-intent.md` with `kind: intent`, `status: proposed`.
- [ ] Every template section filled; unknowns under Open Questions.
- [ ] Out of Scope lists at least one item.
- [ ] No implementation or library choices.
- [ ] `docs/INDEX.md` regenerated.
- [ ] Human asked to accept.

## Boundaries
- No implementation design, library choices, or code in an intent.
- If a companion brainstorming skill is installed (for example `superpowers` `brainstorming` or `/egm:egm-brainstorm`), its output still lands in this intent file using this template.
