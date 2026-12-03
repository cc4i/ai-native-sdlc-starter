---
slug: unify-agent-surfaces
kind: intent
status: accepted
---

# Intent: Remove Gemini CLI Surfaces & Unify Skills, Subagents, Rules, and Hooks Across All Coding Agents

**Author**: Maintainer (request) / Architect Agent (draft)  
**Date**: 2026-12-03  
**Status**: Accepted  
**Target Milestone**: v2.2.0  

---

## 1. Problem Statement

- **Current State**:
  - Gemini CLI is retired, yet the repository and `bootstrap.sh` still treat `.gemini/` as the home of every skill (`.gemini/skills/`), every role subagent (`.gemini/agents/`), and one hook file (`.gemini/hooks.json`). `GEMINI.md` is a primary directive file.
  - Agent customization is split across 5 roots (`.agents/`, `.claude/`, `.gemini/`, `.cursor/`, `.github/`) plus 8 hand-maintained rule files (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `CODEX.md`, `DSH.md`, `.cursorrules`, `.cursor/rules/sdlc.mdc`, `.github/copilot-instructions.md`) ranging from 0.9 KB to 6.2 KB with diverging content.
  - Subagents are inconsistent: Claude Code sees 1 (`verifier`); `.gemini/agents/` holds 4 role files with no YAML front matter (not loadable as subagents by any tool); `verifier` and `auditor` duplicate one role with different wording.
  - Claude Code cannot discover any skill (no `.claude/skills/`). Workflows exist twice: as `.claude/commands/*.md` and as skills.
  - The `agent_guard.py` safety hook runs only in Claude Code. `.gemini/hooks.json` and the root `hooks.json` sit at locations no supported tool loads; Antigravity reads `.agents/hooks.json`.
  - `bootstrap.sh` / `scripts/bootstrap.sh` embed 30 surface files; 11 have drifted from the repository copies beyond placeholder substitution, and `bootstrap.sh` replaces the `.agents/skills` symlink with a physical copy (`rm -rf .agents/skills && cp -r .gemini/skills .agents/skills`).
- **User Pain / Friction**: Nobody can answer "which skill, subagent, rule, or gate fires at this SDLC stage, in this tool" from the repository. Each edit has to be repeated in up to 8 files and 2 bootstrap copies, and silently diverges when it is not.
- **Impact & Urgency**: Safety gates (direct-to-main commits, `--no-verify`, code without an approved plan) are unenforced in Antigravity sessions today. Every newly bootstrapped repository inherits the dead Gemini CLI layout.

---

## 2. Proposed Outcome

- Zero Gemini CLI surfaces remain in live files, generated projects, tests, CI, or live docs.
- One canonical home per surface type, with every supported tool reading it natively or through a symlink/generated adapter verified in `make verify`:
  - Rules: `AGENTS.md`
  - Skills: `.agents/skills/<name>/SKILL.md`
  - Subagents: `.agents/agents/<name>.md`
  - Hooks: `scripts/agent_guard.py` wired from `.claude/settings.json` and `.agents/hooks.json`
- A single, explicit **SDLC Trigger Matrix** in `AGENTS.md` stating, per stage, the entry trigger, skills, subagent, always-on rules, deterministic gates, and exit artifact.
- A deterministic consistency check fails the build when any surface drifts, a legacy path reappears, or the trigger matrix and the on-disk skill/subagent set disagree.
- `bootstrap.sh` and `update-sdlc.sh` generate and migrate to the same layout, preserving user-authored custom skills and subagents.
- Three more optional companion plugins are registered next to `egm` and `codegraph`, at their latest upstream releases, in the repository and in every bootstrapped project:
  - `superpowers` (`obra/superpowers`, verified `v7.0.2` on 2026-12-03)
  - `modern-web-guidance` (`GoogleChrome/modern-web-guidance`, verified `v1.0.3` on 2026-12-03)
  - `chrome-devtools` (`ChromeDevTools/chrome-devtools-mcp`, verified `chrome-devtools-mcp-v1.15.0` on 2026-12-03)
  Each entry lists per-harness install commands, an SDLC stage mapping, and precedence rules so the plugin's own workflows cannot bypass this repository's artifact locations and confirmation gates.
- Bootstrap and update show every option with its default in one table; pressing Enter accepts all defaults, `c` customizes, and non-interactive runs (`--yes`, `CI`, no terminal) proceed with defaults without prompting.

---

## 3. Affected Users & Systems

- **Target Personas / Users**: Maintainers of this starter; teams bootstrapping or updating repositories with `bootstrap.sh` / `update-sdlc.sh`; agents running in Claude Code, Antigravity, Codex, Cursor, GitHub Copilot, and DeepSeek Harness (DSH).
- **Affected Systems / Services**: `.agents/`, `.claude/`, `.codex/`, `.github/agents/`, root directive files, `scripts/` (guard, checks, new consistency script), `bootstrap.sh`, `scripts/bootstrap.sh`, `scripts/update-sdlc.sh`, `Makefile`, `.github/workflows/`, `evals/`, `tests/`, live docs (`README.md`, `ONBOARDING.md`, `REVIEW.md`, `docs/FEATURE-MAP.md`, `docs/references/*`, `docs/specs/README.md`, `docs/plans/README.md`, `docs/architecture/SCALING_AND_CODEGRAPH.md`).
- **Third-Party Dependencies**: None added.

---

## 4. Constraints & Boundaries

- **Security & Privacy**: `agent_guard.py` policy logic is unchanged; only its wiring locations change. No workstation paths in committed files.
- **Backward Compatibility**: `update-sdlc.sh` must back up every legacy surface it removes and carry user-authored skills/subagents into the new canonical paths.
- **Companion Plugins**: `make verify`, `make eval`, git hooks, and CI must keep passing when no companion plugin is installed. Bootstrap must not change user-level agent configuration unless the user explicitly opts in.
- **Out of Scope**:
  - Agent-side hook adapters for Codex, Cursor, Copilot, and DSH (their payload formats differ). These tools stay covered by git hooks and CI.
  - The Gemini **API** semantic reviewer (`src/agent/gemini_reviewer.py`, `GEMINI_API_KEY`). It calls the Gemini model API and is unrelated to Gemini CLI.
  - Rewriting historical intent/spec/plan records under `docs/intent/`, `docs/specs/`, `docs/plans/` that describe already-shipped work.
  - Changing guard policy, SDLC stage definitions, or templates beyond reference updates.

---

## 5. Open Questions & Assumptions

1. Assumption: Antigravity, Codex, Cursor, and Copilot load `.agents/skills/` and `AGENTS.md` natively; Claude Code loads `.claude/skills/`, `.claude/agents/`, and `CLAUDE.md` (with `@AGENTS.md` import); Cursor also loads `.claude/agents/`; Codex loads `.codex/agents/*.toml`; Copilot loads `.github/agents/*.agent.md`.
2. Assumption: Contributors check out with symlink support (`core.symlinks=true`, default on macOS/Linux).

---

## 6. Approval & Handover

- **Product Owner Review**: [x] Requested by maintainer on 2026-12-03
- **Ready for Stage 2 (Design)**: `docs/specs/2026-12-03-unify-agent-surfaces-design.md`
