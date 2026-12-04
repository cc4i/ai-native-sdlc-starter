# DeepSeek Harness Notes (DSH.md)

Read `AGENTS.md` first. It is the single rulebook for this repository: SDLC rules, the SDLC Trigger Matrix, the Tool Support Matrix, and the Companion Plugin Overlay. In short: approved plan before code, TDD, `make verify` before done, feature branch only, no shortcuts. This file adds only what is specific to DSH.

## DSH specifics

- **Skills**: DSH scans `.agents/skills/`. Invoke a skill with the native `skill` tool, for example `{"name": "spec-architect"}`. The stage each skill belongs to is listed in the `AGENTS.md` SDLC Trigger Matrix.
- **Subagents**: delegate with `subagent` / `subagent_fork`, passing the body of the matching `.agents/agents/` file (`product-owner.md`, `architect.md`, `engineer.md`, `verifier.md`) as the role prompt.
- **Workflows**: use `workflow` scripts for parallel reviews, for example three `verifier` passes on a spec focused on security, performance, and architecture.
- **Progress**: track execution groups with `todo_write`; use `create_goal` / `update_goal` for multi-round goals.
- **Environment isolation**: keep tool runs and caches inside the workspace (`UV_CACHE_DIR="${ROOT_DIR}/.uv_cache"`); never touch `~/.cache`.
- **Safety guard**: DSH has no agent-side hook here, so nothing blocks an edit as it happens. The git pre-commit hook (`.githooks/pre-commit`) refuses commits on `main`/`master`, requires an active plan and zero draft specs when staged files touch `code_prefixes` paths, and runs `make verify`. The pre-push hook runs `make eval`. `--no-verify` skips both, so the rules forbid it; CI re-checks the artifact chain, evals, and review on every PR.
