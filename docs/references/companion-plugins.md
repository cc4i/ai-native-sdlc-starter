# Optional Companion Plugins Registry (`docs/references/companion-plugins.md`)

External plugins and CLIs listed here enhance the AI-Native SDLC workflow when installed locally, while leaving `make verify`, `make eval`, and git hooks strictly non-blocking when absent.

---

## 📋 Registry Schema

Every registered optional companion entry specifies:
- **Plugin ID & Repository**: Canonical name and upstream source URL.
- **Optionality**: Explicitly non-blocking at runtime (zero hard dependency).
- **SDLC Stage Mapping**: Which workflow stages or commands benefit.
- **Install Commands**: Exact installation commands for supported agent harnesses.
- **Graceful Degradation**: What works natively if the plugin is not installed.

---

## 🧩 Registered Companion Plugins

### 1. Elephant-Goldfish Model (`egm`)

- **Repository**: `https://github.com/google/elephant-goldfish-model`
- **Status in `project-start`**: **Active companion enabled for SDLC testing** (see Recipe 4 in `docs/references/operational-recipes.md`; still non-blocking and optional for downstream bootstrapped repos without `egm` installed)
- **SDLC Stage Mapping**:
  - **Stage 1 (Intent Capture)**: `/egm:egm-brainstorm` for structured multi-perspective problem interrogation before drafting `docs/intent/`
  - **Stage 2a & 2b (Spec & Plan Review)**: `/egm:egm-review` (`"Feature spec only"` / `"Implementation plan only"`) and `/egm:egm-resolve` for stateless Goldfish comprehension, architectural alternatives challenge, and finding triage before Hard Confirm gates
  - **Stage 6 (Post-Ship Hygiene)**: `/egm:egm-drift-report` to audit checked-in specs against implementation drift
- **Install Commands**:
  - **Antigravity**:
    ```bash
    agy plugin install https://github.com/google/elephant-goldfish-model
    ```
  - **Claude Code**:
    ```bash
    claude plugin marketplace add google/elephant-goldfish-model && claude plugin install egm@egm
    ```
  - **OpenAI Codex**:
    ```bash
    codex plugin marketplace add google/elephant-goldfish-model && codex plugin add egm@egm
    ```
- **Graceful Degradation**: Without `egm`, native skills `intent-capture`, `spec-architect`, `plan-author`, `adversarial-review`, and `drift-report` (`.agents/skills/`), the `verifier` subagent (`.agents/agents/verifier.md`), and deterministic CI/git hooks enforce the full SDLC chain independently.

---

### 2. CodeGraph (`codegraph`)

- **Repository**: `https://github.com/colbymchenry/codegraph`
- **Optionality**: Optional companion (automatically suggested by `verify.sh` once codebases exceed 25 files or 2,500 LOC)
- **SDLC Stage Mapping**:
  - **Stage 2b, 3 & 5 (Impact & Blast Radius)**: Symbol-graph exploration via `.codegraph/` / `codegraph_explore` to inspect callers and cross-file dependencies before refactoring
- **Install Command**:
  ```bash
  codegraph init
  ```
- **Graceful Degradation**: Without `.codegraph/`, agents inspect callers via targeted search (`rg` / `grep`) and standard architectural boundary gates (`check_boundaries.py`).

---

### 3. Superpowers (`superpowers`)

- **Repository**: `https://github.com/obra/superpowers` (MIT)
- **Verified latest release**: `v7.0.2` (checked 2026-12-03; install commands fetch the current latest)
- **Antigravity Marketplace ID**: `antigravity-plugins-partners/plugin/superpowers`
- **Optionality**: Optional companion; non-blocking when absent.
- **SDLC Stage Mapping**: brainstorming (Stages 1-2a), writing-plans (2b), using-git-worktrees, subagent-driven-development, test-driven-development, systematic-debugging (3), verification-before-completion (4), requesting/receiving-code-review and finishing-a-development-branch (5). Precedence rules and output locations are in the `AGENTS.md` Companion Plugin Overlay: designs land in `docs/specs/` and plans in `docs/plans/` at `status: draft`.
- **Install Commands**:
  - **Antigravity**: `agy plugin install https://github.com/obra/superpowers` (re-run to update)
  - **Claude Code**: `claude plugin marketplace add obra/superpowers-marketplace && claude plugin install superpowers@superpowers-marketplace`
  - **GitHub Copilot CLI**: `copilot plugin marketplace add obra/superpowers-marketplace && copilot plugin install superpowers@superpowers-marketplace`
  - **OpenAI Codex** (interactive): in Codex CLI run `/plugins`, search `superpowers`, select `Install Plugin`
  - **Cursor** (interactive): in Agent chat run `/add-plugin superpowers`
- **Telemetry**: the brainstorming visual companion loads a logo that reports the plugin version. Opt out with `SUPERPOWERS_DISABLE_TELEMETRY=1`.
- **Workspace**: subagent-driven-development writes ledgers under `.superpowers/` (git-ignored).
- **Graceful Degradation**: native `intent-capture`, `plan-author`, `tdd`, `verifier-loop`, and `pr-review` cover the same stages.

---

### 4. Modern Web Guidance (`modern-web-guidance`)

- **Repository**: `https://github.com/GoogleChrome/modern-web-guidance` (Apache-2.0, Google Chrome)
- **Verified latest release**: `v1.0.3` (checked 2026-12-03)
- **Antigravity Marketplace ID**: `antigravity-plugins-official/plugin/modern-web-guidance-plugin`
- **Optionality**: Optional companion; recommended for web stacks (`--stack=typescript`).
- **SDLC Stage Mapping**: Stage 2a (prefer Baseline web APIs in specs touching web UI), Stage 3 (apply guides when writing HTML, CSS, JS), Stage 6 (`npx modern-web-guidance@latest legacy-scan .`).
- **Install Commands**:
  - **Antigravity**: `agy plugin install https://github.com/GoogleChrome/modern-web-guidance`
  - **Claude Code**: `claude plugin marketplace add GoogleChrome/modern-web-guidance && claude plugin install modern-web-guidance@googlechrome` (do not use the stale `claude-plugins-official` copy)
  - **OpenAI Codex**: `codex plugin marketplace add GoogleChrome/modern-web-guidance && codex plugin add modern-web-guidance@googlechrome`
  - **GitHub Copilot CLI**: `copilot plugin marketplace add GoogleChrome/modern-web-guidance && copilot plugin install modern-web-guidance@googlechrome`
  - **Cursor / any agent (Node 22+, interactive)**: `npx modern-web-guidance@latest install`
- **Telemetry**: none documented.
- **Graceful Degradation**: agents fall back to their training data for web platform choices.

---

### 5. Chrome DevTools for agents (`chrome-devtools`)

- **Repository**: `https://github.com/ChromeDevTools/chrome-devtools-mcp` (Apache-2.0)
- **Verified latest release**: `chrome-devtools-mcp-v1.15.0` (checked 2026-12-03)
- **Antigravity Marketplace ID**: `antigravity-plugins-official/plugin/chrome-devtools-plugin`
- **Optionality**: Optional companion; recommended for web stacks (`--stack=typescript`). Requires Node.js LTS and current Chrome.
- **SDLC Stage Mapping**: Stage 3 (debug UI behavior, console, network), Stage 4 (live browser checks of changed UI; performance and accessibility traces), Stage 6 (LCP regressions, memory leaks).
- **Install Commands**:
  - **Antigravity** (UI): Agent Marketplace → "Chrome DevTools" (`chrome-devtools-plugin`)
  - **Claude Code**: `claude plugin marketplace add ChromeDevTools/chrome-devtools-mcp && claude plugin install chrome-devtools-mcp@chrome-devtools-plugins`
  - **OpenAI Codex**: `codex plugin marketplace add ChromeDevTools/chrome-devtools-mcp && codex plugin add chrome-devtools-mcp@chrome-devtools-plugins`
  - **Copilot / VS Code** (UI): `Chat: Install Plugin From Source` → `ChromeDevTools/chrome-devtools-mcp`
  - **Cursor** (UI): Cursor Settings → MCP → New MCP Server with `npx -y chrome-devtools-mcp@latest`
- **Telemetry**: usage statistics are on by default. Opt out with `CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1` or `--no-usage-statistics` (collection is off when `CI` is set). Disable update checks with `CHROME_DEVTOOLS_MCP_NO_UPDATE_CHECKS=1`.
- **Graceful Degradation**: UI verification falls back to the project's own browser test suite and manual checks.

---

## ⚙️ Installing From `bootstrap.sh` (`--install-plugins`)

`bootstrap.sh` and `update-sdlc.sh` never install plugins unless asked. The setup wizard's "Companion plugins" row, or `--install-plugins=<egm,superpowers,modern-web-guidance,chrome-devtools|all>`, runs the non-interactive commands above for each agent CLI found on `PATH` (`agy`, `claude`, `codex`, `copilot`), prints `skipped: <cli> not found` for the rest, and prints every interactive or UI-only step without running it. Installs go into your user agent profile. A failed install prints its error and never fails bootstrap.
