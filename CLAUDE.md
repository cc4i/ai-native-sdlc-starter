@AGENTS.md

# Claude Code Notes (CLAUDE.md)

`AGENTS.md` (imported above) is the single rulebook: SDLC rules, the SDLC Trigger Matrix, the Tool Support Matrix, and the Companion Plugin Overlay. This file adds only what is specific to Claude Code. In short: approved plan before code, TDD, `make verify` before done, feature branch only, no shortcuts.

## Claude Code specifics

- **Skills**: `.claude/skills` is a symlink to `.agents/skills/`. Run any skill as `/<skill-name>`, for example `/intent-capture`, `/spec-architect`, `/plan-author`, `/verifier-loop`, `/pr-review`, `/drift-report`.
- **Subagents**: `.claude/agents` is a symlink to `.agents/agents/` (`product-owner`, `architect`, `engineer`, `verifier`). Delegate independent verification to `verifier` in a fresh context before claiming completion or opening a PR.
- **Safety guard**: `.claude/settings.json` runs `scripts/agent_guard.py` before every `Bash`, `Write`, `Edit`, and `NotebookEdit` call. A denial means an SDLC rule was violated; fix the cause, never bypass it.
- **Never edit** the symlinks or generated adapters; edit `.agents/` and run `python3 scripts/agent_surfaces.py sync`.
