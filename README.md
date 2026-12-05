# AI-Native SDLC Starter

[![CI Build](https://github.com/cc4i/ai-native-sdlc-starter/actions/workflows/ci.yml/badge.svg)](https://github.com/cc4i/ai-native-sdlc-starter/actions)
[![Python 3.14+](https://img.shields.io/badge/python-3.14+-blue.svg)](https://www.python.org/downloads/)
[![Packaging: uv](https://img.shields.io/badge/packaging-uv-purple.svg)](https://github.com/astral-sh/uv)
[![Agents](https://img.shields.io/badge/agents-Claude%20Code%20%7C%20Antigravity%20%7C%20Codex%20%7C%20Cursor%20%7C%20Copilot%20%7C%20DSH-blueviolet.svg)](#works-with-your-agent)

> **Ship AI-written code you can trust.** One command adds a guarded intent → spec → plan → test-first build → review loop to any repository. It works the same in Claude Code, Antigravity, Codex, Cursor, GitHub Copilot, and DeepSeek Harness.

👉 New here? Read the [Onboarding Guide](ONBOARDING.md).

## Why

- **No code without an approved plan.** Agents are blocked from editing guarded paths until a human approves the spec and plan.
- **Test-first, one-command proof.** Every change starts with a failing test and ends with a green `make verify`.
- **Humans decide at the gates.** AI drafts, builds, and reviews; people accept intents, approve specs and plans, and merge.

## Quick Start

```bash
# Add the SDLC to a new or existing project (no clone needed)
curl -fsSL https://raw.githubusercontent.com/cc4i/ai-native-sdlc-starter/main/bootstrap.sh \
  | bash -s -- /path/to/my-project --name="My Service" --stack=python
#   stacks: python | typescript | go | rust | generic
#   optional add-ons: --with-live-gate --with-eval-integrity

cd /path/to/my-project
make doctor && make verify && make eval
make new-intent TITLE="My first feature"   # then ask your agent to run /intent-capture
```

Or clone this template: `git clone https://github.com/cc4i/ai-native-sdlc-starter.git && cd ai-native-sdlc-starter && make init && make verify`.

In a terminal, `bootstrap.sh` opens a numbered setup wizard: press **Enter** to accept the defaults or type a row number to change one setting. Add `--yes` to skip it. Re-run with `--update` to upgrade an existing project safely (backups go to `.sdlc/.backup/`).

## How It Works

```mermaid
flowchart LR
    I["1. Intent"] --> S["2a. Spec"] --> P["2b. Plan"] --> B["3. Build"] --> T["4. Test"] --> D["5. Deploy"] --> M["6. Maintain"]
    M -. "incident or drift" .-> I
    H(["Human approval"]) -.-> I & S & P & D
```

| Stage | Run | Artifact | Gate |
| :--- | :--- | :--- | :--- |
| **1. Intent** | `/intent-capture` | `docs/intent/YYYY-MM-DD-<slug>-intent.md` | Human accepts |
| **2a. Spec** | `/spec-architect` | `docs/specs/YYYY-MM-DD-<slug>-design.md` | Adversarial review, then human approves |
| **2b. Plan** | `/plan-author` | `docs/plans/YYYY-MM-DD-<slug>-plan.md` | Adversarial review, then human approves |
| **3. Build** | `engineer` subagent + `tdd` | Code and tests on a `feat/` branch | Agent guard + git pre-commit hook |
| **4. Test** | `/verifier-loop` | Green `make verify` and `make eval` | `verifier` subagent verdict |
| **5. Deploy** | `/pr-review` | `docs/reviews/YYYY-MM-DD-<slug>-review.md` | Plan stamped shipped, human merges with `--merge` |
| **6. Maintain** | `/drift-report`, `make check-bands`* | New intent (incident or amendment) | Human triage |

<sub>Slash commands run as shown in Claude Code and Cursor; other agents run the same skills when asked by name. \*`make check-bands` exists in bootstrapped projects; here run `python3 scripts/check-control-bands.py`.</sub>

## Works With Your Agent

One rulebook ([`AGENTS.md`](AGENTS.md)), one skill set (`.agents/skills/`), and four subagents (`.agents/agents/`: `product-owner`, `architect`, `engineer`, `verifier`) serve every tool.

| Tool | Rules | Skills | Subagents | Safety guard |
| :--- | :--- | :--- | :--- | :--- |
| **Claude Code** | `CLAUDE.md` → `AGENTS.md` | `.claude/skills` (symlink) | `.claude/agents` (symlink) | `.claude/settings.json` |
| **Antigravity** | `AGENTS.md` | `.agents/skills/` | `.agents/agents/` | `.agents/hooks.json` |
| **Codex** | `AGENTS.md` | `.agents/skills/` | `.codex/agents/` (generated) | git hooks + CI |
| **Cursor** | `AGENTS.md` | `.agents/skills/` | `.claude/agents` | git hooks + CI |
| **GitHub Copilot** | `AGENTS.md` | `.agents/skills/` | `.github/agents/` (generated) | git hooks + CI |
| **DeepSeek Harness** | `DSH.md` → `AGENTS.md` | `.agents/skills/` | `subagent` tool | git hooks + CI |

The **SDLC Trigger Matrix** in [`AGENTS.md`](AGENTS.md) shows exactly which skill, subagent, and gate fires at each stage.

## Built-In Guardrails

- **Agent guard** (`scripts/agent_guard.py`): blocks edits to `code_prefixes` paths in `sdlc-guard.json` without an approved plan, commits on `main`, `git add -A`, `--no-verify`, and squash or rebase merges.
- **Git hooks**: pre-commit checks the branch, the artifact chain, and runs `make verify-fast`; pre-push runs `make eval`.
- **`make verify` & `make typecheck`**: docs chain, artifact index, directive and agent-surface consistency, lint, diff-scoped `TODO` / `FIXME` gate (`scripts/check_todos.py`), `mypy` baseline ratchet (`scripts/mypy_ratchet.py`), and the full test suite.
- **Stack-native scaffolds & `make doctor`**: `--stack=<python|typescript|go|rust|generic>` generates native `Makefile`, `verify.sh`, CI workflow, `clean`, and `.editorconfig`; `make doctor` (`scripts/sdlc_doctor.py`, `` `python3` >= 3.9 ``) checks workspace health read-only (`--json`, `--strict`).
- **PR review & hygiene**: `make review-pr` (`ai-sdlc review-pr` in `src/ai_sdlc/`) scans added diff hunks across changed files for secrets (`SEC-001`–`SEC-011`), unsafe Python AST patterns (`AST-000`–`AST-008`), and diff-wide spec compliance (`--spec auto`); CI adds multi-provider semantic review (`--provider auto` across Anthropic, OpenAI, Gemini, or local Ollama when configured) and dismisses stale bot reviews. Starter hygiene metadata lives in [`LICENSE`](LICENSE), [`SECURITY.md`](SECURITY.md), `.github/CODEOWNERS`, and `.editorconfig`.
- **Evals**: `make eval` guards the templates and review engine, with a SHA-256 dataset lock when `evals/manifest.json` exists.

## Learn More

| Topic | Where |
| :--- | :--- |
| Role-by-role workflows, prompt recipes, repository anatomy | [Onboarding Guide](ONBOARDING.md) |
| Stage-by-stage skills, subagents, and gates | [Trigger Matrix in AGENTS.md](AGENTS.md#sdlc-trigger-matrix) |
| End-to-end example (illustrative) | [Dinosaur Runner walkthrough](ONBOARDING.md#4-illustrative-walkthrough-the-dinosaur-runner-case-study) |
| GitHub secrets and branch protection for CI review | [Admin setup](ONBOARDING.md#34-reviewers--qa-gatekeepers) |
| Optional plugins: EGM review loop (`/egm:egm-brainstorm`, `/egm:egm-review`, `/egm:egm-resolve`), Superpowers, Modern Web Guidance, Chrome DevTools | [Companion plugins](docs/references/companion-plugins.md) · [Recipe 4](docs/references/operational-recipes.md) |
| Large codebases with CodeGraph | [Scaling guide](docs/architecture/SCALING_AND_CODEGRAPH.md) |
| Feature surface and artifact index | [Feature Map](docs/FEATURE-MAP.md) · [Index](docs/INDEX.md) |
| Hardening recipes and post-mortems | [Operational recipes](docs/references/operational-recipes.md) · [Lessons](docs/references/lessons.md) |
| Review severities and sign-off | [REVIEW.md](REVIEW.md) |
| Versioning and releases | [RELEASES.md](docs/RELEASES.md) |
