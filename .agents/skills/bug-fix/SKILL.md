---
name: bug-fix
description: "Stages 1-3 (Intent, Plan, Build) for defects. Reproduce a reported bug, capture it as an intent, classify the fix as restorative or contract-changing, then fix it test-first with a regression test that fails for the reported reason."
---

# Bug Fix Skill

Use this skill when a reported defect arrives so bugs follow a reproduce → regression test → minimal fix path without inventing a feature spec when the expected contract already exists.

## Process
1. **Reproduce** read-only. Record the exact command, input, observed output, and expected output with its source (a spec section, a test, docs, or obvious correctness).
2. **Intent**: run `intent-capture` (`make new-intent TITLE="Fix <symptom>"`). The Problem Statement holds the reproduction. Regenerate `docs/INDEX.md` with `python3 scripts/generate_docs_index.py`, and ask the human to accept the intent.
3. **Classify**. *Restorative*: the expected behavior is already defined by an approved spec, an existing test, or the docs, and the fix changes no public interface, schema, config key, or default. *Contract-changing*: anything else; go to `spec-architect`.
4. **Plan**: run `plan-author`. A restorative fix uses `parent: none` and cites the violated source in `## 1. Scope & Strategy`. The plan shares the intent's slug. Group 1 Step 1 is the regression test.
5. **Build** with `tdd`: the regression test must fail for the reported reason before any fix. Name it after the behavior, and cite the intent path in a comment or docstring.
6. **Verify** with `verifier-loop`, then `pr-review`.
7. **Lessons**: when the root cause is a recurring class, append an entry to `docs/references/lessons.md` (AGENTS.md rule 7).

## Do NOT use when
- The change adds behavior or alters a specified contract (→ `intent-capture` then `spec-architect`).
- The defect cannot be reproduced (→ record it under the intent's Open Questions and stop).
- A `bands.yaml` breach without a known defect (→ `intent-capture` with the incident template, then return here).

## Output checklist
- [ ] Reproduction command plus observed vs expected recorded in the intent.
- [ ] Intent accepted.
- [ ] Classification (restorative or contract-changing) recorded.
- [ ] Plan approved (`parent: none` only if restorative).
- [ ] First step is a regression test that fails for the reported reason.
- [ ] Minimal fix.
- [ ] `make verify` exit 0.
- [ ] Lesson appended to `docs/references/lessons.md` when the root cause is a recurring class.

## Boundaries
- Never edit code before the plan is approved.
- Never weaken an existing test to reproduce or fix.
