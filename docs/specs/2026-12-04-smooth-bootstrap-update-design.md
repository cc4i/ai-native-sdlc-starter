---
slug: smooth-bootstrap-update
kind: spec
status: approved
---

# Spec: Hardened Legacy-to-Tidy & Customized-Repo `bootstrap.sh --update` Migration

**Linked Intent**: [`2026-12-04-smooth-bootstrap-update-intent.md`](../intent/2026-12-04-smooth-bootstrap-update-intent.md)  
**Author**: Architect Agent  
**Date**: 2026-12-04  
**Status**: Approved  

---

## 1. Overview & Scope

- **Summary**: Close all 15 verified gaps in `bootstrap.sh --update` and `scripts/update-sdlc.sh` so upgrading any repository (clean or customized, pre-manifest or tidy, bootstrapped or template-cloned, with or without Tier 3 addons) produces a passing, self-consistent repository on the first run, stays strictly idempotent on a second consecutive run, and self-heals repositories partially migrated by an earlier v2.0.0 `--update`.
- **Target Users**: Maintainers and developers upgrading existing repositories with `bootstrap.sh --update` or `make update-sdlc`.
- **In Scope**:
  1. `bootstrap.sh` and `scripts/bootstrap.sh` (byte-identical):
     - Shared release-corpus + `known_upstream()` helper written to a dedicated `BOOTSTRAP_TMP_DIR` (outside `STAGING_DIR`, removed on `EXIT`), imported by both `PY_INSPECT` (pre-manifest tool detection) and `run_safe_update`.
     - Restructured 3-phase `run_safe_update` pipeline with a `--dry-run` virtual path map (`virtual_moved`, `virtual_removed`) connecting Phases A -> B -> C:
       - **Phase A**: structural moves/removals (never mutates managed file bodies before Phase B classification).
       - **Phase B**: staged-file classification + backup/apply (expanding `PRISTINE_UPGRADE` to `.claude/settings.json` and `.agents/hooks.json`), required empty directories, pre-YAML `legacy_max_number` detection for freshly created guard configs, and `upstream/` snapshots for skipped files (skipped on no-op re-runs).
       - **Phase C**: post-classification, backup-first, syntax-verified (`bash -n`, `ast.parse`, `json.loads`) invariant rewrites on preserved (`WARN+SKIP` and `SKIP (user-owned)`) files covering both `legacy -> tidy` and `tidy -> tidy` self-healing.
       - **Post-Phase-C finalizers**: `audit_eval_integrity.py --update-manifest` (with backup), `generate_docs_index.py`, `agent_surfaces.py sync`, idempotent `.sdlc/manifest.json` write (skipping timestamp-only churn), and `agent_surfaces.py check`.
     - Full caller migration for `.githooks/{pre-commit,pre-push}`, `.github/workflows/{artifact-integrity,ai-evals,ai-pr-review}.yml`, `evals/{run_evals.py,eval-config.json,manifest.json,README.md}`, `.claude/settings.json`, `.agents/hooks.json`, `.sdlc/{surface,live-suites,guard}.json`, `.gitignore`, `AGENTS.md`, `CLAUDE.md`, `DSH.md`, `README.md`, `Makefile`, `docs/{FEATURE-MAP,REVIEW}.md`, `docs/plans/00-ROADMAP.md`, `docs/references/{lessons,operational-recipes}.md`.
     - Structural pristine matching and `UNCHANGED` comparison for `evals/manifest.json` (normalizing `datasets[*].sha256` -> `"@SHA256@"`), `scan_dirs` migration (`.gemini/*` -> `.agents/*`), and automatic `audit_eval_integrity.py --update-manifest` whenever `eval-config.json` or `manifest.json` changes.
     - Pre-manifest optional tool pruning (`DSH.md`, `CODEX.md`, `.cursorrules`, `.github/copilot-instructions.md`) so untouched legacy files do not auto-enable unused harnesses.
     - Non-destructive `core.hooksPath` handling when a custom hooks path (such as `.husky`) is already configured.
     - Setup wizard `compute_migration_summary` refresh on `tools` edits (computing Phase A + Phase C preview without requiring `STAGING_DIR`, while keeping the `"Old Gemini-era files"` row label compatible with existing E2E assertions).
     - Refreshed `RELEASE_CORPUS_B64` covering past `bootstrap.sh` releases through `main @ d85bc47`, including `scripts/update-sdlc.sh`, `92c63bc` `GEMINI.md`, and structural `evals/manifest.json` hashes.
  2. `scripts/update-sdlc.sh` (and embedded copy in `bootstrap.sh`): forward `--with-eval-integrity`, `--with-live-gate`, `--stack=*`, `--name=*`.
  3. `docs/FEATURE-MAP.md` (document updated updater guarantees and wrapper flags).
  4. `tests/integration/test_bootstrap_e2e.py`, `tests/unit/test_bootstrap_cli.py`, and `tests/unit/test_bootstrap_embed_parity.py` (add `scripts/update-sdlc.sh` to `_parity_set()` and regression tests for every scenario below).
- **Out of Scope**:
  - Modifying non-SDLC user scripts in `scripts/` or non-SDLC workflows in `.github/workflows/`.
  - Auto-editing user prose in customized `CLAUDE.md` / `AGENTS.md` to inject missing `@AGENTS.md` or `## SDLC Trigger Matrix` tables (those remain explicit `[MANUAL MIGRATION]` items backed by `.sdlc/.backup/<ts>/upstream/` copies).
  - Changing `verify.sh`'s `core.hooksPath == ".githooks"` enforcement gate.
  - Migrating `project-start` itself to `.sdlc/`.

---

## 2. User Stories & Acceptance Criteria (Gherkin Scenarios)

### Story 1: Safe Migration of Moved & Customized Scripts

#### Scenario 1.1: Customized legacy scripts moved to `.sdlc/scripts/` stay functional and preserve local edits
```gherkin
Given a legacy root-layout repository where scripts/check-artifacts.sh, scripts/verify.sh, scripts/generate_docs_index.py, scripts/check_feature_map.py, scripts/check-control-bands.py, scripts/install-hooks.sh, and scripts/check_agents_md.py have local customizations and single-parent root resolution
When "bootstrap.sh <target> --update --yes --tools=antigravity,claude" runs
Then each script is backed up to ".sdlc/.backup/<timestamp>/" and moved to ".sdlc/scripts/"
And each script preserves its local customizations while gaining tidy-aware 2-level root resolution, ".sdlc/" config lookups, and ".sdlc/scripts/" sibling paths (including "./boundaries.json" and "./sdlc-surface.json" in verify.sh)
And ".sdlc/scripts/check-artifacts.sh" replaces ".gemini/skills" and ".gemini/agents" in REQUIRED_DIRS with ".agents/skills" and ".agents/agents" without duplicates
And ".sdlc/scripts/check_agents_md.py" drops "GEMINI.md" and "CODEX.md" from PRIMARY_DIRECTIVES so Rule 8 passes
And every patched ".sh" script passes "bash -n" and every patched ".py" script passes "ast.parse"
And an upstream reference copy of each WARN+SKIP script is saved to ".sdlc/.backup/<timestamp>/upstream/.sdlc/scripts/<name>"
And "docs/INDEX.md" is regenerated after Phase C so its header matches ".sdlc/scripts/generate_docs_index.py"
And "make verify", "make audit", and "make check-bands" exit 0 in the target repository
And "verify.sh" executes tests in "<repo>/tests/" rather than silently skipping them from ".sdlc/"
```

#### Scenario 1.2: Already-broken v2.0.0 tidy repository self-heals on re-run
```gherkin
Given a repository whose ".sdlc/manifest.json" already records "layout": "tidy" but whose ".sdlc/scripts/verify.sh" and ".sdlc/scripts/check-control-bands.py" still compute single-parent ROOT_DIR=.. / parent.parent and whose "evals/manifest.json" still lists ".gemini/skills"
When "bootstrap.sh <target> --update --yes" runs
Then the updater patches the broken depth, config paths, and ".gemini/" scan_dirs in place after backup
And "make verify" and "make eval" exit 0
```

#### Scenario 1.3: Malformed or unparseable custom script fails safe without corrupting disk
```gherkin
Given a moved customized ".sdlc/scripts/verify.sh" whose patched output fails "bash -n" (or a ".py" script failing "ast.parse")
When Phase C attempts to patch it
Then the updater does not write invalid syntax to disk
And it records a "[MANUAL MIGRATION]" item pointing to ".sdlc/.backup/<timestamp>/upstream/.sdlc/scripts/<name>"
```

### Story 2: Clean Pre-Manifest Upgrades With Tier 3 Addons, Empty Dirs, and Legacy Docs

#### Scenario 2.1: Clean `10e955f` repo with `--with-eval-integrity` and `--with-live-gate` passes all gates immediately
```gherkin
Given an unmodified repository bootstrapped from release "10e955f" with "--with-eval-integrity --with-live-gate"
When "bootstrap.sh <target> --update --yes" runs without passing "--tools"
Then "evals/manifest.json" is recognized as structurally pristine, upgraded to ".agents/skills" and ".agents/agents" in anti_contamination.scan_dirs, and refreshed with the live SHA-256 of "evals/eval-config.json"
And ".sdlc/live-suites.json" invokes ".sdlc/scripts/check_docs_chain.py" and watches ".sdlc/scripts/*.py"
And ".sdlc/surface.json" tracks ".sdlc/scripts/" instead of "scripts/"
And "make verify", "make eval", "make audit", and "python3 .sdlc/scripts/verify_live_receipt.py --mint" all exit 0
```

#### Scenario 2.2: Customized `evals/eval-config.json` and `evals/manifest.json` stay locked and clean
```gherkin
Given a repository with a customized "evals/eval-config.json" and either an untouched or customized "evals/manifest.json" containing custom forbidden_tokens and scan_dirs [".gemini/skills", ".gemini/agents", "src"]
When "bootstrap.sh <target> --update --yes" runs
Then "evals/manifest.json" is backed up before any mutation, scan_dirs becomes [".agents/skills", ".agents/agents", "src"], custom forbidden_tokens are preserved, and dataset SHA-256 matches the customized "evals/eval-config.json"
And "make verify" and "make eval" exit 0
And a second consecutive "bootstrap.sh <target> --update --yes" classifies an untouched "evals/manifest.json" as UNCHANGED and a customized "evals/manifest.json" as WARN+SKIP (modified), both preserving customizations with zero disk writes and zero new backup directories
```

#### Scenario 2.3: Older repos lacking `docs/reviews/` or containing pre-YAML `001..NNN` docs upgrade cleanly
```gherkin
Given a repository bootstrapped from release "92c63bc" (no "README.md", missing "docs/reviews/") with custom "--name" and "--stack", or a pre-guard repo with un-front-mattered "docs/specs/001-foo.md" through "004-bar.md" (or "docs/reports/005-bar.md")
When "bootstrap.sh <target> --update --yes" runs
Then "PY_INSPECT" falls back to "GEMINI.md" headers when "README.md" is absent so untouched "GEMINI.md" is recognized and removed
And "docs/reviews/" is created automatically
And a newly created ".sdlc/guard.json" (or "sdlc-guard.json" under "--keep-layout") sets "legacy_max_number" to the highest pre-YAML numbered prefix across "docs/{intent,specs,plans,reviews,reports}/" instead of -1
And "check-artifacts.sh" and "check_docs_chain.py" exit 0
```

### Story 3: Pre-Manifest Tool Pruning (`DSH.md`, `.codex/`, `.github/agents/`)

#### Scenario 3.1: Untouched pre-manifest optional tool files do not auto-enable unused harnesses
```gherkin
Given a pre-manifest repository (such as "10e955f") containing untouched "DSH.md", "CODEX.md", ".cursorrules", and ".github/copilot-instructions.md"
When "bootstrap.sh <target> --update --yes" runs without "--tools"
Then ".sdlc/manifest.json" records "tools": ["antigravity", "claude"]
And "DSH.md", "CODEX.md", ".cursorrules", and ".github/copilot-instructions.md" are backed up and removed
And ".codex/agents/" and ".github/agents/" are NOT created
```

#### Scenario 3.2: Customized or explicitly selected optional tools are preserved
```gherkin
Given a pre-manifest repository where "DSH.md" was locally edited by the team
When "bootstrap.sh <target> --update --yes" runs without "--tools"
Then "dsh" is auto-detected and preserved in "tools", and the customized "DSH.md" is kept untouched
When a repo with a manifest listing "tools": ["antigravity", "claude", "dsh"] runs "bootstrap.sh <target> --update --yes"
Then "dsh" stays enabled unless overridden via "--tools=antigravity,claude"
```

### Story 4: Customized `.gitignore`, Hooks, CI, Evals, Directives, Dry-Run, Idempotency & Wrapper Flags

#### Scenario 4.1: Customized `.gitignore` updates legacy `.claude/*` block idempotently without clobbering user entries
```gherkin
Given a legacy repository whose ".gitignore" contains the old ".claude/* / !.claude/agents/ / !.claude/commands/" block (or a broken "!.claude/skills/" trailing-slash entry) plus custom user ignore lines
When "bootstrap.sh <target> --update --yes" runs
Then all custom user ignore lines remain intact
And the ".claude/*" block is normalized to "!.claude/skills" followed by "!.claude/agents" (no trailing slash, zero ".claude/commands" entries)
And ".sdlc/.backup/" is appended if missing
And "agent_surfaces.py check" exits 0 with zero Rule 2 or Rule 8 violations
And a second consecutive "--update --yes" reports zero rewrites on ".gitignore"
```

#### Scenario 4.2: Customized hooks, CI workflows, evals, `Makefile`, `.claude/settings.json`, and `AGENTS.md` migrate cleanly
```gherkin
Given a legacy repository with local edits in ".githooks/pre-commit", ".github/workflows/artifact-integrity.yml", ".github/workflows/ai-evals.yml", "evals/run_evals.py", "evals/eval-config.json", "Makefile", ".claude/settings.json", "docs/references/lessons.md", and "AGENTS.md"
When "bootstrap.sh <target> --update --yes" runs
Then each preserved file retains its local customizations while migrating "scripts/<sdlc>", "./boundaries.json", "./sdlc-surface.json", "./REVIEW.md", "sdlc-guard.json", ".gemini/{skills,agents,hooks.json}", and ".claude/agents/verifier.md"
And "docs/references/lessons.md" retains bootstrap TEXT_REWRITES (no "GEMINI.md"/"CODEX.md" and no duplicated ".agents/skills/")
And ".claude/settings.json" rewrites "scripts/agent_guard.py" -> ".sdlc/scripts/agent_guard.py" so Rule 6 passes (and an untouched manifest-baselined ".claude/settings.json" upgrades via PRISTINE_UPGRADE)
And non-SDLC files ("scripts/deploy.sh", "scripts/nested/job.py", ".github/workflows/ci.yml") remain untouched
And under "--keep-layout", ".githooks/*" and "evals/README.md" do NOT rewrite "scripts/" to ".sdlc/scripts/"
```

#### Scenario 4.3: Non-destructive `core.hooksPath`, exact `--dry-run` parity, strict idempotency, and `update-sdlc.sh` flags
```gherkin
Given a repository with "git config core.hooksPath .husky"
When "bootstrap.sh <target> --update --yes" runs without "--force"
Then "core.hooksPath" stays ".husky" and an advisory explains that local "make verify" expects ".githooks" (run "make init" or "--update --force" to switch)
When "--dry-run" runs on a legacy repository with customized scripts and configs
Then zero files, directories, backups, or git configs are modified on disk
And the "--dry-run" summary accurately classifies moved files as UPDATE / WARN+SKIP / SKIP (never falsely CREATE) and previews every planned Phase C "[REWRITE]" and "[MKDIR]"
When "--update --yes" runs a second consecutive time immediately after an update (even with customized SKIP or WARN+SKIP files)
Then zero files are modified (including ".sdlc/manifest.json") and zero new backup directories are created
When "update-sdlc.sh --from=<path> --with-eval-integrity --with-live-gate --stack=python --name=Demo --dry-run --yes" runs
Then it forwards all flags cleanly and exits 0
```

---

## 3. Architecture & Interface Contracts

### 3.1 System Architecture Diagram (Mermaid)

```mermaid
flowchart LR
    CLI["bootstrap.sh / update-sdlc.sh<br/>(CLI Flags + Setup Wizard)"]
    Corpus["BOOTSTRAP_TMP_DIR/sdlc_corpus.py<br/>(RELEASE_CORPUS_B64 + Structural Manifest Match)"]
    Inspect["PY_INSPECT<br/>(Layout, Name/Stack w/ GEMINI.md Fallback,<br/>Pre-Manifest Tool Inference, Tier 3 Flags)"]
    Stage["emit_sdlc_tree -> STAGING_DIR<br/>(Clean Upstream Reference Tree)"]

    subgraph UpdateEngine["run_safe_update (3-Phase + Post-Phase-C Pipeline)"]
        PhaseA["Phase A: Structural Migrations<br/>(Moves, Retired Removals, Tool Pruning)<br/>+ Virtual Map for --dry-run"]
        PhaseB["Phase B: Classification & Apply<br/>(CREATE / UPDATE / WARN+SKIP / SKIP,<br/>Empty Dirs, Guard Legacy Max, Conditional upstream/ Copies)"]
        PhaseC["Phase C: Invariant Patcher<br/>(Moved Scripts Depth/Paths, Hooks/CI/Evals,<br/>.gitignore, surface/live-suites, TEXT_REWRITES, Directives)"]
        Finalize["Post-Phase-C Finalizers<br/>(Backup + audit_eval_integrity, generate_docs_index,<br/>agent_surfaces sync/check, Idempotent Manifest Write)"]
        PhaseA --> PhaseB --> PhaseC --> Finalize
    end

    Backup[(".sdlc/.backup/&lt;UTC&gt;/<br/>(Idempotent Originals + upstream/)")]

    CLI --> Inspect
    Corpus --> Inspect
    Corpus --> UpdateEngine
    Inspect --> Stage --> UpdateEngine
    PhaseA --> Backup
    PhaseB --> Backup
    PhaseC --> Backup
    Finalize --> Backup
```

### 3.2 Sequence Diagram for Complex Flows (Mermaid)

```mermaid
sequenceDiagram
    autonumber
    actor Dev as "Maintainer"
    participant Boot as "bootstrap.sh --update"
    participant Inspect as "PY_INSPECT + sdlc_corpus.py"
    participant PhaseA as "Phase A: Moves/Removals"
    participant PhaseB as "Phase B: Classify/Apply"
    participant PhaseC as "Phase C: Invariant Patcher"
    participant Fin as "Post-Phase-C Finalizers"
    participant Disk as "Target Repo & .backup/"

    Dev->>Boot: Run bootstrap.sh <repo> --update [flags]
    Boot->>Boot: Create BOOTSTRAP_TMP_DIR (separate from STAGING_DIR) & write sdlc_corpus.py
    Boot->>Inspect: Extract layout, project_name/stack (manifest -> README -> GEMINI.md), Tier 3 flags, then tools
    alt Manifest lacks tools (pre-manifest repo)
        Inspect->>Inspect: Keep optional tool only if adapter dir exists OR legacy file fails known_upstream()
    end
    Boot->>Boot: Stage clean upstream tree into STAGING_DIR
    Boot->>PhaseA: Plan moves & removals; record virtual_moved / virtual_removed for --dry-run
    opt Not --dry-run
        PhaseA->>Disk: Backup pre-move originals (idempotent) & execute moves/removals
    end
    Boot->>PhaseB: Classify staged files via effective reader (structural UNCHANGED for evals/manifest.json)
    opt Not --dry-run
        PhaseB->>Disk: Create missing required dirs, apply CREATE/UPDATE, auto-set guard legacy_max_number
    end
    Boot->>PhaseC: Inspect preserved files (WARN+SKIP managed + SKIP user-owned) via effective reader
    loop Each preserved script, hook, workflow, eval, config, .gitignore, or directive
        PhaseC->>PhaseC: Apply TEXT_REWRITES then layout/retired-surface patch & validate (bash -n / ast.parse / json.loads)
        alt Valid patch differs from effective content
            PhaseC->>Disk: Backup & write patched file (or print [REWRITE] on --dry-run)
        else Validation fails
            PhaseC->>Boot: Keep original untouched & emit [MANUAL MIGRATION]
        end
    end
    opt Not --dry-run
        Fin->>Disk: Backup & run audit_eval_integrity --update-manifest if eval-config or eval-manifest changed
        Fin->>Disk: Save upstream/ copies ONLY if run mutated files OR no existing backup matches src_sha
        Fin->>Disk: Run agent_surfaces sync & generate_docs_index (using post-Phase-C scripts)
        Fin->>Disk: Update .sdlc/manifest.json ONLY if non-timestamp fields changed or mutations occurred
        Fin->>Disk: Run agent_surfaces check & print summary
    end
    Boot-->>Dev: Print Update Summary, advisories, and any manual items
```

### 3.3 Interface Contracts (Zero-Decision Rules)

#### 1. Shared Release Corpus (`BOOTSTRAP_TMP_DIR/sdlc_corpus.py`) & Structural Matching
- Create `BOOTSTRAP_TMP_DIR="$(mktemp -d)"` before `PY_INSPECT` (strictly separate from `STAGING_DIR` so `os.walk(staging)` never sees it) and remove both `BOOTSTRAP_TMP_DIR` and `STAGING_DIR` inside `cleanup_staging()` on `EXIT`.
- `write_corpus_module()` writes `${BOOTSTRAP_TMP_DIR}/sdlc_corpus.py` exporting:
  - `RELEASE_CORPUS_B64`, `LAYOUT_TOKEN_VALUES`, `CORPUS_KEYS`
  - `sha256_bytes(data: bytes) -> str`
  - `normalize_eval_manifest(data: bytes) -> str | None`: parses JSON, replaces each `datasets[i]["sha256"]` with `"@SHA256@"`, returns `json.dumps(obj, sort_keys=True)`.
  - `known_upstream(rel: str, data: bytes, *, project_name: str, stack: str) -> bool`: checks verbatim SHA-256, structural normalized SHA-256 (for `evals/manifest.json`), and template match against `LAYOUT_TOKEN_VALUES` + `(project_name, stack)`.
- In `PY_INSPECT`: extract `project_name` and `stack` BEFORE `tools_csv` detection. When `README.md` is absent (e.g., `92c63bc`), fall back to reading `Project: **<name>**` and `Stack: **<stack>**` from `GEMINI.md` (if present).

#### 2. Pre-Manifest Tool Detection (`PY_INSPECT`) & Setup Wizard
- When `.sdlc/manifest.json` has a non-empty `tools` array: use it verbatim (unless `--tools=...` CLI flag overrides it).
- When no manifest `tools` array exists (pre-manifest repo) and `--tools` was not passed:
  - Base tools: `["antigravity", "claude"]`.
  - Add `"codex"` only if `(root / ".codex" / "agents").is_dir()` OR (`(root / "CODEX.md").is_file()` and NOT `known_upstream("CODEX.md", data, ...)`).
  - Add `"dsh"` only if `(root / "DSH.md").is_file()` and NOT `known_upstream("DSH.md", data, ...)`.
  - Add `"cursor"` only if (`(root / ".cursorrules").is_file()` and NOT `known_upstream(".cursorrules", data, ...)`) OR (`(root / ".cursor" / "rules" / "sdlc.mdc").is_file()` and NOT `known_upstream(".cursor/rules/sdlc.mdc", data, ...)`).
  - Add `"copilot"` only if `(root / ".github" / "agents").is_dir()` OR (`(root / ".github" / "copilot-instructions.md").is_file()` and NOT `known_upstream(".github/copilot-instructions.md", data, ...)`).
- Wizard:
  - In `wiz_ask` (`tools)` case): invoke `compute_migration_summary` whenever `$csv != $before`.
  - Retain the `"Old Gemini-era files"` row label in `wiz_render` (preserving `tests/integration/test_bootstrap_e2e.py:968`).
  - Under `SDLC_MIGRATION_SUMMARY_ONLY=1` (when `staging` is `"/nonexistent-staging"`): run Phase A planning plus a staging-free Phase C preview over files that are `user-owned` (not `pristine_upgrade`) or managed files that fail `baseline_sha` / `known_upstream()`, reporting exact `MOVE`, `REMOVE`, `REWRITE`, and `MANUAL` counts without reading `staging`.

#### 3. Virtual Path Map (`--dry-run` Parity), Idempotent Backups & Strict Second-Run Idempotency
- **Virtual path map**: Phase A records `virtual_moved[dst_rel] = src_rel` for each planned `MOVE` and `virtual_removed.add(rel)` for each planned `REMOVE`. Helpers `_effective_path(rel)`, `_exists_effective(rel)`, `_read_effective_bytes(rel)` consult `virtual_removed`/`virtual_moved` when `dry_run=True` and read `target / rel` directly when `dry_run=False`. Both Phase B and Phase C use these helpers so `--dry-run` produces identical classifications, JSON missing-key advisories, and `[REWRITE]` / `[MKDIR]` previews while making zero disk writes.
- **Idempotent `_backup(rel)`**: If `(backup_dir / rel)` already exists from an earlier phase in the same run (e.g., Phase A moved `src -> dst` and backed up `src`), skip overwriting it; when backing up a post-move `dst_rel` whose original `src_rel` was already backed up in Phase A, skip duplicate backup so `.sdlc/.backup/<ts>/` always holds the pristine pre-update state.
- **Conditional `upstream/` copies**: Save `.sdlc/.backup/<ts>/upstream/<rel>` for skipped `PRISTINE_UPGRADE` files and `WARN+SKIP (modified)` managed files ONLY when (a) this run made at least one disk mutation OR (b) no existing `.sdlc/.backup/*/upstream/<rel>` already has `sha256 == src_sha`. When an identical upstream snapshot already exists in a prior backup on a no-op re-run, omit creating a new backup directory.
- **Idempotent `.sdlc/manifest.json`**: Compare `updated_manifest` (excluding `updated_at`) against the existing `.sdlc/manifest.json` on disk (excluding `updated_at`). If equal and zero mutations occurred in this run, skip writing `.sdlc/manifest.json`.
- **Structural `evals/manifest.json` `UNCHANGED`**: In Phase B, classify `evals/manifest.json` as `UNCHANGED` when `dst_sha == src_sha` OR (`normalize_eval_manifest(dst_bytes) is not None and normalize_eval_manifest(dst_bytes) == normalize_eval_manifest(src_bytes)`). In Phase B, set `eval_manifest_changed = True` whenever `evals/manifest.json` is `CREATE`d or `UPDATE`d (so `audit_eval_integrity.py --update-manifest` refreshes its digest even when `evals/eval-config.json` was locally customized).

#### 4. Fixed `LAYOUT_PATH_RULES` Regexes
Replace `(?<![\w./-])` with `(?:(?<=\./)|(?<![\w./-]))` on all 6 config/REVIEW rules so `./boundaries.json`, `./sdlc-surface.json`, `./sdlc-guard.json`, `./bands.yaml`, `./live-suites.json`, and `./REVIEW.md` match while `.sdlc/*`, `docs/REVIEW.md`, and `subdir/foo.json` never double-prefix:
```python
LAYOUT_PATH_RULES = [
    (re.compile(r"(?<!\.sdlc/)(?<!sdlc/)(?<![\w.-])scripts/(?=(?:" + _script_alt + r")\b)"), ".sdlc/scripts/"),
    (re.compile(r"(?:(?<=\./)|(?<![\w./-]))sdlc-guard\.json"), ".sdlc/guard.json"),
    (re.compile(r"(?:(?<=\./)|(?<![\w./-]))sdlc-surface\.json"), ".sdlc/surface.json"),
    (re.compile(r"(?:(?<=\./)|(?<![\w./-]))boundaries\.json"), ".sdlc/boundaries.json"),
    (re.compile(r"(?:(?<=\./)|(?<![\w./-]))bands\.yaml"), ".sdlc/bands.yaml"),
    (re.compile(r"(?:(?<=\./)|(?<![\w./-]))live-suites\.json"), ".sdlc/live-suites.json"),
    (re.compile(r"(?:(?<=\./)|(?<![\w./-]))REVIEW\.md"), "docs/REVIEW.md"),
]
```

#### 5. Phase C Deterministic Patching Rules (Preserved `WARN+SKIP` and `SKIP (user-owned)` Files)
Phase C runs ONLY on files NOT replaced by upstream in Phase B, applies tidy-state invariants whenever `layout == "tidy"` (enabling both `legacy -> tidy` and `tidy -> tidy` self-healing), and applies retired-surface invariants in both `tidy` and `legacy` (`--keep-layout`) layouts.

1. **Preserved Bash scripts in `.sdlc/scripts/*.sh`** (`layout == "tidy"`):
   - Replace unguarded `ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"` or unguarded `ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"` (when `SCRIPT_DIR}/../..` is absent) with the tidy-aware 2-level `SCRIPT_DIR` + `if/else` `ROOT_DIR` block.
   - Apply `LAYOUT_PATH_RULES`.
   - In `verify.sh`: expand `for script in scripts/*.sh` -> `for script in .sdlc/scripts/*.sh scripts/*.sh` and `for pyfile in scripts/*.py` -> `for pyfile in .sdlc/scripts/*.py scripts/*.py`.
   - In `check-artifacts.sh`: inside `REQUIRED_DIRS=(...)`, replace `".gemini/skills"` -> `".agents/skills"` and `".gemini/agents"` -> `".agents/agents"`, deduplicating repeated tokens while preserving custom dirs.
   - Validate via `bash -n` on a temp file before writing; on failure keep original and append `[MANUAL MIGRATION]`.

2. **Preserved Python scripts in `.sdlc/scripts/*.py`** (`layout == "tidy"`):
   - When `_resolve_repo_root`, `_resolve_default_root`, `_default_repo_root`, and `.parent.parent.parent` are all absent: replace `pathlib.Path(__file__).resolve().parent.parent` with `((lambda _p: _p.parent.parent if _p.name == "scripts" and _p.parent.name == ".sdlc" else _p.parent)(pathlib.Path(__file__).resolve().parent))` (and equivalent for bare `Path(__file__).resolve().parent.parent`).
   - Apply per-config path rewrites using exact per-config guards (never a generic `".sdlc" not in text` check):
     - If `'/ ".sdlc" / "bands.yaml"' not in text` and `".sdlc/bands.yaml" not in text`: replace `/ "bands.yaml"` -> `/ ".sdlc" / "bands.yaml"`.
     - If `'/ ".sdlc" / "surface.json"' not in text` and `".sdlc/surface.json" not in text`: replace `/ "sdlc-surface.json"` -> `/ ".sdlc" / "surface.json"`.
     - If `'/ ".sdlc" / "guard.json"' not in text` and `".sdlc/guard.json" not in text`: replace `/ "sdlc-guard.json"` -> `/ ".sdlc" / "guard.json"`.
     - If `'/ ".sdlc" / "boundaries.json"' not in text` and `".sdlc/boundaries.json" not in text`: replace `/ "boundaries.json"` -> `/ ".sdlc" / "boundaries.json"` and `default="boundaries.json"` -> `default=".sdlc/boundaries.json"`.
     - If `'/ ".sdlc" / "live-suites.json"' not in text` and `".sdlc/live-suites.json" not in text`: replace `/ "live-suites.json"` -> `/ ".sdlc" / "live-suites.json"` and `default="live-suites.json"` -> `default=".sdlc/live-suites.json"`.
   - Apply only the `scripts/<sdlc>` -> `.sdlc/scripts/<sdlc>` rule from `LAYOUT_PATH_RULES` (never apply the config/`REVIEW.md` rules to `.py` files, because config paths are handled by the per-config guards above and generic config regexes would corrupt `/ ".sdlc" / "bands.yaml"` into `/ ".sdlc" / ".sdlc/bands.yaml"`).
   - In `check_agents_md.py`: if `PRIMARY_DIRECTIVES` contains `"GEMINI.md"` or `"CODEX.md"`, rewrite that tuple assignment to `PRIMARY_DIRECTIVES = ("AGENTS.md", "CLAUDE.md", "DSH.md")`.
   - Validate via `ast.parse()` before writing; on failure keep original and append `[MANUAL MIGRATION]`.

3. **Preserved Hooks, Workflows, and Evals**:
   - `.githooks/pre-commit`, `.githooks/pre-push`: apply `LAYOUT_PATH_RULES` **only when `layout == "tidy"`**, validate with `bash -n`.
   - `.claude/settings.json`, `.agents/hooks.json`: apply `LAYOUT_PATH_RULES` **only when `layout == "tidy"`**, validate with `json.loads()`.
   - `.github/workflows/{artifact-integrity,ai-evals,ai-pr-review}.yml`:
     - Apply `LAYOUT_PATH_RULES` when `layout == "tidy"`.
     - Remove ` .gemini` from `git grep ... -- .claude .gemini .agents docs`.
     - In `ai-evals.yml`: for inline flow lists (`paths: [...]`), parse comma-separated quoted tokens, map `'GEMINI.md'`/`"GEMINI.md"` -> `'AGENTS.md'`, `'.gemini/**'`/`".gemini/**"` -> `'.agents/**'`, and `'REVIEW.md'`/`"REVIEW.md"` -> `'docs/REVIEW.md'` (when `layout == "tidy"`), preserving order and removing duplicates; for YAML block lists (`- '...'` lines), apply the same mapping and drop duplicate consecutive/existing list entries.
   - `evals/run_evals.py`:
     - When `layout == "tidy"`, apply `LAYOUT_PATH_RULES` and if `".sdlc"` fallback is absent for `script_name`, replace `root_dir / "scripts" / script_name` with `(root_dir / ".sdlc" / "scripts" / script_name if (root_dir / ".sdlc" / "scripts" / script_name).is_file() else root_dir / "scripts" / script_name)`.
     - Replace `"GEMINI.md"` -> `"AGENTS.md"`.
     - Validate via `ast.parse()`.
   - `evals/eval-config.json`: apply `LAYOUT_PATH_RULES` (when `layout == "tidy"`) and `.gemini/{skills,agents}` -> `.agents/{skills,agents}`, validate via `json.loads()`, set `eval_cfg_changed = True`.
   - `evals/manifest.json`: parse JSON; in `anti_contamination.scan_dirs`, map `".gemini/skills"` -> `".agents/skills"` and `".gemini/agents"` -> `".agents/agents"` (preserving order, custom entries, and deduplicating); set `eval_manifest_changed = True`.
   - `evals/README.md`: apply `LAYOUT_PATH_RULES` **only when `layout == "tidy"`** and `.gemini/{skills,agents}` -> `.agents/{skills,agents}`.

4. **User-Owned JSON Configs (`guard.json`, `surface.json`, `live-suites.json`)**:
   - Compute `has_non_sdlc_scripts` recursively via `rglob("*")` under `target / "scripts"` (ignoring `__pycache__` and any file planned for Phase A move/removal): `True` if any non-SDLC file remains under `scripts/`. Compute `has_non_sdlc_py_scripts` identically for `*.py` files.
   - Guard config (`.sdlc/guard.json` or `sdlc-guard.json`):
     - When freshly `CREATE`d during `--update`, scan `docs/{intent,specs,plans,reviews,reports}/` for `[0-9][0-9][0-9]-*.md` lacking YAML front matter (`---`); if any exist, set `"legacy_max_number"` to the maximum integer prefix found.
     - When `layout == "tidy"`, ensure `".sdlc/scripts/"` is in `code_prefixes` when `"scripts/"` is present, and rewrite moved paths in `protected_paths`.
   - `.sdlc/surface.json` (`layout == "tidy"`): parse JSON; rewrite moved paths in `registry_triggers`; in `surface_dir_triggers`, for any entry with `"path": "scripts/"` when `".sdlc/scripts/"` is not already present, replace `"path"` with `".sdlc/scripts/"` if `not has_non_sdlc_scripts`, otherwise append `{"path": ".sdlc/scripts/", "section": entry["section"]}`.
   - `.sdlc/live-suites.json` (`layout == "tidy"`): parse JSON; rewrite `scripts/<sdlc>` -> `.sdlc/scripts/<sdlc>` in every suite's `command` and `dependency_globs`; for `"scripts/*.py"` in `dependency_globs` when `".sdlc/scripts/*.py"` is absent, replace with `".sdlc/scripts/*.py"` if `not has_non_sdlc_py_scripts`, otherwise append `".sdlc/scripts/*.py"`.

5. **User-Owned `.gitignore`, Directives, and Living Docs**:
   - `PRISTINE_UPGRADE`: `{"AGENTS.md", "CLAUDE.md", "DSH.md", "README.md", "Makefile", ".gitignore", ".claude/settings.json", ".agents/hooks.json"}`.
   - `.gitignore` (when `SKIP (user-owned)`):
     - If `.claude/*` is present, remove all lines matching `^\s*!\.claude/(commands|agents|skills)(/.*)?$` and insert `!.claude/skills` followed by `!.claude/agents` immediately after `!.claude/settings.json` (or `.claude/*` if `!.claude/settings.json` is absent).
     - If `.sdlc/.backup/` is absent, append `# SDLC updater backups\n.sdlc/.backup/\n`.
     - Write ONLY if normalized text differs from current text (strictly idempotent on Run 2).
   - `Makefile` (when `SKIP (user-owned)` and `layout == "tidy"`): apply `LAYOUT_PATH_RULES`, plus `SDLC_SCRIPTS ?= scripts` / `SDLC_SCRIPTS = scripts` -> `.sdlc/scripts`, `BOUNDARIES_CFG ?= boundaries.json` -> `.sdlc/boundaries.json`, `SURFACE_CFG ?= sdlc-surface.json` -> `.sdlc/surface.json`.
   - Living docs and directives (`AGENTS.md`, `CLAUDE.md`, `DSH.md`, `README.md`, `docs/FEATURE-MAP.md`, `docs/REVIEW.md`, `docs/plans/00-ROADMAP.md`, `docs/references/lessons.md`, `docs/references/operational-recipes.md`):
     - First apply existing `TEXT_REWRITES` (`docs/references/lessons.md`, `docs/FEATURE-MAP.md`) so compound sentences such as `` `.gemini/skills/` + `.agents/skills/` `` collapse cleanly instead of duplicating.
     - Then apply `LAYOUT_PATH_RULES` (when `layout == "tidy"`) and retired-surface path rewrites (`.gemini/skills/` -> `.agents/skills/`, `.gemini/agents/` -> `.agents/agents/`, `.gemini/hooks.json` -> `.agents/hooks.json`, `.claude/agents/verifier.md` -> `.agents/agents/verifier.md`).
     - Emit `[MANUAL MIGRATION]` if customized `CLAUDE.md` lacks `@AGENTS.md`, or customized `AGENTS.md` lacks `## SDLC Trigger Matrix`.

#### 6. Post-Phase-C Finalizers, Required Dirs, `core.hooksPath` & `update-sdlc.sh`
- **Required directories**: Create missing required directories (`docs/intent`, `docs/specs`, `docs/plans`, `docs/reviews`, `docs/templates`, `docs/references`, `evals`, `.sdlc`, `${SDLC_SCRIPTS_REL}`, `.githooks`, `.claude`, `.agents/skills`, `.agents/agents`, `.github/workflows`) in Phase B (previewed as `[MKDIR]` under `--dry-run`).
- **Finalizer order (strictly AFTER Phase C)**:
  1. If `(eval_cfg_changed or eval_manifest_changed)` and `(target / "evals" / "manifest.json").is_file()`: call `_backup("evals/manifest.json")`, then run `audit_eval_integrity.py --repo <target> --update-manifest`.
  2. Save conditional `upstream/` snapshots under `.sdlc/.backup/<ts>/upstream/`.
  3. Run `agent_surfaces.py sync --root <target> --tools <sync_tools>`.
  4. Stamp freshly created `docs/FEATURE-MAP.md` (`0000000` -> short `HEAD`).
  5. Run `generate_docs_index.py --repo <target>` (create if absent or regenerate if `--check` fails, using the post-Phase-C script).
  6. Configure `core.hooksPath`: if unset (`""`) or `force=True`, set `.githooks`; if already set to a different non-empty value (e.g. `.husky`) without `--force`, leave unchanged and print `[ADVISORY] git core.hooksPath is '<val>' (preserved; local 'make verify' expects '.githooks' — run 'make init' or '--update --force' to switch).`
  7. Write `.sdlc/manifest.json` ONLY if non-timestamp fields differ from disk or mutations occurred (recording final on-disk SHA-256 for `evals/manifest.json` only when its Phase B action was `CREATE`, `UPDATE`, or `UNCHANGED`; never overwrite the manifest baseline on `WARN+SKIP`).
  8. Run `agent_surfaces.py check --root <target>`.
- **`scripts/update-sdlc.sh`** (and embedded copy in `bootstrap.sh`): forward `--with-eval-integrity`, `--with-live-gate`, `--stack=*`, `--name=*`; add `scripts/update-sdlc.sh` to `_parity_set()` in `tests/unit/test_bootstrap_embed_parity.py`.
- **`RELEASE_CORPUS_B64`**: Rebuild from git history through `main @ d85bc47` including `scripts/update-sdlc.sh`, `92c63bc` `GEMINI.md`, and structural `evals/manifest.json` hashes.

---

## 4. Alternatives Considered & Trade-Offs

1. **Leave Customized Scripts in Root `scripts/` Instead of Moving Them to `.sdlc/scripts/`**:
   - *Rejected by author*: Splits SDLC scripts across two directories (`scripts/` and `.sdlc/scripts/`), breaking `Makefile` (`SDLC_SCRIPTS=.sdlc/scripts`), `verify.sh` (`SDLC_SCRIPTS_DIR=./.sdlc/scripts`), `.githooks/pre-commit`, and `agent_guard.py` (which prioritizes `.sdlc/scripts/` when the directory exists). Patching moved customized scripts with syntax verification keeps a single consistent layout without discarding user edits.
2. **Force-Overwrite All Moved Scripts During `legacy -> tidy` Migration**:
   - *Rejected by author*: Violates the core non-destructive updater contract by silently discarding team customizations in `verify.sh` (custom pytest/npm/go commands), `check-control-bands.py` (custom metrics), or `check-artifacts.sh` (custom required directories).
3. **Require Users to Manually Pass `--tools=antigravity,claude` on Every Pre-Manifest Upgrade**:
   - *Rejected by author*: Most pre-`2219d1b` adopters never opted into DSH, Codex, Cursor, or Copilot; generating 8 new files under `.codex/agents/` and `.github/agents/` and leaving `DSH.md` behind violates the tidy-root promise and forces manual cleanup.

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Impact | Mitigation |
| :--- | :--- | :--- |
| Regex patch on a heavily customized script produces invalid Bash or Python syntax | Breaks `make verify` or runtime gates | Run `bash -n` (for `.sh`), `ast.parse()` (for `.py`), and `json.loads()` (for `.json`) on every candidate rewrite before writing; on failure keep original untouched and emit `[MANUAL MIGRATION]` |
| Rewriting a managed file before `known_upstream()` runs | Downgrades pristine upstream files from `UPDATE` to `WARN+SKIP` | Enforce strict 3-phase order: Phase B classifies against pre-patch bytes; Phase C runs strictly on files not replaced in Phase B |
| Backing up an already-moved or already-patched file overwrites the true pre-migration original in `.sdlc/.backup/<ts>/` | Loss of clean rollback snapshot | Make `_backup(rel)` idempotent per run and skip re-backing up post-move destinations whose pre-move original was already backed up in Phase A |
| Pre-manifest repo user genuinely used untouched `DSH.md` | `DSH.md` removed by default on `--update` | Backed up to `.sdlc/.backup/<ts>/DSH.md`, previewed in wizard and `--dry-run`, and restorable via `--tools=dsh` |
| Preserving custom `core.hooksPath` (e.g. `.husky`) conflicts with `verify.sh`'s `core.hooksPath == ".githooks"` check | Local `make verify` exits 1 until hooks path is reconciled | Emit explicit `[ADVISORY]` explaining the conflict and remediation (`make init` or `--update --force`) instead of silently breaking the user's existing hook manager |
| Shared corpus temp file leaks or gets copied into target repo | Temp clutter or unwanted file installed in repo root | Store `sdlc_corpus.py` in dedicated `BOOTSTRAP_TMP_DIR` separate from `STAGING_DIR`, removed by `trap cleanup_staging EXIT` |

---

## 6. Policy, Security & Quality Constraints

- [ ] **Fail-Closed Without Data Loss**: Zero writes in `--dry-run`; every mutated or removed file (including `evals/manifest.json` before `--update-manifest`) backed up to `.sdlc/.backup/<ts>/` first; invalid patched syntax never written.
- [ ] **Strict Idempotency**: Second consecutive `--update --yes` writes zero files (including `.sdlc/manifest.json`) and creates zero new backup directories.
- [ ] **Bash 3.2 & Pure Python 3.14 Stdlib**: Pass `/bin/bash -n` with zero Bash 4+ constructs and zero third-party Python imports.
- [ ] **Dual-Copy & Embed Parity**: `cmp -s bootstrap.sh scripts/bootstrap.sh` exits 0; `tests/unit/test_bootstrap_embed_parity.py` (including `scripts/update-sdlc.sh`) passes.
- [ ] **Zero Workstation Paths or Secrets**: All tests use `tempfile.TemporaryDirectory()` and repo-relative paths.

---

## 7. Adversarial Review & Sign-Off

- **Spec Gate Verdict**: [x] Bounded 2-pass `adversarial-review` completed (Pass 1: 15 findings resolved; Pass 2 Churn Halt: 2 narrow fixes applied, escalated to maintainer for final sign-off)
- **Sign-off**: [x] Approved by Maintainer on 2026-12-04 (`status: draft` -> `status: approved`)
- **Ready for Stage 2b (Plan)**: `docs/plans/2026-12-04-smooth-bootstrap-update-plan.md`
