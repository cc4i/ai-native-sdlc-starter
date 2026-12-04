---
name: pr-review
description: "Stage 5 (Deploy). Review the branch diff (make review-pr when defined, an adversarial diff pass, and the verifier subagent), report the verdict and findings by severity per REVIEW.md, stamp the plan shipped on the branch, and open and merge the PR. Replaces the former review-pr command."
---

# PR Review Skill

Use this skill when a branch is ready for a pull request. Invoke it as `/pr-review` in Claude Code or Cursor.

## 🎯 Process
1. **Preconditions**: `make verify` and `make eval` pass, and the plan's checkboxes are complete.
2. **Run the automated review** when the Makefile defines `review-pr` (this starter does; generated projects do not, so skip to step 3):
   - `make review-pr` runs `python3 -m src.cli review-pr --base origin/main`: secret and credential scanning plus AST security and anti-pattern analysis (`eval`, `exec`, shell injection). It is deterministic and needs no API key.
   - Add `--spec <spec path>` to check Gherkin acceptance criteria from the spec.
   - Add `--semantic` or `--provider <gemini|claude|openai|auto>` (with that provider's API key set) for an LLM review.
   - In the starter repository, CI `ci.yml` (`ai-review` job) runs the review with `--use-gemini` when the `GEMINI_API_KEY` secret is set; generated projects have no CI AI-review job.
3. **Diff review**: run the `adversarial-review` skill (diff pass) or the `verifier` subagent for an independent read.
4. **Report**: verdict (`PASS`, `CHANGES_REQUESTED`, `BLOCKED`) and findings by severity (`Blocker`, `Important`, `Nit`) per `REVIEW.md`. Save formal reports with `docs/templates/review.template.md` under `docs/reviews/`.
5. **Ship**: on the `feat/` branch, tick the plan's Ship box and, in the same edit, set `status: shipped` with `shipped: <sha>` (the implementation commit), regenerate `docs/INDEX.md`, and commit. Commits on `main` are blocked, so this stamp must land before the merge. Open the PR, then merge only with `gh pr merge --merge`; the guard blocks `--squash`, `--rebase`, `-s`, and `-r` so plan `shipped:` SHAs stay reachable on `main`.

## Do NOT use when
- `make verify` or `make eval` fails, or Build boxes are open (→ `verifier-loop` / `tdd`).
- On `main`.
- Post-merge drift (→ `drift-report`).

## Output checklist
- [ ] Verdict plus findings by `Blocker` / `Important` / `Nit`.
- [ ] Formal report saved under `docs/reviews/` when requested.
- [ ] Ship box ticked and `status: shipped` + `shipped: <sha>` set in one edit on the `feat/` branch.
- [ ] `docs/INDEX.md` regenerated.
- [ ] Merged only with `gh pr merge --merge`.

## Boundaries
- Never push to `main`, use `--no-verify`, or merge with `--squash`/`--rebase` (or `-s`/`-r`).
