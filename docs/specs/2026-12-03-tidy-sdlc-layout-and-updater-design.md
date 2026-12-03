---
slug: tidy-sdlc-layout-and-updater
kind: spec
status: approved
---

# Spec: Tidy Bootstrapped SDLC Layout, Safe Repository Updater, and Optional Companion Plugin Convention

**Linked Intent**: [`2026-12-03-tidy-sdlc-layout-and-updater-intent.md`](../intent/2026-12-03-tidy-sdlc-layout-and-updater-intent.md)  
**Author**: Architect Agent  
**Date**: 2026-12-03  
**Status**: Approved  

---

## 1. Overview & Scope

- **Summary**: Establish a clean, low-footprint target repository layout and safe incremental upgrade lifecycle for `project-start` before landing PR #2 (EGM 3-layer hybrid integration):
  1. **Tidy `.sdlc/` Container & Dual-Layout Support**: Consolidate bootstrapped SDLC configs and scripts inside `.sdlc/` (`.sdlc/scripts/*`, `.sdlc/{guard,surface,boundaries}.json`, `.sdlc/bands.yaml`, optional `.sdlc/live-suites.json`, `.sdlc/manifest.json`, gitignored `.sdlc/.backup/`) and place `REVIEW.md` at `docs/REVIEW.md`. Target project root shrinks to 5 visible files (`README.md`, `Makefile`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) and leaves `scripts/` free for application scripts. All SDLC scripts support automatic `.sdlc/` -> root fallback so `project-start` and existing legacy repos continue working unchanged.
  2. **Selective `--tools` Directives**: Default fresh `bootstrap.sh` installations to Antigravity (`AGENTS.md`, `GEMINI.md`, `.gemini/`, `.agents/`) and Claude Code (`CLAUDE.md`, `.claude/`), with opt-in `--tools=<codex,dsh,cursor,copilot|all>` for additional harnesses.
  3. **Safe Repository Updater (`bootstrap.sh --update` & `make update-sdlc`)**: Track installed files in `.sdlc/manifest.json`, classify `managed` vs `user-owned` files, snapshot originals into `.sdlc/.backup/<UTC-timestamp>/`, warn and skip locally modified or user-owned files by default, surface JSON missing-key advisories, preserve legacy root layout during `--update`, and support `--dry-run`, `--interactive`, and `--force` (`managed` files only).
  4. **Optional Companion Plugins Convention**: Add canonical registry `docs/references/companion-plugins.md` (seeded with EGM `google/elephant-goldfish-model` and CodeGraph `colbymchenry/codegraph`), codify the default governance rule in `docs/specs/README.md`, and emit consistent post-install and README reminders without runtime coupling or vendoring.

### BEFORE vs AFTER Target Repository Root Layout (`bootstrap.sh`)

| Location | BEFORE (Flat Legacy Root) | AFTER (Default Tidy Layout, default `--tools`) |
| :--- | :--- | :--- |
| Visible Root Files | 12-13 files (`README.md`, `Makefile`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `DSH.md`, `CODEX.md`, `REVIEW.md`, `sdlc-guard.json`, `sdlc-surface.json`, `boundaries.json`, `bands.yaml`, optional `live-suites.json`) | **5 files**: `README.md`, `Makefile`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` |
| Root `scripts/` | Populated with 14-18 SDLC scripts | **Untouched / Empty** (reserved for application scripts) |
| `.sdlc/` Container | Absent | `.sdlc/guard.json`, `.sdlc/surface.json`, `.sdlc/boundaries.json`, `.sdlc/bands.yaml`, optional `.sdlc/live-suites.json`, `.sdlc/scripts/*`, `.sdlc/manifest.json`, `.sdlc/.backup/` (gitignored) |
| `docs/` | `docs/{intent,specs,plans,reviews,templates,references}/`, `INDEX.md`, `FEATURE-MAP.md` | Adds `docs/REVIEW.md` and `docs/references/companion-plugins.md` |
| Optional Directives | Always created (`DSH.md`, `CODEX.md`, `.cursorrules`, `.cursor/`, `.github/copilot-instructions.md`) | Created only when requested via `--tools=<...\|all>` |

- **Target Users**: Maintainers scaffolding new repositories via `bootstrap.sh`, existing `project-start` adopters upgrading SDLC gates safely, and AI coding agents operating under Antigravity, Claude Code, Codex, DSH, Cursor, or Copilot.
- **In Scope (Stage 3 File Touch List)**:
  - **Track A (Optional Companion Plugins Convention)**:
    1. `docs/references/companion-plugins.md` (New canonical registry seeded with EGM and CodeGraph)
    2. `docs/specs/README.md` (document default Optional Companion Plugins rule for future external integrations)
    3. `bootstrap.sh` & `scripts/bootstrap.sh` (emit `docs/references/companion-plugins.md`, scaffolded `README.md` Optional Companion Plugins section, and completion banner reminder)
  - **Track B (Dual-Layout Root/Config Fallback, Tidy `.sdlc/` & `--tools` CLI)**:
    4. `scripts/agent_guard.py`, `scripts/check_docs_chain.py`, `scripts/generate_docs_index.py`, `scripts/check_agents_md.py`, `scripts/check_feature_map.py`, `scripts/check_boundaries.py`, `scripts/verify_live_receipt.py`, `scripts/check-control-bands.py`, `scripts/check_affected_tests.py`, `scripts/audit_eval_integrity.py`, `scripts/validate_eval_graders.py` (dual-layout `_resolve_repo_root()` + `.sdlc/` -> root config fallback + `.sdlc/scripts/` helper resolution)
    5. `evals/run_evals.py` (resolve `audit_eval_integrity.py` and `validate_eval_graders.py` in `.sdlc/scripts/` before `scripts/`)
    6. `scripts/verify.sh`, `scripts/check-artifacts.sh`, `scripts/install-hooks.sh`, `scripts/new-intent.sh` (Bash `.sdlc/scripts` -> `scripts` `ROOT_DIR` + config/helper fallback)
    7. `bootstrap.sh` & `scripts/bootstrap.sh` (`--tools=<...>` parser, `.sdlc/` layout emitter, `docs/REVIEW.md`, layout-aware hooks/workflows/directives, `.sdlc/.backup/` in `.gitignore`)
  - **Track C (Safe `--update` Engine, Wrapper & Verification Tests)**:
    8. `scripts/update-sdlc.sh` & `bootstrap.sh` / `scripts/bootstrap.sh` (embed `.sdlc/scripts/update-sdlc.sh` + `--update`, `--dry-run`, `--interactive`, `--force`, `--from` engine, `.sdlc/manifest.json`, `.sdlc/.backup/<timestamp>/`, JSON missing-key inspector, legacy layout preservation, `Makefile` `update-sdlc` target)
    9. `docs/FEATURE-MAP.md` (document `.sdlc/` tidy layout, `--tools`, `make update-sdlc`, `scripts/update-sdlc.sh`, `docs/references/companion-plugins.md`)
    10. `tests/unit/{test_agent_guard,test_check_docs_chain,test_check_feature_map,test_check_boundaries,test_check_agents_md,test_verify_live_receipt,test_bootstrap_cli}.py` + `tests/integration/test_bootstrap_e2e.py`
- **Out of Scope**:
  - Moving `project-start`'s own source repository `scripts/`, `sdlc-*.json`, or `REVIEW.md` into `.sdlc/`.
  - Adding an automatic or interactive `--migrate-layout` converter from legacy root layout to `.sdlc/` (future enhancement if needed).
  - Automatically installing or downloading external plugins during `bootstrap.sh` or `--update`.
  - PR #2's EGM 3-layer native templates, skills, `drift-report`, or `enforce_plan_file_boundary` gates.

---

## 2. User Stories & Acceptance Criteria (Gherkin Scenarios)

### Story 1: Tidy `.sdlc/` Target Layout & Selective `--tools`

**As a** repository maintainer bootstrapping a clean service repository  
**I want** SDLC configs and scripts consolidated under `.sdlc/`, `REVIEW.md` inside `docs/`, and only my chosen AI harness directives emitted  
**So that** the repository root and application `scripts/` directory remain uncluttered.

#### Scenario 1.1: Default fresh install produces tidy `.sdlc/` layout and passes verification
```gherkin
Given a fresh target directory with no flags other than "--name" and "--stack=python"
When "bootstrap.sh" runs
Then the target root contains only 5 visible governance files ("README.md", "Makefile", "AGENTS.md", "CLAUDE.md", "GEMINI.md") plus normal dotfiles
And root "scripts/" does not contain SDLC engine scripts
And SDLC scripts reside under ".sdlc/scripts/", configs reside at ".sdlc/guard.json", ".sdlc/surface.json", ".sdlc/boundaries.json", ".sdlc/bands.yaml", and "REVIEW.md" resides at "docs/REVIEW.md"
And ".sdlc/manifest.json" records "layout": "tidy" with SHA-256 hashes for installed files and ".gitignore" ignores ".sdlc/.backup/"
And "make verify" and "make eval" pass in the scaffolded repository
```

#### Scenario 1.2: Selective `--tools` controls optional directive files and rejects unknown tools
```gherkin
Given a maintainer runs "bootstrap.sh" without "--tools"
Then "AGENTS.md", "CLAUDE.md", "GEMINI.md", ".claude/", ".gemini/", and ".agents/" are created
And "DSH.md", "CODEX.md", ".cursorrules", ".cursor/rules/sdlc.mdc", and ".github/copilot-instructions.md" are NOT created
When a maintainer runs "bootstrap.sh --tools=codex,cursor"
Then default Antigravity and Claude files plus "CODEX.md", ".cursorrules", and ".cursor/rules/sdlc.mdc" are created
When a maintainer runs "bootstrap.sh --tools=all"
Then all 6 tool directive sets are created
When a maintainer passes an unknown token such as "--tools=foobar"
Then "bootstrap.sh" exits with code 1 and prints allowed tool names
```

#### Scenario 1.3: Dual-layout automatic fallback preserves legacy repos and `project-start`
```gherkin
Given SDLC scripts run inside either a tidy ".sdlc/" repository or a legacy root-layout repository (including "project-start")
When invoking "agent_guard.py", "check_docs_chain.py", "check_feature_map.py", "check_boundaries.py", "verify_live_receipt.py", "check-control-bands.py", "check_agents_md.py", "generate_docs_index.py", "check-artifacts.sh", "verify.sh", "install-hooks.sh", or "evals/run_evals.py"
Then each script resolves repo root accurately regardless of whether it executes from ".sdlc/scripts/" or "scripts/"
And each script checks ".sdlc/<config>" before falling back to root "<legacy-config>"
And all legacy-layout repositories continue passing "make verify" and "make eval" with zero manual migration
```

### Story 2: Safe Repository Updater (`bootstrap.sh --update` & `make update-sdlc`)

**As an** existing `project-start` user with local customizations in configs and directives  
**I want** an idempotent, backup-first updater via `bootstrap.sh --update` or `make update-sdlc`  
**So that** I can pull upstream SDLC fixes and new engine checks without silently overwriting my local edits.

#### Scenario 1.4: `--update --dry-run` classifies files and reports JSON config key advisories without writing
```gherkin
Given a previously bootstrapped repository with unmodified managed scripts, one edited managed script, one edited "user-owned" guard config missing a newly added default JSON key, and a new upstream managed script
When running "bootstrap.sh <target> --update --dry-run" or "make update-sdlc" with "--dry-run"
Then zero files, backups, or manifests are created or modified on disk
And the summary classifies each item accurately ("CREATE", "UPDATE", "UNCHANGED", "WARN+SKIP (modified)", "SKIP (user-owned)")
And missing top-level keys in ".sdlc/guard.json" or "sdlc-guard.json" are reported as non-destructive merge advisories
```

#### Scenario 1.5: Default `--update`, `--interactive`, and managed-only `--force` enforce backup and user-owned protection
```gherkin
Given an existing bootstrapped repository whose managed file A is unmodified, managed file B was locally customized, and user-owned file ".sdlc/guard.json" was customized
When running "bootstrap.sh <target> --update" (default non-destructive mode)
Then pre-update copies of replaced/overwritten managed files are written to ".sdlc/.backup/<UTC-timestamp>/"
And file A is updated to the new upstream version and its SHA-256 baseline is refreshed in ".sdlc/manifest.json"
And locally modified file B is skipped with an explicit warning and preserved untouched
And user-owned ".sdlc/guard.json" is NEVER overwritten
When running "--update --interactive" on a TTY (or failing clearly if stdin and "/dev/tty" are unavailable)
Then modified managed files prompt "[y/N/d]" (apply with backup / skip / show diff) before touching disk
When running "--update --force"
Then modified managed files are backed up to ".sdlc/.backup/<UTC-timestamp>/" and updated, while "user-owned" files remain protected unless explicitly deleted first
```

#### Scenario 1.6: `--update` on a pre-manifest legacy root repository preserves legacy paths cleanly
```gherkin
Given an older bootstrapped repository lacking ".sdlc/manifest.json" and using root "sdlc-guard.json", root "scripts/", and root "REVIEW.md"
When running "bootstrap.sh <target> --update"
Then updater detects "layout": "legacy" and writes managed script updates to "scripts/" (never splitting scripts across both "scripts/" and ".sdlc/scripts/")
And pre-existing root configs ("sdlc-guard.json", "sdlc-surface.json", "boundaries.json", "bands.yaml", "REVIEW.md") are treated as "user-owned" and preserved untouched
And ".sdlc/manifest.json" is initialized with "layout": "legacy" and backups are written under ".sdlc/.backup/<UTC-timestamp>/"
```

### Story 3: Optional Companion Plugins Convention

**As a** maintainer or future contributor integrating optional external plugins such as EGM or CodeGraph  
**I want** a canonical registry, spec-stage rule, and standardized install/README reminder pattern  
**So that** optional companion tools are easy to discover and install without adding hard dependencies.

#### Scenario 1.7: Optional Companion Plugins registry, spec convention, and post-bootstrap reminders stay consistent
```gherkin
Given "docs/references/companion-plugins.md" and "docs/specs/README.md" exist
When reading "docs/specs/README.md"
Then Rule 7 documents Optional Companion Plugins guidance as the default pattern for optional external integrations
When inspecting "docs/references/companion-plugins.md"
Then EGM ("google/elephant-goldfish-model" with Antigravity, Claude Code, and Codex CLI install commands) and CodeGraph ("colbymchenry/codegraph") are documented with zero hard runtime requirement
When running "bootstrap.sh" on a fresh repository
Then the completion banner prints the concise optional companion plugin reminder pointing to "docs/references/companion-plugins.md"
And the scaffolded "README.md" includes an "Optional Companion Plugins" section
```

---

## 3. Architecture & Interface Contracts

### 3.1 System Architecture Diagram (Mermaid)

```mermaid
flowchart LR
    CLI["bootstrap.sh CLI<br/>(--tools, --update, --dry-run, --interactive, --force)"]

    subgraph Fresh["Fresh Install Mode"]
        TidyEmit["Emit Tidy Layout:<br/>5 Root Files + docs/REVIEW.md + .sdlc/"]
        ToolsFilter["Filter Optional Directives<br/>(--tools=codex,dsh,cursor,copilot,all)"]
        ManifestInit["Write .sdlc/manifest.json<br/>(SHA-256 + ownership + tools)"]
        CLI --> TidyEmit --> ToolsFilter --> ManifestInit
    end

    subgraph Updater["Safe --update Mode (curl or update-sdlc.sh)"]
        DetectLayout["Detect Layout:<br/>manifest -> tidy (.sdlc/) vs legacy (root)"]
        Classify["Stage Candidate Tree & Classify:<br/>managed vs user-owned + SHA-256 diff"]
        GuardGate{"Mode Decision<br/>(dry-run / default / interactive / force)"}
        Backup["Snapshot to<br/>.sdlc/.backup/&lt;timestamp&gt;/"]
        JsonHint["Inspect JSON Configs<br/>(Report Missing Keys Only)"]
        CLI --> DetectLayout --> Classify --> GuardGate
        GuardGate -->|"Backup + Apply Managed"| Backup
        GuardGate -->|"Non-Destructive Advice"| JsonHint
    end

    subgraph Runtime["Dual-Layout Script & Hook Runtime"]
        RootRes["_resolve_repo_root() / ROOT_DIR<br/>(.sdlc/scripts -> 2 levels, scripts -> 1 level)"]
        CfgRes["Config & Doc Lookup<br/>.sdlc/&lt;cfg&gt; -> root &lt;legacy-cfg&gt;"]
        RootRes --> CfgRes
    end

    subgraph Plugins["Optional Companion Plugins"]
        Registry["docs/references/companion-plugins.md<br/>(EGM + CodeGraph)"]
        Banner["Post-Install Banner +<br/>Scaffolded README.md"]
        SpecsRule["docs/specs/README.md Default Rule"]
        Registry --> Banner
        SpecsRule -.->|"Enforces Reuse"| Registry
    end

    TidyEmit --> Runtime
    Backup --> Runtime
```

### 3.2 Sequence Diagram for Complex Flows (Mermaid)

```mermaid
sequenceDiagram
    autonumber
    actor Dev as "Developer"
    participant Make as "make update-sdlc / update-sdlc.sh"
    participant Boot as "bootstrap.sh --update"
    participant Manifest as ".sdlc/manifest.json"
    participant Disk as "Repo Files & .sdlc/.backup/"

    Dev->>Make: Run "make update-sdlc" (or curl bootstrap.sh --update)
    Make->>Boot: Execute bootstrap.sh <repo> --update [flags]
    Boot->>Manifest: Read layout, tools, and baseline SHA-256 map (if present)
    alt Manifest missing
        Boot->>Disk: Probe .sdlc/guard.json vs sdlc-guard.json -> infer "tidy" or "legacy"
    end
    Boot->>Boot: Stage clean upstream files into temp dir for detected layout & tools
    loop For each staged file
        Boot->>Disk: Compute current target SHA-256
        alt Target missing
            Boot->>Boot: Queue CREATE
        else Target matches upstream SHA-256
            Boot->>Boot: Queue UNCHANGED
        else Class is user-owned
            Boot->>Boot: Queue SKIP (user-owned, preserved)
            opt Target is JSON config with new upstream keys
                Boot->>Boot: Record advisory missing-key list
            end
        else Class is managed AND current SHA-256 == manifest baseline SHA-256
            Boot->>Boot: Queue UPDATE (safe fast-forward)
        else Class is managed AND locally modified (or legacy pre-manifest diff)
            alt --dry-run or default mode
                Boot->>Boot: Queue WARN+SKIP (modified)
            else --interactive mode
                Boot->>Dev: Show unified diff summary and prompt [y/N/d] via /dev/tty
            else --force mode
                Boot->>Boot: Queue UPDATE (forced managed overwrite after backup)
            end
        end
    end
    alt --dry-run
        Boot-->>Dev: Print classification + JSON key advisories (zero writes)
    else Apply mode
        Boot->>Disk: Backup overwritten managed files to .sdlc/.backup/<UTC-timestamp>/
        Boot->>Disk: Apply CREATE and UPDATE files; refresh evals/manifest.json if present
        Boot->>Manifest: Write updated .sdlc/manifest.json
        Boot-->>Dev: Print summary counts, skipped warnings, and JSON advisories
    end
```

### 3.3 Data Models & Interface Contracts

#### 1. Dual-Layout Repo Root & Helper Script Resolution (`_resolve_repo_root`)

Because tidy repositories execute SDLC scripts at `.sdlc/scripts/<name>` (depth 2 from repo root) whereas `project-start` and legacy repos execute at `scripts/<name>` (depth 1 from repo root), naive `parent.parent` resolves to `.sdlc/` instead of the repo root and breaks all repo checks.

- **Python Helper Contract** (embedded in the 11 `__file__`-relative scripts under `scripts/`):
  ```python
  def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
      script_dir = pathlib.Path(script_file).resolve().parent
      if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
          return script_dir.parent.parent
      return script_dir.parent
  ```
- **Bash Helper Contract** (in `verify.sh`, `check-artifacts.sh`, `install-hooks.sh`, `new-intent.sh`, `update-sdlc.sh`):
  ```bash
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  if [ "$(basename "${SCRIPT_DIR}")" = "scripts" ] && [ "$(basename "$(dirname "${SCRIPT_DIR}")")" = ".sdlc" ]; then
      ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
  else
      ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
  fi
  ```
- **Cross-Script Invocation Resolution**:
  - `scripts/agent_guard.py` (`_run_helper(repo_root, script_rel)`): given `"scripts/check_docs_chain.py"` (or a bare helper name), check `repo_root / ".sdlc" / "scripts" / name` first, then `repo_root / "scripts" / name`.
  - `evals/run_evals.py`: check `root / ".sdlc" / "scripts" / name` before `root / "scripts" / name` for `audit_eval_integrity.py` and `validate_eval_graders.py`.
  - `scripts/verify.sh` and `scripts/check-artifacts.sh`: resolve `SDLC_SCRIPTS_DIR` (`./.sdlc/scripts` when directory exists, else `./scripts`) when calling sibling scripts (`check_docs_chain.py`, `generate_docs_index.py`, `check_agents_md.py`, `check_boundaries.py`, `check_feature_map.py`), and syntax/compile check both `.sdlc/scripts/*.{sh,py}` (when present) and `scripts/*.{sh,py}` + `evals/*.py`.

#### 2. Config & Review Policy Fallback Lookup Table

Every script reading an SDLC config checks the tidy path first and falls back to the legacy root path:

| Logical Config / Doc | Tidy Path (Primary) | Legacy Path (Fallback) | Consuming Scripts / Workflows |
| :--- | :--- | :--- | :--- |
| Guard config | `.sdlc/guard.json` | `sdlc-guard.json` | `agent_guard.py`, `check_docs_chain.py` |
| Feature surface config | `.sdlc/surface.json` | `sdlc-surface.json` | `check_feature_map.py`, `verify.sh`, `Makefile` (`audit`) |
| Architecture boundaries | `.sdlc/boundaries.json` | `boundaries.json` | `check_boundaries.py`, `verify.sh`, `Makefile` (`audit`) |
| Control bands config | `.sdlc/bands.yaml` | `bands.yaml` | `check-control-bands.py` |
| Live verification suites | `.sdlc/live-suites.json` | `live-suites.json` | `verify_live_receipt.py` |
| Review policy | `docs/REVIEW.md` | `REVIEW.md` | `.github/workflows/ai-evals.yml`, directives |

- In `scripts/agent_guard.py`: default `code_prefixes` protects `.sdlc/scripts/` alongside `scripts/` in newly generated `.sdlc/guard.json`; exempt governance prefixes remain `docs/`, `.claude/`, `.gemini/`, `.agents/` (and non-secret `.sdlc/` edits are permitted by `--update` externally, while inside AI sessions `.sdlc/scripts/` stays gated behind an active plan via `code_prefixes`).

#### 3. Selective `--tools` CLI Contract

- **Flag**: `--tools=<comma-separated-list>`
- **Always Enabled**: `antigravity` (`AGENTS.md`, `GEMINI.md`, `.gemini/`, `.agents/`) and `claude` (`CLAUDE.md`, `.claude/`). If passed in `--tools=antigravity,claude`, treated as valid no-op redundancy.
- **Opt-In Tokens**:
  - `codex` -> emits `CODEX.md`
  - `dsh` -> emits `DSH.md`
  - `cursor` -> emits `.cursorrules` and `.cursor/rules/sdlc.mdc`
  - `copilot` -> emits `.github/copilot-instructions.md`
  - `all` -> enables all 4 optional tokens (`codex`, `dsh`, `cursor`, `copilot`)
- **Validation**: Unrecognized token fails fast with exit code `1` and lists valid tokens (`antigravity`, `claude`, `codex`, `dsh`, `cursor`, `copilot`, `all`).
- **Update Behavior**: When running `--update`, `bootstrap.sh` preserves the `--tools` list stored in `.sdlc/manifest.json` (or infers enabled optional tools from existing files on pre-manifest legacy repos) unless an explicit `--tools=...` flag is passed on the CLI.

#### 4. `.sdlc/manifest.json` Schema

```json
{
  "schema_version": 1,
  "layout": "tidy",
  "bootstrap_version": "2.0.0",
  "project_name": "My Service",
  "stack": "python",
  "with_live_gate": false,
  "with_eval_integrity": false,
  "tools": ["antigravity", "claude"],
  "updated_at": "2026-12-03T00:00:00Z",
  "files": {
    ".sdlc/scripts/agent_guard.py": {
      "sha256": "<hex64>",
      "ownership": "managed"
    },
    ".sdlc/guard.json": {
      "sha256": "<hex64>",
      "ownership": "user-owned"
    }
  }
}
```
- **Script Paths Recorded Relative to Repo Root**: Symlinks (`.agents/skills` -> `../.gemini/skills`) record `"ownership": "managed", "symlink_target": "../.gemini/skills"` rather than hashing symlink targets.

#### 5. File Ownership Classification & Updater Action Matrix

| Ownership Class | Exact File Set (Tidy / Legacy Equivalent) | `--dry-run` | Default `--update` | `--update --interactive` | `--update --force` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`managed`** | `<scripts_dir>/*` (`agent_guard.py`, `check_docs_chain.py`, `generate_docs_index.py`, `check_agents_md.py`, `check_feature_map.py`, `mypy_ratchet.py`, `check_affected_tests.py`, `check_boundaries.py`, `new-intent.sh`, `check-artifacts.sh`, `verify.sh`, `install-hooks.sh`, `check-control-bands.py`, `update-sdlc.sh`, optional `verify_live_receipt.py`, `audit_live_coverage_template.py`, `audit_eval_integrity.py`, `validate_eval_graders.py`), `.githooks/{pre-commit,pre-push}`, `docs/templates/*`, `docs/{intent,specs,plans}/README.md`, `docs/references/companion-plugins.md`, `.gemini/skills/**`, `.gemini/agents/*`, `.agents/skills`, `.claude/agents/verifier.md`, `.claude/commands/*`, `evals/{README.md,run_evals.py,eval-config.json,manifest.json}`, `.github/workflows/*` (Note: `eval-config.json`/`manifest.json` treated as modified-protected if customized) | Classify (`CREATE` / `UPDATE` / `UNCHANGED` / `WARN+SKIP`), no writes | Create missing; backup & update unmodified; **warn+skip** locally modified | Create missing; backup & update unmodified; prompt `[y/N/d]` via `/dev/tty` on modified | Create missing; backup & overwrite both unmodified & modified to `.sdlc/.backup/<ts>/` |
| **`user-owned`** | `README.md`, `Makefile`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `DSH.md`, `CODEX.md`, `.cursorrules`, `.cursor/rules/sdlc.mdc`, `.github/copilot-instructions.md`, `.github/dependabot.yml`, `.gitignore`, `.claude/settings.json`, `.gemini/hooks.json`, `docs/REVIEW.md` (`REVIEW.md`), `docs/plans/00-ROADMAP.md`, `docs/FEATURE-MAP.md`, `docs/references/{lessons,operational-recipes}.md`, `<cfg_dir>guard.json` (`sdlc-guard.json`), `<cfg_dir>surface.json` (`sdlc-surface.json`), `<cfg_dir>boundaries.json` (`boundaries.json`), `<cfg_dir>bands.yaml` (`bands.yaml`), optional `<cfg_dir>live-suites.json` (`live-suites.json`) | Report `CREATE` (if absent) or `SKIP (user-owned)` + JSON missing-key advisories | Create ONLY if missing; **never overwrite** existing `user-owned` files + print JSON missing-key advisories | Same (`user-owned` never auto-clobbered; prints diff/key advisory) | Same (`user-owned` never blindly clobbered even under `--force`; user must remove file or merge manually) |

- **JSON Config Advisory Contract**: For `.sdlc/guard.json` (`sdlc-guard.json`), `.sdlc/surface.json` (`sdlc-surface.json`), and `.sdlc/boundaries.json` (`boundaries.json`), compare keys recursively/top-level against upstream defaults and print actionable `[ADVISORY] <path> is missing upstream default key(s): <keys>` lines so users know what opt-in toggles were released without mutating their config.
- **Interactive TTY Contract**: `--update --interactive` opens `< /dev/tty` for confirmation (`[y/N/d]`); if `/dev/tty` is unreadable in non-interactive CI/pipes, exit `1` with explicit guidance to use `--dry-run`, default `--update`, or `--force`.
- **`make update-sdlc` & Wrapper Contract**:
  - `.sdlc/scripts/update-sdlc.sh` (or `scripts/update-sdlc.sh` in legacy repos / `project-start`): accepts optional `--from <local-bootstrap-sh-or-url>`, `--dry-run`, `--interactive`, `--force`, `--help`.
  - Precedence for locating upstream `bootstrap.sh`: (1) `--from <arg>`, (2) `$SDLC_BOOTSTRAP_PATH` / `$SDLC_BOOTSTRAP_URL`, (3) local `./bootstrap.sh` if present in CWD, (4) fetch `https://raw.githubusercontent.com/cc4i/ai-native-sdlc-starter/main/bootstrap.sh` into a temporary file, execute `<bootstrap> <ROOT_DIR> --update "$@"`, and clean up temp file on exit.
  - Note: in `project-start` itself (where `./bootstrap.sh` lives in the repo), `make update-sdlc` is NOT needed in `project-start`'s `Makefile` as a self-overwrite risk; `bootstrap.sh` emits `update-sdlc:` in generated target `Makefile`s, while `scripts/update-sdlc.sh` in `project-start` is tested with temp target repos and synchronized into `bootstrap.sh`.

#### 6. Optional Companion Plugins Convention (`docs/references/companion-plugins.md` & `docs/specs/README.md`)

- **`docs/specs/README.md` Rule 7**:
  - Name: **Optional Companion Plugins Convention**.
  - Rule: Any future spec introducing an external companion tool or plugin MUST: (1) register it in `docs/references/companion-plugins.md` with plugin ID, repo URL, install commands per supported agent, SDLC stage mapping, and graceful-degradation notes; (2) keep runtime gates strictly non-blocking when absent; and (3) surface it only through the standard banner and scaffolded `README.md` section rather than bespoke popups or vendoring.
- **`docs/references/companion-plugins.md` Initial Entries**:
  1. **Elephant-Goldfish Model (`egm`)**: Repo `https://github.com/google/elephant-goldfish-model`, Antigravity `agy plugin install https://github.com/google/elephant-goldfish-model`, Claude Code `claude plugin marketplace add google/elephant-goldfish-model && claude plugin install egm@egm`, Codex `codex plugin marketplace add google/elephant-goldfish-model && codex plugin add egm@egm`. Mapped to Stage 1 (`/egm:egm-brainstorm`), Stage 2/3 (`/egm:egm-review`, `/egm:egm-resolve`), and Stage 6 (`/egm:egm-drift-report`).
  2. **CodeGraph (`codegraph`)**: Repo `https://github.com/colbymchenry/codegraph`, CLI `codegraph init`. Mapped to Stage 2/3/5 symbol indexing & blast radius analysis when repos exceed 25 files / 2,500 LOC.
- **`bootstrap.sh` Completion Banner & Scaffolded `README.md`**: Both link `docs/references/companion-plugins.md` and highlight optional EGM install hints concisely.

### 3.4 Synchronization & Verification Contract

- **Dual-Copy Parity**: `bootstrap.sh` and `scripts/bootstrap.sh` MUST stay byte-identical (`cmp -s bootstrap.sh scripts/bootstrap.sh`) and pass `bash -n`.
- **Verification Loop**: `make verify`, `make eval`, `python3 scripts/check_docs_chain.py`, and `python3 scripts/generate_docs_index.py --check` MUST pass on `project-start` after Stage 3 changes.
- **End-to-End Matrix Tests** (`tests/integration/test_bootstrap_e2e.py` + `tests/unit/test_bootstrap_cli.py`):
  - Fresh tidy install (default 2 tools -> 5 root files + `.sdlc/` + clean `scripts/` + `docs/REVIEW.md` + `.sdlc/manifest.json`) passes `make verify` & `make eval`.
  - `--tools=codex,cursor` and `--tools=all` emit expected directives; invalid `--tools=bad` fails exit `1`.
  - `--update --dry-run` makes zero mutations and reports expected classification + JSON key advisories.
  - Default `--update` updates unmodified managed files, backs up to `.sdlc/.backup/<ts>/`, warn+skips modified managed files, preserves `user-owned` files.
  - `--update --force` forces managed updates after backup while STILL preserving `user-owned` files.
  - Pre-manifest legacy root repo `--update` preserves legacy root paths, creates `.sdlc/manifest.json` with `"layout": "legacy"`, backs up cleanly, and still passes `make verify` & `make eval`.

---

## 4. Alternatives Considered & Trade-Offs

1. **Keep 12-13 Files in Target Repo Root Without `.sdlc/` Container**:
   - *Rejected by user (A1)*: Pollutes application repositories on day one and mixes starter SDLC scripts into user `scripts/`.
2. **Migrate `project-start` Itself Into `.sdlc/` in PR #1**:
   - *Rejected by user (A1)*: Forces unnecessary churn across all internal CI workflows, `project-start` root tests, and PR #2 baseline commits when dual-layout script resolution supports both cleanly.
3. **Require Explicit `--migrate-layout` or Blind Overwrite During `bootstrap.sh --update`**:
   - *Rejected by user (A3)*: Existing teams running customized `sdlc-guard.json`, directives, or hooks would risk losing local rules or breaking hook paths; layout preservation plus `.sdlc/.backup/<timestamp>/` and `managed` vs `user-owned` protection makes upgrades safe and reversible.
4. **Hardcode EGM Plugin Installation Prompt Inside `bootstrap.sh` Without a Standard Convention**:
   - *Rejected*: Leads to one-off banners as new ecosystem tools are added; `docs/references/companion-plugins.md` plus a rule in `docs/specs/README.md` gives every future integration a reusable contract.

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Impact | Mitigation |
| :--- | :--- | :--- |
| Script at `.sdlc/scripts/foo.py` computes `Path(__file__).parent.parent` -> `.sdlc/` instead of repo root | Breaks all artifact, directive, and boundary checks in tidy repos | Centralize `_resolve_repo_root` (`parent.parent.parent` when `parent == "scripts"` and `parent.parent == ".sdlc"`) across all 11 Python + 5 Bash scripts and test in tidy + legacy layouts |
| `evals/run_evals.py` looks only in `scripts/` for `audit_eval_integrity.py` / `validate_eval_graders.py` | Tier 3 eval integrity skips silently or fails in tidy repos | Update `evals/run_evals.py` in both repo and `bootstrap.sh` to resolve `.sdlc/scripts/` before `scripts/` |
| `check_agents_md.py` fails on missing `CODEX.md`/`DSH.md` or updated `.sdlc/` paths in directives | Fails `make verify` in default tidy repos | Already skips absent optional directives via `is_file()`; ensure all generated `AGENTS.md`/`CLAUDE.md`/`GEMINI.md` paths match `.sdlc/scripts/*` and `.sdlc/guard.json` |
| `curl -fsSL .../bootstrap.sh \| bash -s -- --update --interactive` reads prompt input from piped script stdin | Skips prompts or consumes script body in bash | Read interactive prompts explicitly from `/dev/tty` and fail cleanly with instructions when no TTY is attached |
| Running `bootstrap.sh --update` from a modified local `bootstrap.sh` corrupts `project-start` itself | Unintended self-overwrite | Keep existing starter-repo safety guard (`scripts/agent_guard.py` + `scripts/bootstrap.sh` markers) unless `--update` is invoked against a bootstrapped repo |

---

## 6. Policy, Security & Quality Constraints

- [x] **Zero Em-Dash Compatibility**: Zero `U+2014` characters in templates, docs, or specs so `forbid_em_dash: true` repos pass cleanly.
- [x] **Zero Raw Workstation Paths or Secrets**: All paths are repo-relative; tests use synthetic temp repos (`tempfile.TemporaryDirectory`).
- [x] **Fail-Closed Without Data Loss**: Default `--update` never overwrites `user-owned` files or locally modified `managed` files; `.sdlc/.backup/` is created before any managed write.
- [x] **Backward Compatibility**: All existing 130 tests on `project-start` stay green, and pre-manifest legacy bootstrapped repos upgrade safely without layout breakage.

---

## 7. Adversarial Review & Sign-Off

- **Spec Gate Verdict**: [x] Approved by User at Hard Confirm gate
- **Sign-off**: [x] Approved by User (`status: draft` -> `status: approved`) on 2026-12-03
- **Ready for Stage 3 (Build)**: [`docs/plans/2026-12-03-tidy-sdlc-layout-and-updater-plan.md`](../plans/2026-12-03-tidy-sdlc-layout-and-updater-plan.md)
