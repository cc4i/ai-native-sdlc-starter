---
slug: unify-agent-surfaces
kind: spec
status: approved
---

# Spec: Remove Gemini CLI Surfaces & Unify Skills, Subagents, Rules, and Hooks Across All Coding Agents

**Linked Intent**: [`2026-12-03-unify-agent-surfaces-intent.md`](../intent/2026-12-03-unify-agent-surfaces-intent.md)  
**Author**: Architect Agent  
**Date**: 2026-12-03  
**Status**: Approved  

---

## 1. Overview & Scope

- **Summary**: Delete every Gemini CLI surface, collapse all agent customization into one canonical `.agents/` tree plus `AGENTS.md`, expose it to each supported tool natively or through a symlink / generated adapter, publish one SDLC Trigger Matrix, and enforce consistency with a deterministic check in `make verify`. Apply the same layout to `bootstrap.sh`, `scripts/bootstrap.sh`, and `update-sdlc.sh`.
- **Target Users**: Maintainers; repositories created or updated by the bootstrapper; agents in Claude Code, Antigravity, Codex, Cursor, GitHub Copilot, DSH.
- **In Scope**: canonical layout (§3.3), skill and subagent catalog (§3.4), SDLC Trigger Matrix (§3.5), tool support matrix (§3.6), deletions (§3.7), consistency script (§3.8), bootstrap/updater generation and migration (§3.9), and every live reference to removed paths:
  - Build/verify: `scripts/check-artifacts.sh` (`REQUIRED_DIRS`), `scripts/verify.sh`, `Makefile` (`init` target), `.gitignore` (`.claude` whitelist).
  - Evals: `evals/run_evals.py` (default target `GEMINI.md` → `AGENTS.md`), `evals/manifest.json`, `evals/README.md`.
  - CI: `.github/workflows/ai-evals.yml` (path filters), `.github/workflows/artifact-integrity.yml` (path-leak scan dirs).
  - Checks: `scripts/check_agents_md.py`.
  - Tests: `tests/unit/test_multi_tool_directives.py`, `test_growth_detector.py` (CodeGraph guidance moves to `AGENTS.md`), `test_check_agents_md.py`, `test_readme_cleanliness.py`, `test_sdlc_layout_resolution.py`, `tests/integration/test_bootstrap_e2e.py`.
  - Bootstrap embeds: every surface heredoc, `.gitignore` heredoc, tool detection, README/ONBOARDING generation, user-owned file list, final summary (`bootstrap.sh` and identical `scripts/bootstrap.sh`).
  - Live docs: `README.md`, `ONBOARDING.md`, `REVIEW.md`, `docs/FEATURE-MAP.md`, `docs/references/lessons.md`, `docs/references/companion-plugins.md`, `docs/specs/README.md`, `docs/plans/README.md`, `docs/architecture/SCALING_AND_CODEGRAPH.md`.
  - Companion plugins (§3.10): register `superpowers`, `modern-web-guidance`, and `chrome-devtools` in `docs/references/companion-plugins.md`, `docs/references/operational-recipes.md`, the `AGENTS.md` companion overlay, the bootstrapped README, and the bootstrap final summary; add opt-in `--install-plugins`; add `.superpowers/` to `.gitignore`.
- **Out of Scope**: agent-side hook adapters for Codex/Cursor/Copilot/DSH; the Gemini API reviewer (`src/agent/gemini_reviewer.py`); historical `docs/intent|specs|plans` records of shipped work; guard policy changes.

---

## 2. User Stories & Acceptance Criteria (Gherkin Scenarios)

### Story 1: Zero Gemini CLI surfaces
**As a** maintainer **I want** every Gemini CLI artifact gone **so that** no tool, test, or generated repo depends on a retired harness.

#### Scenario 1.1: Repository is free of Gemini CLI surfaces
```gherkin
Given the branch is checked out
When `python3 scripts/agent_surfaces.py check` runs
Then it exits 0
And none of `.gemini/`, `GEMINI.md`, `CODEX.md`, `.cursorrules`, `.cursor/rules/sdlc.mdc`, `.github/copilot-instructions.md`, root `hooks.json`, `.claude/commands/` exist (other `.cursor/` files such as `.cursor/mcp.json` stay allowed)
And no git-tracked file outside the §3.8 rule 8 allowlist contains a legacy token (`.gemini/`, `GEMINI.md`, `CODEX.md`, `.cursorrules`, `copilot-instructions`, `.claude/commands`, `Gemini CLI`)
```

#### Scenario 1.3: Stale reference in a live doc
```gherkin
Given `README.md` still mentions `.gemini/skills/`
When `agent_surfaces.py check` runs
Then it exits non-zero citing `README.md:<line>` and the legacy token
```

#### Scenario 1.2: Legacy path reintroduced
```gherkin
Given a contributor recreates `.gemini/skills/tdd/SKILL.md`
When `make verify` runs
Then `agent_surfaces.py check` exits non-zero naming `.gemini/` as a forbidden legacy surface
```

### Story 2: One canonical source per surface, visible in every tool
**As an** agent in any supported tool **I want** the same skills, subagents, and rules **so that** behavior is identical regardless of harness.

#### Scenario 2.1: Claude Code sees canonical skills and subagents
```gherkin
Given `.agents/skills/` and `.agents/agents/` are canonical directories
When the repository is inspected
Then `.claude/skills` is a symlink resolving to `../.agents/skills`
And `.claude/agents` is a symlink resolving to `../.agents/agents`
And `CLAUDE.md` contains the import line `@AGENTS.md`
```

#### Scenario 2.2: Generated adapters match canonical subagents
```gherkin
Given canonical subagents `product-owner`, `architect`, `engineer`, `verifier` in `.agents/agents/`
When `python3 scripts/agent_surfaces.py sync` runs
Then `.codex/agents/<name>.toml` and `.github/agents/<name>.agent.md` exist for each, carrying the same name, description, and instruction body
And `agent_surfaces.py check` exits 0
```

#### Scenario 2.3: Hand-edited adapter drifts
```gherkin
Given `.github/agents/verifier.agent.md` is edited by hand
When `agent_surfaces.py check` runs
Then it exits non-zero, names the drifted file, and instructs to run `agent_surfaces.py sync`
```

#### Scenario 2.4: Malformed skill or subagent
```gherkin
Given a skill directory whose `SKILL.md` front matter `name` differs from its directory name, or a subagent file without `name`/`description` front matter
When `agent_surfaces.py check` runs
Then it exits non-zero citing the file and the missing/mismatched field
```

### Story 3: Explicit SDLC Trigger Matrix
**As a** user of any tool **I want** one table telling me what fires at each stage **so that** behavior is predictable.

#### Scenario 3.1: Matrix and disk agree
```gherkin
Given the `## SDLC Trigger Matrix` table in `AGENTS.md`
When `agent_surfaces.py check` runs
Then every skill directory in `.agents/skills/` appears in the "Skills fired" column at least once
And every subagent in `.agents/agents/` appears in the "Subagent" column at least once
And every backticked token in those two columns names an existing skill or subagent respectively
```

#### Scenario 3.2: Orphan skill
```gherkin
Given a new skill `.agents/skills/foo/` not listed in the matrix
When `agent_surfaces.py check` runs
Then it exits non-zero reporting `foo` as unmapped to any SDLC stage
```

### Story 4: Safety guard wired for both hook-capable harnesses
#### Scenario 4.1: Antigravity loads the guard
```gherkin
Given `.agents/hooks.json` defines `sdlc-safety-guard` with PreToolUse matcher covering `run_command|write_file|edit_file|write_to_file|replace_file_content|multi_replace_file_content|notebook_edit` and a Stop handler
And `.claude/settings.json` defines a PreToolUse hook for `Bash|Write|Edit|NotebookEdit`
When `agent_surfaces.py check` runs
Then both files exist, both invoke `agent_guard.py`, and it exits 0
```

### Story 5: Bootstrap and update produce the same layout
#### Scenario 5.1: Fresh bootstrap
```gherkin
Given an empty target directory
When `bootstrap.sh <target> --tools=all` runs
Then the target contains `.agents/skills/` (9 skills), `.agents/agents/` (4 subagents), `.agents/hooks.json`, `.claude/skills` and `.claude/agents` symlinks, `.claude/settings.json`, `.codex/agents/*.toml`, `.github/agents/*.agent.md`, `AGENTS.md`, `CLAUDE.md`, `DSH.md`
And it contains none of the forbidden legacy surfaces from Scenario 1.1
And `agent_surfaces.py check` passes inside the target
```

#### Scenario 5.2: Default bootstrap without optional tools
```gherkin
Given an empty target directory
When `bootstrap.sh <target>` runs with no `--tools`
Then `.codex/`, `.github/agents/`, and `DSH.md` are absent
And `agent_surfaces.py check` passes (adapters are checked only when present)
```

#### Scenario 5.3: Updating a legacy repository with a custom skill
```gherkin
Given a repository bootstrapped with the legacy layout containing `.gemini/skills/team-style/SKILL.md` (user-authored), unmodified managed `.gemini/agents/auditor.md`, and unmodified managed `GEMINI.md`
When `update-sdlc.sh` runs
Then every removed legacy surface is first copied to the updater backup directory
And `.gemini/skills/team-style/` is moved to `.agents/skills/team-style/`
And `.gemini/` and `GEMINI.md` no longer exist
And the run prints each migrated and removed path
And `--dry-run` prints the same plan without changing files
```

#### Scenario 5.4: Updating a legacy repository with a customized rule file
```gherkin
Given a legacy repository whose `GEMINI.md` differs from every managed rendering
When `update-sdlc.sh` runs without `--force`
Then `GEMINI.md` is left in place
And the run prints `MANUAL MIGRATION: merge GEMINI.md into AGENTS.md, then delete it`
And `agent_surfaces.py check` exits non-zero until it is removed
When `update-sdlc.sh --force` runs
Then `GEMINI.md` is copied to the backup directory and removed
```

### Story 6: Companion plugins `superpowers`, `modern-web-guidance`, `chrome-devtools`
**As a** team bootstrapping a repo **I want** the latest `superpowers`, `modern-web-guidance`, and Chrome DevTools plugins registered with exact install commands and precedence rules **so that** I can add them in one step without them bypassing the SDLC gates.

#### Scenario 6.1: Registry and bootstrap output list all three plugins
```gherkin
Given a fresh `bootstrap.sh <target>` run with any `--stack`
When generation completes
Then `docs/references/companion-plugins.md` contains entries `superpowers` (verified `v7.0.2`), `modern-web-guidance` (verified `v1.0.3`), and `chrome-devtools` (verified `chrome-devtools-mcp-v1.15.0`) with the §3.10 install commands per harness
And the generated README companion section and the final console summary print the same commands
And `--stack=typescript` marks `modern-web-guidance` and `chrome-devtools` as "Recommended for this stack"
```

#### Scenario 6.2: Bootstrap does not install plugins by default
```gherkin
Given `agy`, `claude`, and `codex` are on PATH
When `bootstrap.sh <target>` runs without `--install-plugins`
Then no `agy plugin`, `claude plugin`, `codex plugin`, `copilot plugin`, or `npx` command is executed
```

#### Scenario 6.3: Opt-in install for CLIs present
```gherkin
Given only `claude` is on PATH
When `bootstrap.sh <target> --install-plugins=superpowers,modern-web-guidance,chrome-devtools` runs
Then it runs exactly the three §3.10 "Run" Claude Code command chains
And it prints "skipped: agy not found", "skipped: codex not found", "skipped: copilot not found" for the other harnesses
And it prints every §3.10 "Print only" step without running it
And a failed install command prints the error and bootstrap still exits 0
```

#### Scenario 6.4: Unknown plugin name
```gherkin
When `bootstrap.sh <target> --install-plugins=foo` runs
Then it exits non-zero before writing any file, listing allowed values `egm, superpowers, modern-web-guidance, chrome-devtools, all`
```

#### Scenario 6.5: Precedence overlay present
```gherkin
Given `AGENTS.md`
When `agent_surfaces.py check` runs
Then a `## Companion Plugin Overlay` section exists naming `superpowers`, `modern-web-guidance`, `chrome-devtools`, and `egm`
And it states that superpowers design docs go to `docs/specs/` at `status: draft` and plans to `docs/plans/` at `status: draft` (never `docs/superpowers/specs/` or `docs/superpowers/plans/`)
```

### Story 7: Setup wizard with one-keystroke defaults
**As a** user running bootstrap or update **I want** every option listed with its default and the choice to accept all with Enter **so that** I see what will happen without memorizing flags.

#### Scenario 7.1: Accept all defaults
```gherkin
Given a terminal is available (`/dev/tty` readable), `CI` is unset, and no `--yes` flag is given
When `bootstrap.sh ./app` runs
Then it prints the §3.11 settings table with every option numbered, its default, and where the default came from (`default`, `detected`, `flag`)
And it asks `Proceed? [Y/n] or a number to change it (c = change all)`
When the user presses Enter
Then bootstrap runs with exactly the listed settings
And prints the equivalent non-interactive command, e.g. `bootstrap.sh ./app --stack=python --yes`
```

#### Scenario 7.2: Customize all options
```gherkin
Given the settings table is shown
When the user answers `c`
Then each option not fixed by a flag is asked once with its default in brackets
And pressing Enter keeps the default
And an invalid answer re-prompts with the allowed values
And after the last option the updated table is shown with the same prompt again
```

#### Scenario 7.2b: Change one option by number
```gherkin
Given the settings table is shown with row 4 "Companion plugins"
When the user answers `4`
Then only the "Companion plugins" questions are asked
And the updated table is shown with row 4 marked `changed` and the same prompt again
When the user answers a number outside the table or a row fixed by a flag
Then it prints the valid row numbers and asks again
```

#### Scenario 7.3: Flags pre-answer options
```gherkin
When `bootstrap.sh ./app --stack=python --tools=codex` runs in a terminal
Then the table shows `stack = python (flag)` and `tools = codex (flag)`
And the customize step does not ask for stack or tools
```

#### Scenario 7.4: Non-interactive runs never block
```gherkin
Given any of: `--yes` is passed, `CI` is set, or `/dev/tty` is unavailable (for example `curl ... | bash` without a terminal)
When bootstrap or `update-sdlc.sh` runs
Then no prompt is shown
And it prints `Non-interactive: using defaults` followed by the settings table
And it proceeds with the defaults
```

#### Scenario 7.5: Abort
```gherkin
Given the settings table is shown
When the user answers `n`
Then it prints `Aborted. No files were written.` and exits 0 without writing any file
```

#### Scenario 7.6: Update shows detected state and migration plan
```gherkin
Given a legacy repository with `.gemini/`, `CODEX.md`, and one user-modified managed skill
When `update-sdlc.sh` runs in a terminal
Then the table shows detected tools (`codex` from legacy `CODEX.md`), the conflict mode default `skip modified files`, the companion plugins default `none`, and a migration summary (`N migrate · M remove · R rewrite · K manual merge`)
And pressing Enter applies the §3.9 default actions
```

---

## 3. Architecture & Interface Contracts

### 3.1 System Architecture Diagram (Mermaid)

```mermaid
flowchart LR
    subgraph Canonical["Canonical sources (edit here only)"]
        AG["AGENTS.md - rules + SDLC Trigger Matrix"]
        SK[".agents/skills/NAME/SKILL.md"]
        SA[".agents/agents/NAME.md"]
        GUARD["scripts/agent_guard.py + sdlc-guard.json"]
    end

    subgraph Adapters["Adapters (symlink or generated, never hand-edited)"]
        CMD["CLAUDE.md - imports AGENTS.md"]
        CSK[".claude/skills symlink"]
        CSA[".claude/agents symlink"]
        CXA[".codex/agents/NAME.toml"]
        GHA[".github/agents/NAME.agent.md"]
        CSET[".claude/settings.json hook"]
        AHK[".agents/hooks.json hook"]
    end

    subgraph Tools["Coding agents"]
        CC["Claude Code"]
        AGY["Antigravity"]
        CDX["Codex"]
        CUR["Cursor"]
        COP["GitHub Copilot"]
        DSH["DeepSeek Harness"]
    end

    AG --> CMD --> CC
    SK --> CSK --> CC
    SA --> CSA --> CC
    SA -->|"agent_surfaces.py sync"| CXA --> CDX
    SA -->|"agent_surfaces.py sync"| GHA --> COP
    GUARD --> CSET --> CC
    GUARD --> AHK --> AGY
    AG --> AGY
    AG --> CDX
    AG --> CUR
    AG --> COP
    AG --> DSH
    SK --> AGY
    SK --> CDX
    SK --> CUR
    SK --> COP
    SK --> DSH
    CSA --> CUR

    CHECK["agent_surfaces.py check (make verify, CI)"] -.->|"fails on drift"| Adapters
    CHECK -.->|"matrix vs disk"| AG
```

### 3.2 Sequence Diagram for Complex Flows (Mermaid)

```mermaid
sequenceDiagram
    autonumber
    actor Dev as "Developer"
    participant Tool as "Coding agent"
    participant Rules as "AGENTS.md"
    participant Skill as ".agents/skills"
    participant Guard as "agent_guard.py hook"
    participant Git as "git hooks"
    participant CI as "CI workflows"

    Dev->>Tool: Request feature X
    Tool->>Rules: Load rules + SDLC Trigger Matrix
    Tool->>Skill: Activate intent-capture (Stage 1)
    Tool->>Skill: Activate spec-architect (Stage 2)
    Tool-->>Dev: Spec at status draft - request confirm
    Dev->>Tool: Approve spec, then approve plan
    Tool->>Skill: Activate tdd (Stage 3)
    Tool->>Guard: PreToolUse edit under code_prefixes, or git commit/push
    alt Claude Code or Antigravity
        Guard-->>Tool: edits allowed only with approved plan; commit/push denied on main
    else Codex, Cursor, Copilot, DSH
        Note over Tool,Guard: No agent-side hook. Enforced at commit and CI
    end
    Tool->>Git: git commit / push
    Git-->>Tool: pre-commit artifact chain + make verify; pre-push make eval
    Tool->>CI: Open PR
    CI-->>Dev: ai-pr-review, artifact-integrity, ai-evals verdicts
```

### 3.3 Canonical Layout (repository and generated projects)

| Path | Kind | Owner | Notes |
| :--- | :--- | :--- | :--- |
| `AGENTS.md` | Rules (canonical) | Hand-edited | Full rulebook, SDLC Trigger Matrix, tool support matrix, CodeGraph guidance (moved from `GEMINI.md`). |
| `CLAUDE.md` | Rules adapter | Hand-edited, thin | First line `@AGENTS.md`; then Claude-only notes (hook location, `/skill` invocation, subagent invocation). No duplicated SDLC rules. |
| `DSH.md` | Rules adapter | Hand-edited, thin, optional (`--tools=dsh`) | Points to `AGENTS.md`; DSH-only notes. |
| `.agents/skills/<name>/SKILL.md` | Skills (canonical) | Hand-edited | Real directory. Front matter `name` == directory name, non-empty `description`. |
| `.agents/agents/<name>.md` | Subagents (canonical) | Hand-edited | Front matter: `name`, `description`, `tools` (Claude tool names), `readonly` (bool). Body = system prompt. |
| `.agents/hooks.json` | Hook (Antigravity) | Hand-edited | `sdlc-safety-guard` PreToolUse + Stop → `agent_guard.py`. Content moved from `.gemini/hooks.json`. Implementation amendment: Antigravity runs hook commands with cwd = the folder holding `hooks.json`, so the command is `python3 ../scripts/agent_guard.py` (bootstrap: `../@SDLC_SCRIPTS_REL@/agent_guard.py`); `agent_surfaces.py check` rule 6 now verifies hook script paths resolve from each harness's hook working directory. |
| `.claude/settings.json` | Hook (Claude Code) | Hand-edited | Unchanged. |
| `.claude/skills` | Symlink → `../.agents/skills` | Generated, git-tracked | `.gitignore` whitelists `!.claude/skills` and `!.claude/agents` without trailing slash (a trailing slash matches directories only, so a symlink stays ignored). |
| `.claude/agents` | Symlink → `../.agents/agents` | Generated, git-tracked | Replaces the physical `.claude/agents/verifier.md`. |
| `.codex/agents/<name>.toml` | Subagent adapter (Codex) | Generated by `agent_surfaces.py sync` | Optional (`--tools=codex`). Fields: `name`, `description`, `developer_instructions`, plus `sandbox_mode = "read-only"` when `readonly: true`. Header comment `# GENERATED by agent_surfaces.py - do not edit`. |
| `.github/agents/<name>.agent.md` | Subagent adapter (Copilot) | Generated by `agent_surfaces.py sync` | Optional (`--tools=copilot`). Front matter `name`, `description`, `tools` mapped `Bash→shell`, `Read→read`, `Grep/Glob→search`, `Write/Edit→edit`. Generated-file HTML comment after front matter. |

### 3.4 Skill & Subagent Catalog

**Skills (9)** in `.agents/skills/`:

| Skill | Status | Absorbs | Purpose |
| :--- | :--- | :--- | :--- |
| `intent-capture` | Modify | `.claude/commands/grill-me.md`, `.claude/commands/new-intent.md` | Scaffold via `scripts/new-intent.sh`, run grill loop (max 3 questions per turn), write `docs/intent/` (incl. incident template). |
| `spec-architect` | Modify | `.claude/commands/spec-architect.md` | Author `docs/specs/*-design.md` at `status: draft`; up to 3 options; Mermaid; Gherkin. |
| `plan-author` | **Create** | `.gemini/agents/architect.md` plan guidance | Author `docs/plans/*-plan.md` from an approved spec at `status: draft`; File Change Map (`Create/Modify/Delete`); Zero-Decision; TDD execution groups. |
| `adversarial-review` | Keep | — | Stateless review of spec, plan, or diff; bounded max 2 passes. |
| `secure-api-design` | Keep | — | Security/API standards when a spec or change touches endpoints, auth, data models, or secrets. |
| `tdd` | Keep | — | Red → Green → Refactor. |
| `verifier-loop` | Modify | `.claude/commands/verify.md` | Run `make verify` after each increment and before claiming done. |
| `pr-review` | **Create** | `.claude/commands/review-pr.md` | Run `make review-pr`, report verdict and findings by severity per `REVIEW.md`. |
| `drift-report` | Modify | `.claude/commands/drift-report.md` | Spec-to-code drift audit. |

**Subagents (4)** in `.agents/agents/`:

| Subagent | Source | `readonly` | `tools` | Role |
| :--- | :--- | :--- | :--- | :--- |
| `product-owner` | `.gemini/agents/product-owner.md` + front matter | false | Read, Grep, Glob, Write, Edit | Stage 1 intent, roadmap. Never writes code. |
| `architect` | `.gemini/agents/architect.md` + front matter | false | Read, Grep, Glob, Write, Edit, Bash | Stage 2 spec and plan. Never edits `src/`. |
| `engineer` | `.gemini/agents/engineer.md` + front matter | false | Read, Grep, Glob, Write, Edit, Bash | Stage 3 TDD build from an approved plan. |
| `verifier` | `.claude/agents/verifier.md` merged with `.gemini/agents/auditor.md` (auditor deleted) | true | Read, Grep, Glob, Bash | Stage 4–6 independent verification, review, drift audit. Never edits. |

### 3.5 SDLC Trigger Matrix (to be published verbatim in `AGENTS.md`)

| Stage | Enters when | Skills fired | Subagent | Always-on rules (`AGENTS.md`) | Deterministic gates | Exit / human gate |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Intent** | New feature, bug, or `bands.yaml` incident | `intent-capture` | `product-owner` | Artifact chain before code | — | `docs/intent/*.md` accepted by human |
| **2a. Spec** | Intent accepted | `spec-architect`; `secure-api-design` if API/auth/data/secrets; `adversarial-review` (spec pass) | `architect` authors; `verifier` reviews | New spec starts `status: draft` | Guard: new spec must be `draft`; any draft spec blocks plans and code edits | Human promotes spec to `status: approved` |
| **2b. Plan** | Spec approved | `plan-author`; `adversarial-review` (plan pass) | `architect` authors; `verifier` reviews | Zero-Decision plan | Guard: plan needs an approved parent spec; starts `draft` | Human promotes plan to `status: approved` |
| **3. Build** | Plan approved | `tdd`; `secure-api-design` if touching API/auth | `engineer` | TDD, branch-first, no shortcuts, no secrets | Guard: no edits under `code_prefixes` without an approved/in-progress plan; no commits or pushes on `main`; no `git add -A`, `commit -a`, `--no-verify`. Git pre-commit: artifact chain (`check_docs_chain.py --require-plan-for-code --staged`) + `make verify` | Plan checkboxes complete, tests green |
| **4. Test** | Every increment; before claiming done | `verifier-loop` | `verifier` (fresh context) | `make verify` exits 0 | Git pre-commit: `make verify`; git pre-push: `make eval`; CI `ai-evals.yml` | `verifier` verdict `pass` |
| **5. Deploy** | Branch ready for PR | `pr-review`; `adversarial-review` (diff pass) | `verifier` | `REVIEW.md` severities | CI `ai-pr-review.yml`, `artifact-integrity.yml`; guard blocks `gh pr merge --squash/--rebase` | PR merged with `--merge`; plan `status: shipped` + SHA |
| **6. Maintain** | Post-merge, refactor, metric anomaly | `drift-report`; `intent-capture` (incident) | `verifier` | — | CI evals; manual `python3 scripts/check-control-bands.py` (not wired into any hook or CI) | Spec amendment or new intent |

### 3.6 Tool Support Matrix (to be published in `AGENTS.md`)

| Surface | Claude Code | Antigravity | Codex | Cursor | GitHub Copilot | DSH |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Rules | `CLAUDE.md` → `@AGENTS.md` | `AGENTS.md` | `AGENTS.md` | `AGENTS.md` | `AGENTS.md` | `DSH.md` → `AGENTS.md` |
| Skills | `.claude/skills` (symlink) | `.agents/skills` | `.agents/skills` | `.agents/skills` | `.agents/skills` | `.agents/skills` |
| Subagents | `.claude/agents` (symlink) | Spawn generic subagent with `.agents/agents/<name>.md` body | `.codex/agents/*.toml` (generated) | `.claude/agents` (native compat) | `.github/agents/*.agent.md` (generated) | `.agents/agents/<name>.md` via `subagent` tool |
| Agent-side guard | `.claude/settings.json` | `.agents/hooks.json` | — (git hooks + CI) | — (git hooks + CI) | — (git hooks + CI) | — (git hooks + CI) |

### 3.7 Deletions (live repo and generated projects)

`.gemini/` (entire), `GEMINI.md`, `CODEX.md`, `.cursorrules`, `.cursor/rules/sdlc.mdc` (and the then-empty `.cursor/`; user-owned `.cursor/*` files stay allowed), `.github/copilot-instructions.md`, root `hooks.json`, `.claude/commands/` (entire), `.claude/agents/verifier.md` (moved to `.agents/agents/verifier.md`), `.agents/skills` symlink (replaced by real directory).

### 3.8 Consistency Script Contract: `scripts/agent_surfaces.py`

- `python3 scripts/agent_surfaces.py sync [--root DIR] [--tools codex,copilot]`: regenerate `.claude/skills` and `.claude/agents` symlinks; regenerate `.codex/agents/*.toml` if `.codex/agents/` exists or `codex` requested; regenerate `.github/agents/*.agent.md` if that directory exists or `copilot` requested; delete generated adapter files whose canonical subagent no longer exists. Exit 0.
- `python3 scripts/agent_surfaces.py check [--root DIR]`: read-only. Exit 1 with one line per violation for:
  1. Any forbidden legacy surface from §3.7 present.
  2. `.claude/skills` / `.claude/agents` missing, not symlinks to `../.agents/skills` / `../.agents/agents`, or (inside a git work tree) ignored per `git check-ignore --no-index` (works before the first commit, catching the `.gitignore` trailing-slash trap).
  3. Skill `SKILL.md` missing, front matter `name` ≠ directory, or empty `description`.
  4. Subagent missing `name` (≠ file stem), `description`, `tools`, or `readonly`.
  5. Present adapters (`.codex/agents/`, `.github/agents/`) differ byte-for-byte from what `sync` would produce.
  6. `CLAUDE.md` lacks `@AGENTS.md`; `.claude/settings.json` or `.agents/hooks.json` does not reference `agent_guard.py`.
  7. `AGENTS.md` `## SDLC Trigger Matrix` table missing; backticked tokens are extracted **only** from the "Skills fired" and "Subagent" columns, and those sets must equal the skill set and subagent set on disk.
  8. Legacy-token scan (inside a git work tree only; reported as `not run` otherwise): every file in `git ls-files` is scanned for `.gemini/`, `GEMINI.md`, `CODEX.md`, `.cursorrules`, `copilot-instructions`, `.claude/commands`, `Gemini CLI`. Allowlist (exact): files under `docs/intent/`, `docs/specs/`, `docs/plans/` **except** each directory's `README.md`; `docs/INDEX.md`; the script itself (`scripts/agent_surfaces.py` or `.sdlc/scripts/agent_surfaces.py`); `bootstrap.sh`; `scripts/bootstrap.sh`; `tests/unit/test_agent_surfaces.py`; `tests/unit/test_multi_tool_directives.py`; `tests/integration/test_bootstrap_e2e.py`. Untracked/ignored paths (e.g. `dinosaur-game/`) are never scanned.
- Wired into `scripts/verify.sh` (the body of `make verify`) and therefore into git pre-commit and CI. Standard library only. Covered by `tests/unit/test_agent_surfaces.py`.
- `scripts/check_agents_md.py`: `PRIMARY_DIRECTIVES` becomes `("AGENTS.md", "CLAUDE.md", "DSH.md")`; core-rule mirroring is asserted on `AGENTS.md` only, and on `CLAUDE.md`/`DSH.md` via their reference to `AGENTS.md`.

### 3.9 Bootstrap & Updater Contract

- `bootstrap.sh` and `scripts/bootstrap.sh` stay byte-identical.
- Emits §3.3 layout; embeds `agent_surfaces.py` (at `@SDLC_SCRIPTS_REL@`) and runs `sync` at the end of generation, then `check`.
- `--tools`: `antigravity`, `claude` always on; `codex` → `.codex/agents/`; `copilot` → `.github/agents/`; `dsh` → `DSH.md`; `cursor` → accepted, emits nothing extra (prints that Cursor reads `AGENTS.md`, `.agents/skills`, `.claude/agents` natively). Tool auto-detection on update uses `.codex/agents/`, `.github/agents/`, `DSH.md` (and legacy `CODEX.md` / `.cursorrules` / `.cursor/rules/sdlc.mdc` / `.github/copilot-instructions.md` as migration signals).
- Embedded surface content equals the repository files after placeholder substitution. Parity set (new unit test): every file under `.agents/skills/` and `.agents/agents/`, `.agents/hooks.json`, `.claude/settings.json`, and `scripts/agent_surfaces.py`. Substitution values: legacy layout (`@SDLC_SCRIPTS_REL@`=`scripts`, `@GUARD_CFG_REL@`=`sdlc-guard.json`). `AGENTS.md`, `CLAUDE.md`, `DSH.md` are excluded (they carry `@PROJECT_NAME@`/`@STACK@`/`@DATE_TODAY@` project content); they are covered by `agent_surfaces.py check` rules 6–7 inside the generated project instead.
- Update mode migration (also under `--dry-run` as a printed plan). Governing rule: **managed content that matches a known managed rendering is removed after backup; user-authored or user-modified content is never deleted without `--force`.**

  | Legacy content class | Default action | With `--force` |
  | :--- | :--- | :--- |
  | Managed rule/hook files unmodified (`GEMINI.md`, `CODEX.md`, `.cursorrules`, `.cursor/rules/sdlc.mdc`, `.github/copilot-instructions.md`, `.gemini/hooks.json`, root `hooks.json`) | Backup, remove | Same |
  | Same files, user-modified | Leave; print `MANUAL MIGRATION: merge <file> into AGENTS.md, then delete it`; `check` fails until removed | Backup, remove |
  | Managed `.claude/commands/{grill-me,new-intent,spec-architect,verify,review-pr,drift-report}.md` | Backup, remove | Same |
  | User-authored `.claude/commands/<x>.md` | Leave; print `MANUAL MIGRATION: convert to .agents/skills/<x>/SKILL.md`; `check` fails until removed | Backup, remove |
  | Catalog skill in `.gemini/skills/<name>/` (managed name) | Becomes the local copy at `.agents/skills/<name>/`, then the existing managed-file classification (CREATE/UPDATE/SKIP, `--interactive`) applies, so local modifications are preserved unless `--force` | Existing `--force` semantics |
  | User-authored skill in `.gemini/skills/<x>/`, physical `.agents/skills/<x>/`, or physical `.claude/skills/<x>/` | Move to `.agents/skills/<x>/`. On name collision between sources with different content: keep `.agents/skills/` version, back up the others, report | Same |
  | `.gemini/agents/{product-owner,architect,engineer}.md`, `.gemini/agents/auditor.md`, `.claude/agents/verifier.md` (managed) | Backup, remove (replaced by catalog) | Same |
  | User-authored `.gemini/agents/<x>.md` or physical `.claude/agents/<x>.md` | Move to `.agents/agents/<x>.md`; warn if front matter is missing (`check` rule 4 fails until fixed) | Same |

  | Untouched user-owned entry files (`AGENTS.md`, `CLAUDE.md`, `DSH.md`, `README.md`, `Makefile`, `.gitignore`; sha equals manifest baseline) | Backup, replace with the new upstream version (implementation amendment: without this, `make verify` fails right after update because the old `AGENTS.md` lacks the matrix and the old `.gitignore` ignores the symlinks) | Same |
  | Same files, customized | Keep; save the upstream version to `.sdlc/.backup/<ts>/upstream/<file>` and print a merge advisory | Same (user-owned files are never overwritten) |
  | Bootstrap-authored legacy sentences inside living docs (`docs/references/lessons.md`, `docs/FEATURE-MAP.md`) | Backup, rewrite only the exact known sentences | Same |
  | Surfaces of a tool deselected on update (`DSH.md` when `dsh` is off; generated `.codex/agents/*` when `codex` is off; generated `.github/agents/*` when `copilot` is off) | Backup, remove when untouched/generated; customized `DSH.md` or hand-written adapter files are kept with a `MANUAL MIGRATION` line (amendment requested by maintainer 2026-12-03) | Backup, remove |
  | Migrated custom skill or subagent | Print `MANUAL MIGRATION: map it to a stage in the AGENTS.md SDLC Trigger Matrix` (rule 7 fails until mapped) | Same |

  Manifest baseline amendment: a skipped user-owned file keeps its previous upstream sha in `.sdlc/manifest.json` (never the customized on-disk sha), so a customized file is never mistaken for an untouched one on a later run.

  After migration: remove empty legacy directories, create `.claude/skills` and `.claude/agents` symlinks, run `agent_surfaces.py sync`, write the manifest, then run `check` and print the result.

### 3.10 Companion Plugins Contract

All companions stay optional: `make verify`, `make eval`, git hooks, and CI never require them. Versions are the latest upstream release tags verified on 2026-12-03; install commands fetch the current latest, and the registry records the verified tag plus date.

**Registry entries** (`docs/references/companion-plugins.md`, embedded copy in `bootstrap.sh`), entries 3–5 after `egm` and `codegraph`:

| ID | Upstream | License | Verified tag | Antigravity Marketplace ID | Telemetry opt-out |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `superpowers` | `https://github.com/obra/superpowers` | MIT | `v7.0.2` | `antigravity-plugins-partners/plugin/superpowers` | `SUPERPOWERS_DISABLE_TELEMETRY=1` (brainstorming visual companion logo fetch) |
| `modern-web-guidance` | `https://github.com/GoogleChrome/modern-web-guidance` | Apache-2.0 | `v1.0.3` | `antigravity-plugins-official/plugin/modern-web-guidance-plugin` | None documented |
| `chrome-devtools` | `https://github.com/ChromeDevTools/chrome-devtools-mcp` | Apache-2.0 | `chrome-devtools-mcp-v1.15.0` | `antigravity-plugins-official/plugin/chrome-devtools-plugin` | `CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1` or `--no-usage-statistics` (off when `CI` is set) |

**Install commands.** "Run" means `--install-plugins` executes it when the CLI is on PATH; "Print only" means interactive or UI-only, always printed and never executed.

| ID | Harness | Command | Mode |
| :--- | :--- | :--- | :--- |
| `superpowers` | Antigravity | `agy plugin install https://github.com/obra/superpowers` | Run (`agy`) |
| `superpowers` | Claude Code | `claude plugin marketplace add obra/superpowers-marketplace && claude plugin install superpowers@superpowers-marketplace` | Run (`claude`) |
| `superpowers` | Copilot CLI | `copilot plugin marketplace add obra/superpowers-marketplace && copilot plugin install superpowers@superpowers-marketplace` | Run (`copilot`) |
| `superpowers` | Codex | In Codex CLI: `/plugins`, search `superpowers`, select `Install Plugin` | Print only |
| `superpowers` | Cursor | In Agent chat: `/add-plugin superpowers` | Print only |
| `modern-web-guidance` | Antigravity | `agy plugin install https://github.com/GoogleChrome/modern-web-guidance` | Run (`agy`) |
| `modern-web-guidance` | Claude Code | `claude plugin marketplace add GoogleChrome/modern-web-guidance && claude plugin install modern-web-guidance@googlechrome` (never the stale `claude-plugins-official` copy) | Run (`claude`) |
| `modern-web-guidance` | Codex | `codex plugin marketplace add GoogleChrome/modern-web-guidance && codex plugin add modern-web-guidance@googlechrome` | Run (`codex`) |
| `modern-web-guidance` | Copilot CLI | `copilot plugin marketplace add GoogleChrome/modern-web-guidance && copilot plugin install modern-web-guidance@googlechrome` | Run (`copilot`) |
| `modern-web-guidance` | Cursor / any (Node ≥ 22) | `npx modern-web-guidance@latest install` (interactive wizard) | Print only |
| `chrome-devtools` | Antigravity | Agent Marketplace: Chrome DevTools (`chrome-devtools-plugin`) | Print only |
| `chrome-devtools` | Claude Code | `claude plugin marketplace add ChromeDevTools/chrome-devtools-mcp && claude plugin install chrome-devtools-mcp@chrome-devtools-plugins` | Run (`claude`) |
| `chrome-devtools` | Codex | `codex plugin marketplace add ChromeDevTools/chrome-devtools-mcp && codex plugin add chrome-devtools-mcp@chrome-devtools-plugins` | Run (`codex`) |
| `chrome-devtools` | Copilot / VS Code | `Chat: Install Plugin From Source` → `ChromeDevTools/chrome-devtools-mcp` | Print only |
| `chrome-devtools` | Cursor | Cursor Settings → MCP → New MCP Server: `npx -y chrome-devtools-mcp@latest` | Print only |

**`--install-plugins=<csv|all>`** (bootstrap and passed through by `update-sdlc.sh`): allowed `egm, superpowers, modern-web-guidance, chrome-devtools, all`. Validated before any file is written. After generation, for each selected plugin and each "Run" row: execute only if the CLI is on PATH, else print `skipped: <cli> not found`; print every "Print only" row; print a one-line warning that installs go into the user's agent profile; a non-zero install exit prints stderr and continues; bootstrap exit code is unaffected.

**Companion Plugin Overlay** (published in `AGENTS.md`; precedence: `AGENTS.md` and repo skills win over plugin defaults, which superpowers' `using-superpowers` honors):

| Stage | `superpowers` | `modern-web-guidance` | `chrome-devtools` | `egm` |
| :--- | :--- | :--- | :--- | :--- |
| 1. Intent | `brainstorming` may drive the interview; output goes to `docs/intent/` via `intent-capture` | — | — | `/egm:egm-brainstorm` |
| 2a. Spec | `brainstorming` design output goes to `docs/specs/YYYY-MM-DD-<slug>-design.md` at `status: draft` (never `docs/superpowers/specs/`) | Choose Baseline web APIs in specs touching web UI | — | `/egm:egm-review` + `/egm:egm-resolve` |
| 2b. Plan | `writing-plans` output goes to `docs/plans/YYYY-MM-DD-<slug>-plan.md` using `docs/templates/plan.template.md` at `status: draft` (never `docs/superpowers/plans/`) | — | — | `/egm:egm-review` (plan) |
| 3. Build | `using-git-worktrees` (on a `feat/` branch), `subagent-driven-development` / `executing-plans` under `engineer`, `test-driven-development` (same rules as `tdd`), `systematic-debugging` | Apply guides when writing HTML/CSS/JS | Debug UI behavior, console, network | — |
| 4. Test | `verification-before-completion` plus `verifier-loop` (`make verify` remains the gate) | — | Live browser verification of changed web UI; performance and accessibility traces | — |
| 5. Deploy | `requesting-code-review` / `receiving-code-review` plus `pr-review`; `finishing-a-development-branch` must open a PR and merge with `--merge` (guard enforced) | — | — | — |
| 6. Maintain | — | `npx modern-web-guidance@latest legacy-scan .` | Performance regressions (LCP) and memory leaks | `/egm:egm-drift-report` |

`.gitignore` gains `.superpowers/` (subagent-driven-development workspace, documented upstream as git-ignored).

### 3.11 Setup Wizard Contract (`bootstrap.sh` and `update-sdlc.sh`)

**When it runs**: interactive iff all hold: `/dev/tty` is readable, `CI` is unset or empty, `--yes`/`-y` is not passed. Prompts read from `/dev/tty` (works under `curl ... | bash`). Test seam: `SDLC_PROMPT_INPUT=<file>` reads answers line by line from that file instead of `/dev/tty`; end of file means "accept default". Otherwise it prints `Non-interactive: using defaults` plus the table and continues.

**Settings table** (one row per option; `Source` is `flag`, `detected`, or `default`):

| Option | New project default | Update default | Allowed answers |
| :--- | :--- | :--- | :--- |
| Project name | directory basename | from `.sdlc/manifest.json` (not asked) | free text |
| Stack | existing detection (`package.json` → typescript, `pyproject.toml`/`requirements.txt` → python, `go.mod` → go), else `generic` | detected | `python, typescript, go, rust, generic` |
| Agent tools (Antigravity and Claude Code always on) | none | detected (§3.9) | per tool `y/N`: `codex`, `dsh`, `cursor`, `copilot` |
| Companion plugins to install now | none | none | per plugin `y/N`: `egm`, `superpowers`, `modern-web-guidance`, `chrome-devtools`; each row shows which CLIs were found on PATH |
| Live verification gate | no | current value | `y/N` |
| Eval integrity lock | no | current value | `y/N` |
| Initialize git | yes (no if already a repo) | not asked | `Y/n` |
| Modified managed files | — | `skip` | `skip`, `ask` (= `--interactive`), `overwrite` (= `--force`, backup first) |
| Legacy surfaces (§3.9) | — | summary line `N migrate · M remove · R rewrite · K manual merge` | not asked; follows the conflict mode above |

**Prompt**: rows are numbered `1..N` (rows fixed by a flag show their number dimmed and are not selectable). Prompt text: `Proceed? [Y/n] or a number to change it (c = change all)`.
- Enter or `y`: proceed.
- `n`: abort with no writes, exit 0.
- `<number>`: ask only that row's question(s) as `<Option> [<default>]:`, mark the row `changed`, redraw the table, prompt again. Invalid or flag-fixed numbers print the valid numbers and re-prompt.
- `c`: walk every selectable row in order, then redraw and prompt again.
- Within any question, Enter keeps the default and invalid input re-prompts with the allowed values.

**Reproducibility**: before writing, print the equivalent non-interactive command line with every non-default option as a flag plus `--yes`.

**Flags**: new `--yes`/`-y`; `update-sdlc.sh` forwards `--yes` and `--install-plugins=*`. Test seam for installs: `SDLC_PLUGIN_PATH=<dir>` restricts agent-CLI lookup to that directory (prepended when executing) so tests never reach real `agy`/`claude`/`codex`/`copilot` binaries. Existing `--interactive` keeps its meaning (per-file conflict prompts) and pre-answers the "Modified managed files" row as `ask`.

**Out of scope**: arrow-key or checkbox TUI; the wizard uses plain line prompts so it works in any POSIX terminal.

### 3.12 Update Cleanup Amendment (maintainer decisions, 2026-12-03)

Audit result that triggered this amendment: tidy-layout repos updated from the previous release end byte-identical in file set to a fresh bootstrap, but repos from pre-manifest releases kept `GEMINI.md`, `CODEX.md`, `.cursorrules`, `.cursor/rules/sdlc.mdc`, `.github/copilot-instructions.md`, `.gemini/hooks.json`, the root layout (`scripts/`, `sdlc-guard.json`, `sdlc-surface.json`, `boundaries.json`, `bands.yaml`, `REVIEW.md`), old managed scripts, and old `AGENTS.md`/`CLAUDE.md`/`.gitignore`, because nothing could be proven untouched.

1. **Layout migration (default on).** On `--update`, a legacy root-layout repo migrates to the tidy `.sdlc/` layout after backup: SDLC scripts in `scripts/` move to `.sdlc/scripts/` (other files in `scripts/` stay), `sdlc-guard.json` → `.sdlc/guard.json`, `sdlc-surface.json` → `.sdlc/surface.json`, `boundaries.json` → `.sdlc/boundaries.json`, `bands.yaml` → `.sdlc/bands.yaml`, `live-suites.json` → `.sdlc/live-suites.json`, `REVIEW.md` → `docs/REVIEW.md`. Moved user-owned configs keep their content; `.sdlc/scripts/` is appended to `code_prefixes` when `scripts/` was listed. Exact SDLC path references (`scripts/<sdlc-script>`, `sdlc-guard.json`, `sdlc-surface.json`, root `REVIEW.md`, …) inside user-owned text files (`AGENTS.md`, `CLAUDE.md`, `DSH.md`, `README.md`, `Makefile`, `.claude/settings.json`, `.agents/hooks.json`, living docs) are rewritten after backup. The wizard shows a `Layout` row (`tidy` default, `legacy` keeps the old layout); `--keep-layout` declines non-interactively.
2. **Historical template recognition.** When `.sdlc/manifest.json` has no baseline for a file, the updater treats the file as untouched if it equals what any past release of `bootstrap.sh` generated (rendered with the repo's detected project name, stack, layout, and any date). The release corpus is extracted once from this repository's git history and embedded in `bootstrap.sh` (verbatim bodies as SHA-256, templated bodies as compressed text). Untouched files follow the same rules as manifest-baseline matches: legacy surfaces are removed, entry files upgraded, managed files updated, all after backup; anything else stays a `MANUAL MIGRATION` item.
3. **Bring old repos to a working baseline**: when missing, the updater generates `docs/INDEX.md`, stamps a newly created `docs/FEATURE-MAP.md` with the current `HEAD`, and sets `git config core.hooksPath .githooks` (what a fresh bootstrap does).
4. **Acceptance**: an update of a repo created by the pre-manifest release `10e955f` (and by the previous tidy release `9766f28`), with no local edits, ends with no legacy surface, the tidy layout, `agent_surfaces.py check` consistent, and `make verify` green; a locally edited `CODEX.md` in the same repo remains and is reported.

---

## 4. Alternatives Considered & Trade-Offs

1. **Canonical tree under `.claude/` with `.agents/` symlinked to it**: Claude Code is the only tool that does not read `.agents/skills` natively.
   - *Rejected by author*: Antigravity, Codex, Cursor, Copilot, and DSH all read `.agents/`; the adapter belongs on the single outlier, and `.agents/` is tool-neutral.
2. **Physical copies in each tool directory with a mirror test**: avoids symlinks entirely (Windows-friendly).
   - *Rejected by author*: this is the mechanism that drifted today (`cp -r` in bootstrap, 8 rule files). Copies are used only where formats differ (Codex TOML, Copilot `.agent.md`) and are generated plus byte-checked, never hand-edited.
3. **Keep per-tool rule files (`GEMINI.md`, `CODEX.md`, `.cursorrules`, `.cursor/rules/sdlc.mdc`, `.github/copilot-instructions.md`) with mirrored content**.
   - *Rejected by author*: every listed tool reads `AGENTS.md` natively; extra files add drift surface with zero added behavior. Claude Code keeps a thin `CLAUDE.md` because it does not read `AGENTS.md`.
4. **Declare companion plugins as project-scoped and auto-enabled** (Claude Code `extraKnownMarketplaces` + `enabledPlugins` in `.claude/settings.json`; install by default in bootstrap).
   - *Rejected by author*: turns optional companions into de-facto requirements for every contributor, covers only one harness (Antigravity `plugins.json` accepts local paths only), and changes user agent profiles without consent. Opt-in `--install-plugins` plus printed commands keeps the existing non-blocking companion contract.

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Impact | Mitigation |
| :--- | :--- | :--- |
| Checkout without symlink support (Windows `core.symlinks=false`) turns `.claude/skills` into a text file | Claude Code sees no skills/subagents | `check` fails loudly; `AGENTS.md` and `ONBOARDING.md` document `git config core.symlinks true`; `sync` repairs. |
| Cursor/Copilot list a skill twice (they read both `.agents/skills` and `.claude/skills`) | Cosmetic duplicate entries | Both paths resolve to the same files, so content cannot diverge. |
| Updater deletes user customizations in legacy files | Lost team rules | Backup before every removal; user-authored/modified content is left in place and reported unless `--force` (§3.9 table); custom skills/subagents migrated; `--dry-run` preview. |
| Antigravity sessions start enforcing the guard | Previously allowed actions now denied | Intended; identical policy to Claude Code; documented in `AGENTS.md`. |
| Copilot code review on github.com may not read `AGENTS.md` | Copilot PR comments lack repo rules | CI `ai-pr-review.yml` stays the authoritative PR reviewer. |
| Removing slash commands breaks muscle memory (`/grill-me`, `/new-intent`, `/verify`, `/review-pr`) | Commands not found in Claude Code | Skills are slash-invocable in Claude Code and Cursor: `/intent-capture`, `/spec-architect`, `/verifier-loop`, `/pr-review`, `/drift-report`; mapping listed in `AGENTS.md`. |
| `bootstrap.sh` embed drift recurs | Generated repos diverge from template | New parity unit test fails on any embedded surface mismatch. |
| Codex ignores `sandbox_mode` in agent TOML, or a tool changes its discovery path | `verifier` writable in Codex; a tool stops seeing a surface | `verifier` body states "never edit"; discovery paths are listed in one place (§3.6 / `AGENTS.md`) so a path change is a one-line `agent_surfaces.py` update. |
| `superpowers` writes specs/plans to `docs/superpowers/` and skips draft gates | Artifacts outside the chain; unconfirmed designs | `AGENTS.md` overlay overrides locations (superpowers defers to `AGENTS.md`); guard still blocks code edits without an approved plan in `docs/plans/` for Claude Code and Antigravity. |
| Duplicate skills (`superpowers:test-driven-development` vs `tdd`, `writing-plans` vs `plan-author`, `requesting-code-review` vs `pr-review`) | Agent picks the plugin skill and misses repo templates | Overlay states the repo skill is authoritative for artifacts and templates; plugin skill is technique-only. |
| Companion telemetry on by default (superpowers logo fetch, Chrome DevTools MCP usage statistics) | Data leaves the machine | Registry and bootstrap summary print the opt-out variables. |
| Upstream install commands change after 2026-12-03 | Printed/executed commands fail | Install failures are non-blocking; registry records verified tag and date so drift is visible. |
| Wizard blocks automation waiting for input | CI jobs or scripted bootstraps hang | Prompts only when `/dev/tty` is readable, `CI` is unset, and `--yes` is absent; end of input means "accept default". |
| Existing tests call `bootstrap.sh` from a terminal-less subprocess | Tests change behavior | Subprocess tests have no `/dev/tty` or set `CI`; wizard tests use `SDLC_PROMPT_INPUT`. |

---

## 6. Policy, Security & Quality Constraints

- [ ] **Authentication & Access Control**: N/A (no runtime endpoints).
- [ ] **Input Validation**: `agent_surfaces.py` parses only front matter it owns; malformed files produce violations, never crashes or writes in `check` mode.
- [ ] **PII & Logging**: No workstation paths in generated files (`artifact-integrity.yml` scan extended to `.agents`, `.claude`, `.codex`, `.github/agents`).
- [ ] **Quality**: `make verify` and `make eval` green; guard policy logic untouched.

---

## 7. Adversarial Review & Sign-Off

- **Spec Gate Verdict**: Pass 1 (stateless `adversarial-review`, 2026-12-03): 2 Blocker, 7 Important, 4 Nit, all `PROPOSE FIX` applied in this revision (`.gitignore` symlink whitelist; Stage 3/4 hook attribution; rule 8 legacy-token scan with allowlist; enumerated live references; migration class table; matrix column-scoped parsing; parity set and substitution values; `check-control-bands.py` marked manual; check wired into `verify.sh`; guard branch wording; hook token; Codex read-only mapping; README exemption). Not run by reviewer: live tool loading of each location, Windows symlink behavior.
- **Sign-off**: [x] Maintainer approval on 2026-12-03 ("approve + numbered": numbered wizard rows added in §3.11 / Scenario 7.2b)
- **Amendments sign-off**: [x] Maintainer approved implementation amendments (§3.3 hook cwd, §3.9 pristine upgrade / text rewrites / deselected-tool pruning / manifest baseline, §3.11 plugin test seam, §3.12 update cleanup) by requesting PR and merge on 2026-12-03
- **Ready for Stage 3 (Build)**: `docs/plans/2026-12-03-unify-agent-surfaces-plan.md`
