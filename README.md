# AI-Native SDLC Starter Template (Multi-Agent Edition)

[![CI Build](https://github.com/cc4i/ai-native-sdlc-starter/actions/workflows/ai-evals.yml/badge.svg)](https://github.com/cc4i/ai-native-sdlc-starter/actions)
[![Python 3.14+](https://img.shields.io/badge/python-3.14+-blue.svg)](https://www.python.org/downloads/)
[![Packaging: uv](https://img.shields.io/badge/packaging-uv-purple.svg)](https://github.com/astral-sh/uv)
[![CodeGraph Integrated](https://img.shields.io/badge/codegraph-integrated-orange.svg)](https://github.com/colbymchenry/codegraph)
[![Agents: Multi-Agent](https://img.shields.io/badge/agents-DSH%20%7C%20Claude%20Code%20%7C%20Antigravity%20%7C%20Codex%20%7C%20Cursor%20%7C%20Copilot-blueviolet.svg)](#-universal-multi-agent-support)
[![SDLC: AI-Native](https://img.shields.io/badge/SDLC-AI--Native-brightgreen.svg)](#-the-6-stages-at-a-glance)

> An enterprise-grade, stage-by-stage starter template for the **AI-Native Software Development Life Cycle (SDLC)**, adapted from Anthropic's AI-Native SDLC Playbook with first-class support for **DeepSeek Harness (DSH)**, **Anthropic Claude Code**, **Google Antigravity**, **OpenAI Codex**, **Cursor**, and **GitHub Copilot**.

👉 **New to this repo? Start with the [Team & Developer Onboarding Guide](ONBOARDING.md).**

---

## 🚀 Overview

In the AI-native era, **writing code is no longer the bottleneck**. When coding speeds accelerate by 10x–100x, traditional handoffs (PRD committee reviews, estimation meetings, manual ticket routing, synchronous code review queues) become the primary constraints.

The **AI-Native SDLC** transforms software engineering from a slow, linear waterfall/scrum process into a **fast, continuous, artifact-driven loop**. 

Every stage produces a version-controlled, human-readable, and machine-actionable Markdown artifact that triggers the next stage. Human judgment is concentrated at strategic **review and governance gates**, while AI handles synthesis, planning, implementation, verification, and diagnosis.

```
                   ┌──────────────────────────────────────────────────────────┐
                   │                                                          │
                   ▼                                                          │
        ┌─────────────────────┐                                               │
        │   1. INTENT         │                                               │
        │ Capture intent      │ ───► Human accepts intent                     │
        └──────────┬──────────┘                                               │
                   │                                                          │
                   ▼                                                          │
        ┌─────────────────────┐                                               │
        │   2a. SPEC          │                                               │
        │ Draft design spec   │ ───► adversarial-review (spec pass)           │
        │                     │ ───► Human approves spec                      │
        └──────────┬──────────┘                                               │
                   │                                                          │
                   ▼                                                          │
        ┌─────────────────────┐                                               │
        │   2b. PLAN          │                                               │
        │ Micro-stepped plan  │ ───► adversarial-review (plan pass)           │
        │                     │ ───► Human approves plan                      │
        └──────────┬──────────┘                                               │
                   │                                                          │
                   ▼                                                          │
        ┌─────────────────────┐                                               │
        │   3. BUILD          │                                               │
        │ TDD on feat/ branch │ ───► Agent guard + git pre-commit hook        │
        └──────────┬──────────┘                                               │
                   │                                                          │
                   ▼                                                          │
        ┌─────────────────────┐                                               │
        │   4. TEST           │                                               │
        │ Inner feedback loop │ ───► make verify, verifier subagent           │
        │ Continuous evals    │ ───► make eval, CI regression gates           │
        └──────────┬──────────┘                                               │
                   │                                                          │
                   ▼                                                          │
        ┌─────────────────────┐                                               │
        │   5. DEPLOY         │                                               │
        │ PR review           │ ───► pr-review skill + CI review              │
        │ Stamp plan shipped  │ ───► Human code owner merges (--merge)        │
        └──────────┬──────────┘                                               │
                   │                                                          │
                   ▼                                                          │
        ┌─────────────────────┐                                               │
        │   6. MAINTAIN       │                                               │
        │ Control bands, drift│ ───► New intent (incident or amendment)       │
        └──────────┬──────────┘                                               │
                   │                                                          │
                   └──────────────────────────────────────────────────────────┘
```

---

## 🔄 The 6 Stages at a Glance

| Stage | Traditional SDLC | AI-Native SDLC (Multi-Agent) | Primary Artifact |
| :--- | :--- | :--- | :--- |
| **1. Intent** | Requirements gathered across weeks by committee | Originator brainstorms with AI via `/intent-capture` into a structured proto-spec | [`docs/intent/YYYY-MM-DD-<slug>-intent.md`](docs/intent) |
| **2a. Spec** | Analyst specs handed off to designers and architects | Requirements and architecture in one session with the `spec-architect` and `secure-api-design` skills | [`docs/specs/YYYY-MM-DD-<slug>-design.md`](docs/specs) |
| **2b. Plan** | Estimation meetings and ticket breakdown | Zero-Decision, micro-stepped TDD plan via `/plan-author` | [`docs/plans/YYYY-MM-DD-<slug>-plan.md`](docs/plans) |
| **3. Build** | Developer starts coding blindly from tickets; tribal knowledge | TDD execution of the approved plan, one shared rulebook in `AGENTS.md` | Code + tests |
| **4. Test** | QA testing at release boundaries | Tight inner feedback loop (`make verify`), test-first bug reproduction, continuous CI evals | Test suites + [`evals/`](evals) |
| **5. Deploy** | Humans manually review every line of agent diffs | Deterministic review (`make review-pr`), optional LLM review in CI, policy in `REVIEW.md`, human release gate | [`REVIEW.md`](REVIEW.md) + [`docs/reviews/`](docs/reviews) |
| **6. Maintain** | Reactive 3 AM on-call triage and stale postmortems | Statistical control bands (`bands.yaml`) flag anomalies; an incident intent is drafted from the template; `/drift-report` finds spec drift | [`bands.yaml`](bands.yaml) + [`incident-intent.template.md`](docs/templates/incident-intent.template.md) |

---

## 🤖 Universal Multi-Agent Support

This repository works natively across all leading AI engineering assistants and terminal agents:

One rulebook (`AGENTS.md`), one skill set (`.agents/skills/`, 9 skills), and one subagent set (`.agents/agents/`: `product-owner`, `architect`, `engineer`, `verifier`) serve every tool. `python3 scripts/agent_surfaces.py check` (part of `make verify`) fails when any tool's view drifts.

| Coding Tool / Agent | Rules | Skills | Subagents | Safety Guard |
| :--- | :--- | :--- | :--- | :--- |
| **Anthropic Claude Code** | `CLAUDE.md` → `@AGENTS.md` | `.claude/skills` symlink (`/intent-capture`, `/spec-architect`, `/plan-author`, `/verifier-loop`, `/pr-review`, `/drift-report`) | `.claude/agents` symlink | `.claude/settings.json` |
| **Google Antigravity** | `AGENTS.md` | `.agents/skills/` | `.agents/agents/` bodies | `.agents/hooks.json` |
| **OpenAI Codex** | `AGENTS.md` | `.agents/skills/` | `.codex/agents/` (generated) | git hooks + CI |
| **Cursor IDE** | `AGENTS.md` | `.agents/skills/` | `.claude/agents` | git hooks + CI |
| **GitHub Copilot** | `AGENTS.md` | `.agents/skills/` | `.github/agents/` (generated) | git hooks + CI |
| **DeepSeek Harness (DSH)** | `DSH.md` → `AGENTS.md` | `.agents/skills/` (`skill` tool) | `subagent` tool | git hooks + CI |

See the **SDLC Trigger Matrix** in [`AGENTS.md`](AGENTS.md) for exactly which skill, subagent, rule, and gate fires at each stage.

All coding tools share the exact same SDLC contracts:
1. **Unbroken Chain**: accepted intent ➔ approved spec ➔ approved plan before modifying any `code_prefixes` path in `sdlc-guard.json` (`src/`, `scripts/`, and others).
2. **Strict TDD**: Write failing tests before implementation; never weaken test assertions.
3. **Single-Command Verification**: Run `make verify` before declaring any task complete.
4. **PR Review**: `make review-pr` runs deterministic secret and AST checks; add `--spec` for spec compliance and `--semantic` or `--provider` (with an API key) for an LLM review.

---

## 📚 Architecture & Documentation Links

Detailed operational guides, scalability patterns, and complete file anatomy:

- 📖 **[Developer & Team Onboarding Guide](ONBOARDING.md)**: Role-by-role practical workflows, prompt recipes, and complete repository anatomy.
- 🦖 **[Illustrative Walkthrough: Dinosaur Runner Case Study](ONBOARDING.md#4-illustrative-walkthrough-the-dinosaur-runner-case-study)**: Illustrative walkthrough (its code is not part of this repository) showing greenfield build, feature expansion, bug fixing (reproducing test first), and telemetry remediation.
- 🧠 **[Codebase Intelligence & Scalability Guide](docs/architecture/SCALING_AND_CODEGRAPH.md)**: Integrating CodeGraph (`colbymchenry/codegraph`) to eliminate context bloat on large codebases.
- 🗺️ **[Living Feature Map](docs/FEATURE-MAP.md)** & **[Generated Artifact Index](docs/INDEX.md)**: Surface-diff tracking (`scripts/check_feature_map.py`) and zero-conflict YAML initiative index (`scripts/generate_docs_index.py`).
- 🧭 **[Lessons](docs/references/lessons.md)** & **[Operational Recipes](docs/references/operational-recipes.md)**: Post-mortems, `.env.example` parity tests, concurrent test-DB `flock` locking, offline CI credentials, and **Recipe 4 (EGM Companion Workflow, active in this repo)**.
- 🧩 **[Optional Companion Plugins](docs/references/companion-plugins.md)**: Active EGM test-drive setup (`/egm:egm-brainstorm`, `/egm:egm-review`, `/egm:egm-resolve`, `/egm:egm-drift-report`), CodeGraph (set up with `codegraph init`), and Superpowers, Modern Web Guidance, and Chrome DevTools (opt-in install via `bootstrap.sh --install-plugins=<list>`).
- 🚀 **[Release Management & Governance](docs/RELEASES.md)**: Semantic versioning, verification checklists, and release automation.
- 🛡️ **[Code Review Policy (REVIEW.md)](REVIEW.md)**: PR review severity ladder (Blocker/Important/Nit) and human governance rules.

---

## 🛠️ Step-by-Step Walkthrough

### 1. Stage 1: Intent
* **Goal**: Capture what is wanted, why, and under which constraints in the originator's own words.
* **How to run**:
  1. Use `/intent-capture` (Claude Code, Cursor) or ask any agent to capture the intent; or invoke the `product-owner` subagent.
  2. Or run `make new-intent TITLE="My Feature Name"` (or `./scripts/new-intent.sh`).
  3. Brainstorm with your agent until scope, constraints, and success metrics are sharp.
  4. Save to `docs/intent/YYYY-MM-DD-<slug>-intent.md`, regenerate `docs/INDEX.md` (`python3 scripts/generate_docs_index.py`), and commit on a feature branch.
  5. Product Owner reviews and sets `status: accepted`.

### 2. Stage 2a: Spec
* **Goal**: Expand the intent into an unambiguous, testable technical spec with Gherkin acceptance criteria.
* **How to run**:
  1. Use `/spec-architect` or ask your agent: *"Read `docs/intent/YYYY-MM-DD-<slug>-intent.md` and generate `docs/specs/YYYY-MM-DD-<slug>-design.md` using our spec-architect and secure-api-design skills."* The spec starts at `status: draft`.
  2. Run the `adversarial-review` skill (or the `verifier` subagent) to catch ambiguities and untestable requirements before planning.
  3. A human promotes the spec to `status: approved`. While any spec is `draft`, plans and code edits are blocked.

### 3. Stage 2b: Plan
* **Goal**: Plan before touching code. Write micro-stepped, test-driven tasks with safety harnesses.
* **How to run**:
  1. Use `/plan-author` or invoke the `architect` subagent: *"Read `docs/specs/YYYY-MM-DD-<slug>-design.md` and create `docs/plans/YYYY-MM-DD-<slug>-plan.md`."* The plan starts at `status: draft`.
  2. Run the `adversarial-review` skill (plan pass) to ensure all codebase assumptions and file paths are valid.
  3. A human promotes the plan to `status: approved`.

### 4. Stage 3: Build
* **Goal**: Implement the approved plan test-first on a `feat/` branch.
* **How to run**:
  1. Dispatch the `engineer` subagent to implement using **Strict TDD** (Red -> Green -> Refactor).
  2. Tick checkboxes in `docs/plans/YYYY-MM-DD-<slug>-plan.md` as each step is completed, running `make verify` after each.

### 5. Stage 4: Test (Feedback Loop & Continuous Evals)
* **Goal**: Give the agent a deterministic way to verify its own work before a human reviews it.
* **How to run**:
  1. Run `make verify` (or `./scripts/verify.sh`). Runs YAML docs-chain checks (`scripts/check_docs_chain.py`), index freshness (`scripts/generate_docs_index.py`), directive drift checks (`scripts/check_agents_md.py`), agent surface consistency (`scripts/agent_surfaces.py`), Python layer boundaries (`scripts/check_boundaries.py`), feature-map checks (`scripts/check_feature_map.py`), `ruff`, and the full test suite.
  2. For bug fixes: write the failing test first, commit it, then instruct the agent to make it pass without modifying the test (see `.agents/skills/tdd/SKILL.md`).
  3. Run continuous evals via `make eval` (automatically enforces SHA-256 dataset locks via `scripts/audit_eval_integrity.py` and planted-mutant grader validation via `scripts/validate_eval_graders.py` when `evals/manifest.json` is present).
  4. Optional Tier 3 live verification gate: configure `live-suites.json` from `docs/templates/live-suites.template.json` and run `scripts/verify_live_receipt.py` alongside `enable_live_receipt_gate` in `sdlc-guard.json`.

### 6. Stage 5: Deploy (PR Review & Merge Gate)
* **Goal**: AI code review on PR diffs; a human code owner makes the release decision.
* **How to run**:
  1. Run local review on the branch diff: `make review-pr` (deterministic secret and AST scan). For spec compliance run `python3 -m src.cli review-pr --base origin/main --spec docs/specs/YYYY-MM-DD-<slug>-design.md`; add `--semantic` or `--provider <gemini|claude|openai|auto>` with that provider's API key for an LLM review.
  2. Save a formal report to `docs/reviews/YYYY-MM-DD-<slug>-review.md` using `docs/templates/review.template.md`.
  3. On the `feat/` branch, set the plan to `status: shipped` with `shipped: <sha>` (the implementation commit) and commit. Commits on `main` are blocked, so this happens before the merge.
  4. Open a Pull Request (`gh pr create`). CI runs `ReviewAgent` (deterministic secret and AST passes, plus a Gemini semantic review when the `GEMINI_API_KEY` secret is set) and posts inline diff comments with 1-click suggestions.
  5. Code owner approves and merges with `gh pr merge --merge` (squash and rebase merges are blocked).

> [!TIP]
> **One-Time GitHub Configuration for Autonomous PR Reviews**:
> ```bash
> # 1. Set the Gemini API key used by CI semantic review (`ai-pr-review.yml` passes --use-gemini):
> gh secret set GEMINI_API_KEY --body "YOUR_GEMINI_API_KEY"
>
> # 2. Ensure GitHub Actions has write access to PRs:
> gh api --method PUT /repos/:owner/:repo/actions/permissions/workflow \
>   -f default_workflow_permissions=write -F can_approve_pull_request_reviews=true
>
> # 3. Enforce AI Review & Artifact Integrity status checks before merging:
> gh api --method PUT /repos/:owner/:repo/branches/main/protection \
>   --input - << 'EOF'
> {"required_status_checks":{"strict":false,"contexts":["Autonomous AI Code Review & Policy Gate","Verify Unbroken Artifact Chain & Quality Gates"]},"enforce_admins":false,"required_pull_request_reviews":null,"restrictions":null}
> EOF
> ```

### 7. Stage 6: Maintain (Closing the Loop)
* **Goal**: Turn metric breaches and spec drift into new intent artifacts.
* **How to run**:
  1. `bands.yaml` defines statistical control bands ($\sigma$ deviations from a baseline).
  2. Run `python3 scripts/check-control-bands.py` (or `make check-bands` in bootstrapped projects). It evaluates a sample metric against the bands and prints the tier, z-score, and recommended action; it writes no files. Wire your own metric source into it for real monitoring.
  3. For a breach worth fixing, draft an incident intent by hand with `docs/templates/incident-intent.template.md` (save as `docs/intent/YYYY-MM-DD-incident-<slug>-intent.md`).
  4. The on-call engineer triages it into Stage 2a (Spec) or dismisses it. Run `/drift-report` after merges or refactors to find spec-to-code drift.

---

## ⚡ Quick Start for New Projects

### Option A: Zero-Clone One-Liner Bootstrap (Fastest)
You do **not** even need to clone this repository. You can bootstrap any new or existing directory directly using the standalone bootstrap script (installs Tiers 1–2 by default; add `--with-live-gate` and/or `--with-eval-integrity` for Tier 3 addons):

```bash
# 1. Default Tiers 1-2 scaffold (hooks, YAML chain, feature map, boundaries, ratchets, recipes):
curl -fsSL https://raw.githubusercontent.com/cc4i/ai-native-sdlc-starter/main/bootstrap.sh | bash -s -- /path/to/my-new-project --name="My Awesome Service" --stack=python

# 1b. With opt-in Tier 3 addons (cryptographic live receipt gate + eval SHA-256/grader validation):
curl -fsSL https://raw.githubusercontent.com/cc4i/ai-native-sdlc-starter/main/bootstrap.sh | bash -s -- /path/to/my-new-project --name="My AI Service" --stack=python --with-live-gate --with-eval-integrity

# 2. Enter your new project:
cd /path/to/my-new-project

# 3. Verify baseline health:
make verify && make eval
```

**Setup wizard**: in a terminal, `bootstrap.sh` (and `make update-sdlc` inside a bootstrapped project) first shows every option in a numbered table with its default and source (`default`, `detected`, `flag`). Press **Enter** to accept all, type a **row number** to change just that setting, **`c`** to walk every setting, or **`n`** to abort without writing anything. It then prints the equivalent one-line command with `--yes`. Runs with `--yes`/`-y`, `CI` set, or no terminal skip the prompts and use the defaults.

```bash
# Accept defaults without prompts and install companion plugins for agent CLIs found on PATH:
curl -fsSL https://raw.githubusercontent.com/cc4i/ai-native-sdlc-starter/main/bootstrap.sh | bash -s -- /path/to/my-web-app --stack=typescript --tools=codex,copilot --install-plugins=superpowers,modern-web-guidance,chrome-devtools --yes
```

### Option B: Cloning this Template
```bash
git clone https://github.com/cc4i/ai-native-sdlc-starter.git my-new-project
cd my-new-project
make init && make verify && make eval
```
