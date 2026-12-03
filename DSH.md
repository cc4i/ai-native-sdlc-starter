# DeepSeek Harness Notes (DSH.md)

Read `AGENTS.md` first. It is the single rulebook for this repository: SDLC rules, the SDLC Trigger Matrix, the Tool Support Matrix, and the Companion Plugin Overlay. In short: approved plan before code, TDD, `make verify` before done, feature branch only, no shortcuts. This file adds only what is specific to DSH.

## DSH specifics

- **Skills**: DSH scans `.agents/skills/`. Invoke a skill with the native `skill` tool, for example `{"name": "spec-architect"}`. The stage each skill belongs to is listed in the `AGENTS.md` SDLC Trigger Matrix.
- **Subagents**: delegate with `subagent` / `subagent_fork`, passing the body of the matching `.agents/agents/` file (`product-owner.md`, `architect.md`, `engineer.md`, `verifier.md`) as the role prompt.
- **Workflows**: use `workflow` scripts for parallel reviews, for example three `verifier` passes on a spec focused on security, performance, and architecture.
- **Progress**: track execution groups with `todo_write`; use `create_goal` / `update_goal` for multi-round goals.
- **Environment isolation**: keep tool runs and caches inside the workspace (`UV_CACHE_DIR="${ROOT_DIR}/.uv_cache"`); never touch `~/.cache`.
- **Safety guard**: DSH has no agent-side hook here. Git hooks (`.githooks/`) and CI enforce the artifact chain, `make verify`, and branch rules at commit, push, and PR time.
