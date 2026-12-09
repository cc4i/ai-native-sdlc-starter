# Universal Agent Directives (AGENTS.md)

This is the single rulebook for every coding agent in this repository: Google Antigravity, OpenAI Codex, Cursor, and GitHub Copilot read it natively; Anthropic Claude Code reads it through the `@AGENTS.md` import in `CLAUDE.md`; DeepSeek Harness (DSH) reads it through `DSH.md`. Edit rules here only.

---

## 🎯 Non-Negotiable SDLC Rules

1. **Artifact Chain Before Code**: never write non-trivial code without an approved plan in `docs/plans/`, which traces to an approved spec in `docs/specs/` and an accepted intent in `docs/intent/`. Enforcement covers paths listed in `code_prefixes` of `sdlc-guard.json`: the agent-side guard (Claude Code, Antigravity) blocks edits to them, and the git pre-commit hook and CI block commits to them, unless an `approved` or `in-progress` plan exists and no spec is `draft`. A restorative bug fix (`bug-fix` skill) may use a plan with `parent: none` when it restores behavior an approved spec, test, or doc already defines; the plan still shares the slug of an accepted intent.
2. **Hard Confirm Gates**: new specs and plans start at `status: draft`, and only a human decides approval. An agent may set `status: approved` (or `status: accepted` for an intent) after a clear affirmative reply from the human in the conversation (such as "yes", "y", "ok", "looks good", "lgtm", "go ahead", "proceed", "sure", or "approve"). Silence, questions, or non-affirmative feedback are not approval. Flip only the `status` field; `approved_by` / `approved_on` stamp wording is not required unless `require_approval_stamp: true` is enabled in `sdlc-guard.json`. While any spec is `draft`, plans and code edits are blocked. With `block_self_promotion: true` in `sdlc-guard.json`, the guard denies agent promotions and the human edits `status` manually.
3. **Strict Test-Driven Development (TDD)**: new features go failing test → minimum code → refactor → green. Bug fixes start with a reproducing test that fails. **Never gut, skip, or weaken a failing test**; fix the code.
4. **Single-Command Verification**: run `make verify` before reporting any task complete. Zero failures and zero lint warnings.
5. **Branch-First Development**: branch off `main` (`git checkout -b feat/<slug>`) before editing. Never commit or push to `main`. Stage explicit paths (`git add -- <paths>`); never `git add -A`, `git commit -a`, or `--no-verify`. Merge PRs with `gh pr merge --merge` only.
6. **Zero Anti-Shortcuts**: no `TODO: implement later`, placeholder functions, or fake mocks in production paths.
7. **Knowledge Routing**: always-hold checks live in `scripts/agent_guard.py`; recurring judgment lives in skills under `.agents/skills/`; post-mortems live in `docs/references/lessons.md`.

---

## 🛠️ Essential Commands

| Command | Contract |
| :--- | :--- |
| `make verify` | Docs chain, index, directive, agent-surface, boundary, and feature-map checks, lint, `mypy` ratchet, diff `TODO`/`FIXME` gate, and full test suite. Must exit 0. |
| `make verify-fast` | Step 1–2 gates, `build_bootstrap.py --check`, staged `TODO`/`FIXME` gate, and parallel test suite without bootstrap E2E tests; used by pre-commit. |
| `make build-bootstrap` | Regenerate `bootstrap.sh` from `scripts/bootstrap/` and packed sources (`python3 scripts/build_bootstrap.py build`). |
| `make test` | Unit and integration tests. |
| `make lint` / `make format` | Lint (`ruff`) and auto-format. |
| `make typecheck` | Run `mypy src scripts` against `mypy-baseline.json` via `scripts/mypy_ratchet.py`. |
| `make doctor` | Run read-only workspace health diagnostics (`scripts/sdlc_doctor.py`; supports `ARGS='--json --strict'`, `python3` >= 3.9). |
| `make clean` | Remove temporary build, test, lint, and type caches while preserving `.venv`. |
| `make eval` | AI regression evals with integrity lock, behavioral fixtures, and gitignored `evals/last-results.json`. |
| `make check-bands` | Evaluate Stage 6 statistical control bands against `bands.yaml` (`scripts/check-control-bands.py`, `--input`, `--draft-incident`). |
| `make drift` | Deterministic Stage 6 spec-vs-code drift audit (`ai-sdlc drift --json --strict`), honoring `boundaries.json`. |
| `make new-intent TITLE="..."` | Scaffold a dated intent from the template. |
| `make review-pr` | Deterministic secret and AST scan of the branch diff. `ai-sdlc review-pr --spec <spec>` (`python3 -m ai_sdlc.cli`) adds spec compliance; `--semantic` or `--provider` (with an API key) adds an LLM review. |
| `python3 scripts/agent_surfaces.py check` | Fails when skills, subagents, hooks, adapters, or this matrix drift. |

---

## SDLC Trigger Matrix

| Stage | Enters when | Skills fired | Subagent | Always-on rules | Deterministic gates | Exit / human gate |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Intent** | New feature, bug, or `bands.yaml` incident | `intent-capture`; `bug-fix` for a reproducible defect | `product-owner` | Artifact chain before code | — | Human accepts in chat ("yes", "ok", "looks good", etc.); agent sets `status: accepted` |
| **2a. Spec** | Intent accepted | `spec-architect`; `secure-api-design` if API/auth/data/secrets; `adversarial-review` (spec pass) | `architect` authors; `verifier` reviews | New spec starts `status: draft` | Guard: new spec must be `draft`; any draft spec blocks plans and code edits; `check_docs_chain.py` enforces chain (and stamps if `require_approval_stamp: true`) | Human approves in chat ("yes", "ok", "looks good", etc.); agent flips `status: approved` (human edits when `block_self_promotion: true`) |
| **2b. Plan** | Spec approved | `plan-author`; `adversarial-review` (plan pass) | `architect` authors; `verifier` reviews | Zero-Decision plan | Guard: a plan whose `parent` is not `none` needs that spec `approved`; new plan starts `draft`; restorative bug fix: `parent: none`; `check_docs_chain.py` enforces chain (and stamps if `require_approval_stamp: true`) | Human approves in chat ("yes", "ok", "looks good", etc.); agent flips `status: approved` (human edits when `block_self_promotion: true`) |
| **3. Build** | Plan approved | `tdd`; `verifier-loop` after each increment; `secure-api-design` if touching API/auth | `engineer` | TDD, branch-first, no shortcuts, no secrets | Guard: no edits to `code_prefixes` paths without an approved/in-progress plan and zero draft specs; no commits or pushes on `main`; no `git add -A`, `commit -a`, `--no-verify`. Git pre-commit: active plan + zero draft specs for staged code paths, then `make verify-fast` | Build checkboxes complete (the Ship box stays open), tests green |
| **4. Test** | Every increment; before claiming done | `verifier-loop` | `verifier` (fresh context) | `make verify` exits 0 | Git pre-commit: `make verify-fast`; git pre-push: `make eval`; CI `ci.yml` | `verifier` verdict `pass` |
| **5. Deploy** | Branch ready for PR | `pr-review`; `adversarial-review` (diff pass) | `verifier` | `REVIEW.md` severities | CI `ci.yml` (`ai-review`, `docs`, `verify`); guard blocks `gh pr merge --squash/--rebase/-s/-r` | `pr-review` ticks the Ship box and stamps `status: shipped` + `shipped: <sha>` on the branch, then PR merged with `--merge` |
| **6. Maintain** | Post-merge, refactor, metric anomaly, brownfield adoption | `drift-report`; `intent-capture` (incident); `adopt-sdlc` (brownfield onboarding) | `verifier`; `product-owner` (incident intent) | — | CI evals; `make check-bands` (`python3 scripts/check-control-bands.py`); `make drift` (`ai-sdlc drift`) | Spec amendment or new intent |

---

## Tool Support Matrix

| Surface | Claude Code | Antigravity | Codex | Cursor | GitHub Copilot | DSH |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Rules | `CLAUDE.md` imports this file | this file | this file | this file | this file | `DSH.md` points here |
| Skills | `.claude/skills` (symlink) | `.agents/skills/` | `.agents/skills/` | `.agents/skills/` | `.agents/skills/` | `.agents/skills/` |
| Subagents | `.claude/agents` (symlink) | spawn a subagent with the body of `.agents/agents/<name>.md` | `.codex/agents/<name>.toml` (generated) | `.claude/agents` (native) | `.github/agents/<name>.agent.md` (generated) | `subagent` tool with `.agents/agents/<name>.md` |
| Agent-side guard | `.claude/settings.json` | `.agents/hooks.json` | git hooks + CI | git hooks + CI | git hooks + CI | git hooks + CI |

**Enforcement without an agent-side guard**: Codex, Cursor, GitHub Copilot, and DSH have no edit-time guard. They rely on the git pre-commit hook (branch check, active plan and zero draft specs for staged code paths, `make verify-fast`), the pre-push hook (`make eval`), and CI. `--no-verify` skips both hooks, which is why the rules forbid it.

**Where to edit**: only `AGENTS.md`, `.agents/skills/`, `.agents/agents/`, `.agents/hooks.json`, and `.claude/settings.json`. Symlinks and generated adapters are rebuilt with `python3 scripts/agent_surfaces.py sync` (add `--tools codex,copilot` to create adapters). Never hand-edit generated files. Symlinks need `git config core.symlinks true` (default on macOS and Linux).

**Slash commands**: Claude Code and Cursor run any skill as `/<skill-name>`. Former commands map to `/intent-capture` (was grill-me and new-intent), `/spec-architect`, `/plan-author`, `/verifier-loop` (was verify), `/pr-review` (was review-pr), and `/drift-report`. Other agents trigger skills from their descriptions or when asked by name.

---

## Companion Plugin Overlay

Companion plugins are optional; `make verify`, `make eval`, git hooks, and CI never require them. Install commands, verified versions, and telemetry opt-outs live in `docs/references/companion-plugins.md`. **This file and the repository skills take precedence over plugin defaults** for artifact locations, templates, and gates.

| Stage | `superpowers` | `modern-web-guidance` | `chrome-devtools` | `egm` |
| :--- | :--- | :--- | :--- | :--- |
| 1. Intent | `brainstorming` may run the interview; output goes to `docs/intent/` via `intent-capture` | — | — | `/egm:egm-brainstorm` |
| 2a. Spec | `brainstorming` design output goes to `docs/specs/YYYY-MM-DD-<slug>-design.md` at `status: draft`, never the plugin's default specs folder | Prefer Baseline web APIs in specs touching web UI | — | `/egm:egm-review` + `/egm:egm-resolve` |
| 2b. Plan | `writing-plans` output goes to `docs/plans/YYYY-MM-DD-<slug>-plan.md` with the repo plan template at `status: draft`, never the plugin's default plans folder | — | — | `/egm:egm-review` (plan) + `/egm:egm-resolve` |
| 3. Build | `using-git-worktrees` on a `feat/` branch; `subagent-driven-development` / `executing-plans` under `engineer`; `test-driven-development` follows `tdd`; `systematic-debugging` | Apply its guides when writing HTML, CSS, JS | Debug UI behavior, console, network | — |
| 4. Test | `verification-before-completion` plus `verifier-loop`; `make verify` stays the gate | — | Live browser checks of changed UI; performance and accessibility traces | — |
| 5. Deploy | `requesting-code-review` / `receiving-code-review` plus `pr-review`; `finishing-a-development-branch` opens a PR and merges with `--merge` | — | — | — |
| 6. Maintain | — | `npx modern-web-guidance@latest legacy-scan .` | Performance regressions (LCP) and memory leaks | `/egm:egm-drift-report` |

When a plugin skill overlaps a repository skill (`test-driven-development` vs `tdd`, `writing-plans` vs `plan-author`, `requesting-code-review` vs `pr-review`), the repository skill owns templates, file locations, and gates; the plugin skill contributes technique only.

---

## 🧠 Codebase Intelligence (CodeGraph)

If `.codegraph/` exists or the `codegraph_explore` MCP tool is available:
1. **Before editing or refactoring**: query `codegraph_explore` for callers, callees, and blast radius instead of manual grepping.
2. **Stage 2b and Stage 3**: record the affected callers and blast radius in `## 1. Scope & Strategy` of the plan.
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
