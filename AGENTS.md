# Universal Agent Directives (AGENTS.md)

This is the single rulebook for every coding agent in this repository: Google Antigravity, OpenAI Codex, Cursor, and GitHub Copilot read it natively; Anthropic Claude Code reads it through the `@AGENTS.md` import in `CLAUDE.md`; DeepSeek Harness (DSH) reads it through `DSH.md`. Edit rules here only.

---

## 🎯 Non-Negotiable SDLC Rules

1. **Artifact Chain Before Code**: never write non-trivial code without an approved plan in `docs/plans/`, which traces to an approved spec in `docs/specs/` and an accepted intent in `docs/intent/`. Git hooks and CI block commits that modify code paths without the chain.
2. **Hard Confirm Gates**: new specs and plans start at `status: draft`. Only a human promotes them to `status: approved`. While any spec is `draft`, plans and code edits are blocked.
3. **Strict Test-Driven Development (TDD)**: new features go failing test → minimum code → refactor → green. Bug fixes start with a reproducing test that fails. **Never gut, skip, or weaken a failing test**; fix the code.
4. **Single-Command Verification**: run `make verify` before reporting any task complete. Zero failures and zero lint warnings.
5. **Branch-First Development**: branch off `main` (`git checkout -b feat/<slug>`) before editing. Never commit or push to `main`. Stage explicit paths (`git add -- <paths>`); never `git add -A`, `git commit -a`, or `--no-verify`. Merge PRs with `gh pr merge --merge` only.
6. **Zero Anti-Shortcuts**: no `TODO: implement later`, placeholder functions, or fake mocks in production paths.
7. **Knowledge Routing**: always-hold checks live in `scripts/agent_guard.py`; recurring judgment lives in skills under `.agents/skills/`; post-mortems live in `docs/references/lessons.md`.

---

## 🛠️ Essential Commands

| Command | Contract |
| :--- | :--- |
| `make verify` | Docs chain, index, directive, agent-surface, boundary, feature-map checks, `ruff`, full test suite. Must exit 0. |
| `make test` | Unit and integration tests. |
| `make lint` / `make format` | Lint and auto-format. |
| `make eval` | AI regression evals with integrity lock. |
| `make new-intent TITLE="..."` | Scaffold a dated intent from the template. |
| `make review-pr` | Multi-pass ReviewAgent on the branch diff. |
| `python3 scripts/agent_surfaces.py check` | Fails when skills, subagents, hooks, adapters, or this matrix drift. |

---

## SDLC Trigger Matrix

| Stage | Enters when | Skills fired | Subagent | Always-on rules | Deterministic gates | Exit / human gate |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Intent** | New feature, bug, or `bands.yaml` incident | `intent-capture` | `product-owner` | Artifact chain before code | — | Intent accepted by a human |
| **2a. Spec** | Intent accepted | `spec-architect`; `secure-api-design` if API/auth/data/secrets; `adversarial-review` (spec pass) | `architect` authors; `verifier` reviews | New spec starts `status: draft` | Guard: new spec must be `draft`; any draft spec blocks plans and code edits | Human promotes spec to `status: approved` |
| **2b. Plan** | Spec approved | `plan-author`; `adversarial-review` (plan pass) | `architect` authors; `verifier` reviews | Zero-Decision plan | Guard: plan needs an approved parent spec; starts `draft` | Human promotes plan to `status: approved` |
| **3. Build** | Plan approved | `tdd`; `secure-api-design` if touching API/auth | `engineer` | TDD, branch-first, no shortcuts, no secrets | Guard: no code edits without an approved/in-progress plan; no commits or pushes on `main`; no `git add -A`, `commit -a`, `--no-verify`. Git pre-commit: artifact chain + `make verify` | Plan checkboxes complete, tests green |
| **4. Test** | Every increment; before claiming done | `verifier-loop` | `verifier` (fresh context) | `make verify` exits 0 | Git pre-commit: `make verify`; git pre-push: `make eval`; CI `ai-evals.yml` | `verifier` verdict `pass` |
| **5. Deploy** | Branch ready for PR | `pr-review`; `adversarial-review` (diff pass) | `verifier` | `REVIEW.md` severities | CI `ai-pr-review.yml`, `artifact-integrity.yml`; guard blocks `gh pr merge --squash/--rebase` | PR merged with `--merge`; plan `status: shipped` + SHA |
| **6. Maintain** | Post-merge, refactor, metric anomaly | `drift-report`; `intent-capture` (incident) | `verifier` | — | CI evals; manual `python3 scripts/check-control-bands.py` | Spec amendment or new intent |

---

## Tool Support Matrix

| Surface | Claude Code | Antigravity | Codex | Cursor | GitHub Copilot | DSH |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Rules | `CLAUDE.md` imports this file | this file | this file | this file | this file | `DSH.md` points here |
| Skills | `.claude/skills` (symlink) | `.agents/skills/` | `.agents/skills/` | `.agents/skills/` | `.agents/skills/` | `.agents/skills/` |
| Subagents | `.claude/agents` (symlink) | spawn a subagent with the body of `.agents/agents/<name>.md` | `.codex/agents/<name>.toml` (generated) | `.claude/agents` (native) | `.github/agents/<name>.agent.md` (generated) | `subagent` tool with `.agents/agents/<name>.md` |
| Agent-side guard | `.claude/settings.json` | `.agents/hooks.json` | git hooks + CI | git hooks + CI | git hooks + CI | git hooks + CI |

**Where to edit**: only `AGENTS.md`, `.agents/skills/`, `.agents/agents/`, `.agents/hooks.json`, and `.claude/settings.json`. Symlinks and generated adapters are rebuilt with `python3 scripts/agent_surfaces.py sync` (add `--tools codex,copilot` to create adapters). Never hand-edit generated files. Symlinks need `git config core.symlinks true` (default on macOS and Linux).

**Slash commands**: Claude Code and Cursor run any skill as `/<skill-name>`. Former commands map to `/intent-capture` (was grill-me and new-intent), `/spec-architect`, `/plan-author`, `/verifier-loop` (was verify), `/pr-review` (was review-pr), and `/drift-report`. Other agents trigger skills from their descriptions or when asked by name.

---

## Companion Plugin Overlay

Companion plugins are optional; `make verify`, `make eval`, git hooks, and CI never require them. Install commands, verified versions, and telemetry opt-outs live in `docs/references/companion-plugins.md`. **This file and the repository skills take precedence over plugin defaults** for artifact locations, templates, and gates.

| Stage | `superpowers` | `modern-web-guidance` | `chrome-devtools` | `egm` |
| :--- | :--- | :--- | :--- | :--- |
| 1. Intent | `brainstorming` may run the interview; output goes to `docs/intent/` via `intent-capture` | — | — | `/egm:egm-brainstorm` |
| 2a. Spec | `brainstorming` design output goes to `docs/specs/YYYY-MM-DD-<slug>-design.md` at `status: draft`, never the plugin's default specs folder | Prefer Baseline web APIs in specs touching web UI | — | `/egm:egm-review` + `/egm:egm-resolve` |
| 2b. Plan | `writing-plans` output goes to `docs/plans/YYYY-MM-DD-<slug>-plan.md` with the repo plan template at `status: draft`, never the plugin's default plans folder | — | — | `/egm:egm-review` (plan) |
| 3. Build | `using-git-worktrees` on a `feat/` branch; `subagent-driven-development` / `executing-plans` under `engineer`; `test-driven-development` follows `tdd`; `systematic-debugging` | Apply its guides when writing HTML, CSS, JS | Debug UI behavior, console, network | — |
| 4. Test | `verification-before-completion` plus `verifier-loop`; `make verify` stays the gate | — | Live browser checks of changed UI; performance and accessibility traces | — |
| 5. Deploy | `requesting-code-review` / `receiving-code-review` plus `pr-review`; `finishing-a-development-branch` opens a PR and merges with `--merge` | — | — | — |
| 6. Maintain | — | `npx modern-web-guidance@latest legacy-scan .` | Performance regressions (LCP) and memory leaks | `/egm:egm-drift-report` |

When a plugin skill overlaps a repository skill (`test-driven-development` vs `tdd`, `writing-plans` vs `plan-author`, `requesting-code-review` vs `pr-review`), the repository skill owns templates, file locations, and gates; the plugin skill contributes technique only.

---

## 🧠 Codebase Intelligence (CodeGraph)

If `.codegraph/` exists or the `codegraph_explore` MCP tool is available:
1. **Before editing or refactoring**: query `codegraph_explore` for callers, callees, and blast radius instead of manual grepping.
2. **Stage 2 and Stage 3**: use it to fill "Affected Callers & Blast Radius" in the plan.
3. **Stage 5**: cross-check diffs for breaking signature changes.

See `docs/architecture/SCALING_AND_CODEGRAPH.md`.

---

## 📋 Artifact Locations

- `docs/intent/`: problem statement, outcome, constraints (`YYYY-MM-DD-<slug>-intent.md`).
- `docs/specs/`: requirements, Gherkin acceptance criteria, Mermaid diagrams, alternatives, risks (`YYYY-MM-DD-<slug>-design.md`).
- `docs/plans/`: File Change Map, execution groups, risks, proof (`YYYY-MM-DD-<slug>-plan.md`); milestones in `docs/plans/00-ROADMAP.md`.
- `docs/reviews/`: PR review reports. `docs/templates/`: templates for every stage.
- `docs/INDEX.md`: generated by `python3 scripts/generate_docs_index.py`; never edit by hand.
- `REVIEW.md`: review criteria, severities, human sign-off rules.

---

## 🔒 Security, Secrets & Privacy

- No hardcoded API keys, JWT secrets, passwords, or tokens; use environment variables or secret managers.
- No PII, credentials, or internal stack traces in logs.
- Validate all inputs at domain boundaries with schemas.
