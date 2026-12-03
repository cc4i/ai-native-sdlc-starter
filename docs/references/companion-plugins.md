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
  - **Stage 2 & 3 (Design & Plan Review)**: `/egm:egm-review` (`"Feature spec only"` / `"Implementation plan only"`) and `/egm:egm-resolve` for stateless Goldfish comprehension, architectural alternatives challenge, and finding triage before Hard Confirm gates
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
- **Graceful Degradation**: Without `egm`, native `.gemini/skills/{intent-capture,spec-architect,adversarial-review,drift-report}/`, `.claude/commands/drift-report.md`, `.gemini/agents/auditor.md`, `.claude/agents/verifier.md`, and deterministic CI/git hooks enforce the full SDLC chain independently.

---

### 2. CodeGraph (`codegraph`)

- **Repository**: `https://github.com/colbymchenry/codegraph`
- **Optionality**: Optional companion (automatically suggested by `verify.sh` once codebases exceed 25 files or 2,500 LOC)
- **SDLC Stage Mapping**:
  - **Stage 2, 3 & 5 (Impact & Blast Radius)**: Symbol-graph exploration via `.codegraph/` / `codegraph_explore` to inspect callers and cross-file dependencies before refactoring
- **Install Command**:
  ```bash
  codegraph init
  ```
- **Graceful Degradation**: Without `.codegraph/`, agents inspect callers via targeted search (`rg` / `grep`) and standard architectural boundary gates (`check_boundaries.py`).
