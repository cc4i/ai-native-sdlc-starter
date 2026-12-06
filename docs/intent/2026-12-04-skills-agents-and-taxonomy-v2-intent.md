---
slug: skills-agents-and-taxonomy-v2
kind: intent
status: accepted
---

# Intent: Phase 3 Skills, Agents, Severity Taxonomy & Guard v2

**Author**: Maintainer (Phase 3 kickoff, stacked locally on Phase 2) / Architect Agent (formalized)  
**Date**: 2026-12-04  
**Target Milestone**: Phase 3 of the 6-Phase SDLC Hardening Roadmap (stacked on `feat/bootstrap-packer-and-fast-ci` at `acfd5f3`)

---

## 1. Problem Statement

- **Current State** (measured on `acfd5f3`):
  1. **Two severity vocabularies**: `REVIEW.md`, `docs/templates/review.template.md`, the `adversarial-review` and `pr-review` skills, and the `verifier` subagent use `Blocker / Important / Nit`. The review engine prints a shifted vocabulary: `src/tools/github_publisher.py` and `src/agent/review_agent.py` label `Severity.BLOCKER` as "Important" and `Severity.IMPORTANT` as "Consider" (tally `Important: n, Consider: n, Nit: n`). The semantic prompts in `src/agent/semantic_reviewer.py` and `src/agent/gemini_reviewer.py` ask the model for `Important | Consider | Nit` and map the model's "Important" to `BLOCKER`. The CLI flag is `--strict-semantic-consider`. The eval graders contain no severity labels.
  2. **Conflicting `status: shipped` ownership**: `.agents/agents/engineer.md` (step 5) tells the Stage 3 engineer to stamp `status: shipped`, and `.agents/skills/pr-review/SKILL.md` (step 5) tells Stage 5 to do the same. `scripts/check_docs_chain.py` fails any non-shipped plan whose boxes are all ticked, so an engineer who ticks the last box without stamping breaks `make verify`.
  3. **Hardcoded paths in shipped skills**: `intent-capture/SKILL.md` names `bands.yaml`, which bootstrapped tidy layouts place at `.sdlc/bands.yaml`. `drift-report/SKILL.md` hardcodes `src/` and `scripts/` instead of the configured `code_prefixes`.
  4. **No skill guardrails**: none of the 9 skills states when it must not be used or what a finished output contains, so agents over-trigger skills (for example `tdd` as the entry point for a bug report) and stop early.
  5. **Thin security skill**: `secure-api-design/SKILL.md` is 151 words with 4 rules and no checklist.
  6. **No bug-fix path**: there is no skill for reproduce → regression test → fix. `tdd` claims "or fixing bugs", and the Trigger Matrix has no bug route.
  7. **Inert Stop hook**: `.agents/hooks.json` wires a `Stop` hook to `scripts/agent_guard.py`, but `evaluate_stop()` always returns `allow`. Claude Code has no Stop hook at all.
  8. **Weak surface checker**: `scripts/agent_surfaces.py check` (rules 1–8) does not check markdown links, skill/subagent cross-references, word budgets, or required sections. `sync` fails on Windows checkouts where symlinks are unavailable.
  9. **Four divergent front-matter parsers**: `agent_guard.py`, `check_docs_chain.py`, and `generate_docs_index.py` only accept `---\n` (LF) and keep quotes. A CRLF draft spec is invisible to the guard, so code edits are not blocked. `status: "draft"` is not treated as draft. `agent_surfaces.py` uses a fourth, different parser.
  10. **Approval rule out of date**: the maintainer decided (19:00) that agents may promote a spec or plan after an explicit human approval instruction in chat. `AGENTS.md` rule 2 still says "Only a human promotes them", and promotions leave no audit record of who approved and when.
  11. **Guard false positive and bypasses**: an inline `python3 - <<'PY'` that calls `str.replace(...)` with the literal `"."` is denied as a write to `.`. Shell code fed through stdin, a heredoc, or a pipe (`bash <<EOF`, `cat <<EOF | sh`, `echo … | bash`, `bash -s`) and the `sudo`, `timeout`, `exec`, `xargs`, and `find -exec` / `-delete` wrappers all bypass the self-promotion and `code_prefixes` guards (Phase 1 verifier board #31; reproduced on `acfd5f3` in a temp repository).
- **User Pain / Friction**: Reviewers see different severity names in the reports, the rulebook, and PR comments. Engineers hit a `make verify` failure they were told to cause. Bootstrapped projects get skills that point at paths that do not exist. Agents misuse skills and end turns with broken docs gates. Windows contributors cannot run `sync`. The guard both blocks legitimate commands and lets simple wrappers through.
- **Impact & Urgency**: High (P1). Items 9 and 11 are guard bypasses. Item 10 is a maintainer decision that the rulebook contradicts today.

---

## 2. Proposed Outcome

- One severity vocabulary, `Blocker / Important / Nit`, in every document, prompt, report, PR comment, and CLI flag. `Consider` survives only as an input alias.
- `status: shipped` is stamped only by Stage 5 `pr-review`. The Build stage never trips the "all ticked but not shipped" gate.
- Shipped skills name the configured paths in both bootstrap layouts.
- Every skill has a `Do NOT use when` section and an output checklist, enforced by `agent_surfaces.py check`.
- A deeper `secure-api-design` skill with a checklist mapped to the OWASP API Security Top 10 (2023).
- A native `bug-fix` skill wired into the Trigger Matrix.
- A Stop gate that keeps an agent working when fast deterministic gates fail on its uncommitted changes, in both Antigravity and Claude Code, with no infinite loops.
- `agent_surfaces.py check` validates links, cross-references, word budgets, and required sections. `sync` falls back to copies where symlinks are unavailable.
- One CRLF-safe, BOM-safe, quote-aware front-matter parser, kept byte-identical in all four scripts.
- Rule 2 allows agent promotion on explicit human instruction, and each promotion carries an `approved_by` / `approved_on` stamp that `check_docs_chain.py` validates.
- The `str.replace` false positive is gone, and the listed shell bypass forms are denied wherever the equivalent direct command is denied.

---

## 3. Affected Users & Systems

- **Target Personas / Users**: starter maintainers, coding agents (Claude Code, Antigravity, Codex, Cursor, Copilot, DSH), PR reviewers, downstream teams that bootstrap or update from this starter, and Windows contributors.
- **Affected Systems / Services**: `REVIEW.md`, `AGENTS.md`, `.agents/skills/**`, `.agents/agents/**`, generated adapters, `docs/templates/**`, `src/` review engine and CLI, `scripts/agent_guard.py`, `scripts/check_docs_chain.py`, `scripts/generate_docs_index.py`, `scripts/agent_surfaces.py`, `sdlc-guard.json`, `.claude/settings.json`, the bootstrap packer inputs (`scripts/bootstrap/**`) and the generated `bootstrap.sh`.
- **Third-Party Dependencies**: none new. The Stop contract follows the Antigravity `Stop` hook (`decision: continue`) and the Claude Code `Stop` hook (exit 2 + stderr).

---

## 4. Constraints & Boundaries

- **Security & Privacy**: the guard stays fail-open on internal errors and malformed payloads. New denials must not leak file contents. The Stop gate never runs network commands.
- **Performance**: the Stop gate finishes within the 10 s hook timeout (8 s internal budget, 2 s per gate). Guard PreToolUse latency stays within its 15 s timeout.
- **Backward Compatibility**: shipped scripts keep running on `python3` ≥ 3.9 and stay stdlib-only. Existing downstream repositories that update without new `sdlc-guard.json` keys keep passing (`require_approval_stamp` defaults to off when absent). `--strict-semantic-consider` keeps working as a deprecated alias. Historical intents, specs, and plans are not rewritten.
- **Out of Scope**:
  - Eval grader changes (the premise is false: the graders hold no severity labels).
  - A complete shell interpreter. Code from unanalyzable stdin sources (files, `curl`, other programs) stays as unanalyzed as `bash script.sh` already is.
  - A `check_docs_chain.py` rule that enforces the plan's Ship box.
  - New wizard rows, new stacks, Claude Code `SubagentStop`, signing, `ruff format --check` in `make verify`, and Phases 4–6.

---

## 5. Open Questions & Assumptions

1. **Assumption**: the maintainer's 19:00 decision covers specs and plans. Intents keep their existing rule (accepted by a human), and agents may record acceptance only on explicit instruction.
2. **Assumption**: downstream repositories keep `block_self_promotion: true` by default. The maintainer opts this repository out, as `sdlc-guard.json` already does.
3. **Assumption**: Phases 1–3 stay stacked locally and are not pushed. The Phase 3 PR opens after the Phase 1 and Phase 2 PRs merge with `--merge`.

---

## 6. Approval & Handover

- **Product Owner Review**: [x] Accepted by Maintainer on 2026-12-04 (Phase 3 kickoff instruction)
- **Ready for Stage 2a (Spec)**: `docs/specs/2026-12-04-skills-agents-and-taxonomy-v2-design.md`
