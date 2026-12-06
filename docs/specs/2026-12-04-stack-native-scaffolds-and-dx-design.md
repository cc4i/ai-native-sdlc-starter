---
slug: stack-native-scaffolds-and-dx
kind: spec
status: approved
approved_by: Maintainer
approved_on: 2026-12-05
date: 2026-12-04
owner: architect
parent: docs/intent/2026-12-04-stack-native-scaffolds-and-dx-intent.md
---

# Design Spec: Stack-Native Scaffolds and Developer Experience

---

## 1. Overview & Scope

Phase 4 delivers stack-native bootstrap templates across five stacks (`python`, `typescript`, `go`, `rust`, `generic`), generalizes change-scoped test selection, upgrades shortcut (`TODO`/`FIXME`) scanning to a diff-scoped gate, wires `mypy` and `scripts/mypy_ratchet.py` into root verification and CI, adds a read-only `make doctor` diagnostic tool (`scripts/sdlc_doctor.py`), and ships standard repository hygiene files.

### Premise Verification Against Base Commit `21238de`

Every item in scope was verified directly against `21238de`:

| Scope Item | Premise Verified at `21238de` | Spec Adjustment |
| :--- | :--- | :--- |
| **a. Stack scaffolds & `clean:`** | `template.sh` detects `typescript`, `python`, `go`, `rust`, `generic`, yet emits one generic `Makefile`, `verify.sh`, and `sdlc-ci.yml`. Bootstrapped `Makefile` lists `clean` in `.PHONY` with **no `clean:` target**. Root `Makefile` **already has `clean:`** (removing `.pytest_cache .venv .uv_cache __pycache__ *.pyc`), though it misses nested caches and deletes `.venv`. | Keep/refine root `clean:` to clear build/test/lint/type caches without deleting `.venv`; add real stack-native `clean:` targets plus stack-native `test`/`lint`/`format`/`verify`/`sdlc-ci` across all 5 stacks. Validate `--stack=`. |
| **b. `check_affected_tests.py`** | Hardcodes `src/` in `discover_python_tests` and `discover_ts_tests`, ignores `.sdlc/guard.json` / `sdlc-guard.json` `code_prefixes`, has no Go/Rust routing, and always invokes `uv run pytest` with no `unittest` fallback. | Load `code_prefixes` from guard config (preserve `src_dir=` default arg compatibility), expand JS/TS workspace discovery, add Go package & Rust crate target mapping, add `unittest` fallback. |
| **c. Diff `TODO`/`FIXME` gate** | Root `scripts/verify.sh` warns-only (`grep -rnE "(TODO\|FIXME):" src/`). `tests/unit/test_verify_harness.py` copies ONLY `scripts/verify.sh` into an empty `git init` repo (`HEAD` absent) and expects exit `0`. Root `.github/workflows/ci.yml` already sets `actions/checkout@v7` with `fetch-depth: 0` on `verify`, whereas shallow local/downstream clones may lack base history. | Implement pure-stdlib `scripts/check_todos.py` (`verbatim` embed), guard invocation in `verify.sh` with `-f` check, use Python `tokenize` + comment-delimiter rules to eliminate string/regex false positives, and support shallow/empty-repo fallback cleanly. |
| **d. `mypy` + `mypy_ratchet.py`** | `scripts/mypy_ratchet.py` already exists and is Python 3.9+ compatible; `pyproject.toml` has no `mypy` dependency or `[tool.mypy]`. `mypy` is **not installed** in local `.venv` or `uv.lock` at `21238de`, so live error count is unmeasured at spec time. | Add `mypy` to dev dependencies and `[tool.mypy]` (`python_version = "3.14"` to satisfy `check_agents_md.py`), exclude `scripts/bootstrap/templates/` to avoid duplicate module collisions, generate real `mypy-baseline.json` in Stage 3 after `uv sync`, and handle `mypy` exit `1` vs `2` cleanly under `set -euo pipefail`. |
| **e. `sdlc_doctor.py`** | No diagnostic script or `make doctor` target exists yet. | Build pure-stdlib Python 3.9+ read-only `scripts/sdlc_doctor.py`, wire `make doctor` in root and bootstrapped `Makefile`s, ship `verbatim` via `embeds.json`. |
| **f. Hygiene files** | No `LICENSE`, `SECURITY.md`, `CODEOWNERS`, or `.editorconfig` exist; `pyproject.toml` names `Antigravity Team` (`sdlc@antigravity.ai`) with no `license` field. `test_bootstrap_e2e.py` requires tidy non-dot root files to equal exact `["AGENTS.md", "CLAUDE.md", "Makefile", "README.md"]`. | Keep `LICENSE`, `SECURITY.md`, `.github/CODEOWNERS` starter-only; ship `.editorconfig` (a dotfile, preserving tidy non-dot root invariant) in both starter and downstream bootstraps as `user_owned`. |

### In Scope

1. Stack-native `Makefile.<stack>`, `verify.<stack>.sh`, and `sdlc-ci.<stack>.yml` templates for `python`, `typescript`, `go`, `rust`, `generic`; strict `--stack` CLI validation; multi-variant corpus upgrade support (`{"hashes", "templates"}` in `corpus.json`) for `--update`; `.editorconfig` `user_owned` tracking; and updated starter/bootstrapped `clean:` targets.
2. Generalized `scripts/check_affected_tests.py` supporting `code_prefixes`, expanded TS/JS workspaces, Go/Rust test target mapping, and `unittest` fallback.
3. Stdlib `scripts/check_todos.py` diff-scoped `TODO` / `FIXME` gate integrated into root `scripts/verify.sh` and all 5 stack `verify.<stack>.sh` scripts.
4. `mypy` dev dependency + `[tool.mypy]` in `pyproject.toml`, generated `mypy-baseline.json`, and root `Makefile` / `scripts/verify.sh` / `.github/workflows/ci.yml` enforcement via `scripts/mypy_ratchet.py`.
5. Pure-stdlib read-only `scripts/sdlc_doctor.py` (`make doctor`) shipped in both starter and bootstrapped repositories.
6. `LICENSE`, `SECURITY.md`, `.github/CODEOWNERS`, and `.editorconfig` (plus `.editorconfig` downstream embed).

### Out of Scope

- Refactoring existing `src/` or `scripts/` type annotations solely to reach zero `mypy` baseline errors.
- Language stacks beyond `python`, `typescript`, `go`, `rust`, and `generic`.
- Auto-remediation (`--fix`) inside `sdlc_doctor.py` or automated installation of missing OS packages.
- Changing Phase 1–3 review severities, approval stamps, or `check-control-bands.py` metrics.

---

## 2. User Stories & Acceptance Criteria

### 2.1 Stack-Native Scaffolds & `clean` Targets

```gherkin
Feature: Stack-native bootstrap scaffolds and clean targets
  Scenario: Valid explicit stack bootstraps native Makefile, verify.sh, and sdlc-ci.yml
    Given an empty repository directory
    When the user runs bootstrap.sh targeting that directory with --stack=typescript --with-ci
    Then the generated Makefile defines TypeScript clean, lint, test, and format targets alongside SDLC targets
    And .sdlc/scripts/verify.sh contains TypeScript verification checks without Go or Rust checks
    And .github/workflows/sdlc-ci.yml preserves the two required SDLC job names and configures Node.js setup
    And running make verify and make clean exits 0 even before package.json exists

  Scenario: Unsupported stack value is rejected before touching disk
    Given a target path for bootstrap
    When the user runs bootstrap.sh with --stack=ruby
    Then bootstrap.sh prints an explicit error listing python, typescript, go, rust, and generic to stderr
    And bootstrap.sh exits 1 without creating files in the target directory

  Scenario: Existing repo auto-detects stack and upgrades unmodified stack templates cleanly
    Given an existing Go repository with go.mod previously bootstrapped with SDLC templates
    When an unmodified Makefile matches a known corpus variant and the user runs bootstrap.sh --update
    Then bootstrap.sh detects or preserves stack "go" from .sdlc/manifest.json
    And bootstrap.sh upgrades Makefile, .sdlc/scripts/verify.sh, and .github/workflows/sdlc-ci.yml to the Go templates
    And locally modified Makefile files are preserved untouched unless --force is passed
```

### 2.2 Generalized `scripts/check_affected_tests.py`

```gherkin
Feature: Multi-prefix and multi-stack affected test discovery with unittest fallback
  Scenario: Python discovery uses configured code_prefixes beyond src/
    Given sdlc-guard.json defines code_prefixes including "app/" and "scripts/"
    And app/billing.py defines calculate_total which tests/unit/test_billing.py imports
    When scripts/check_affected_tests.py runs against a diff touching app/billing.py
    Then tests/unit/test_billing.py is returned in the affected Python tests list

  Scenario: Python runner falls back to unittest when uv and pytest are unavailable
    Given affected Python tests are discovered and neither uv nor pytest is available
    When scripts/check_affected_tests.py --run executes
    Then it logs a fallback notice and invokes python3 -m unittest on the discovered test targets
    And exits with the unittest process exit code

  Scenario: Go and Rust source changes map to native package or crate test targets
    Given changed files include internal/auth/token.go in a Go repo or crates/core/src/lib.rs in a Rust workspace
    When scripts/check_affected_tests.py inspects the diff
    Then Go changes report package target "./internal/auth" and Rust changes report crate target "core"
```

### 2.3 Diff-Scoped `TODO` / `FIXME` Gate

```gherkin
Feature: Diff-scoped TODO and FIXME gate in verification
  Scenario: New TODO comment on added code line fails verification
    Given a modified Python file in code_prefixes adds "# TODO: finish validation"
    When scripts/check_todos.py and verify.sh run
    Then check_todos.py reports the file, line number, and offending TODO line
    And exits 1 so verify.sh fails

  Scenario: String literals, regex definitions, docs, tests, and pre-existing lines do not fail
    Given a changed Python script defines pattern = r"(TODO|FIXME):" inside a string literal
    And docs/notes.md adds "TODO: expand examples"
    And tests/unit/test_todos.py contains fixture "# TODO: synthetic"
    And an unmodified earlier line in src/cli.py already contains "# TODO: legacy"
    When scripts/check_todos.py runs
    Then it reports zero violations and exits 0

  Scenario: Inline opt-out and shallow-history fallback prevent false blocks
    Given a changed Go file adds "// TODO: upstream bug (sdlc:allow-todo)"
    Or a repository has a shallow single-commit history with no origin/main or HEAD~1 and a clean working tree
    When scripts/check_todos.py runs
    Then it exits 0 without failing on shallow history or explicit sdlc:allow-todo lines
```

### 2.4 `mypy` Dev Dependency & `scripts/mypy_ratchet.py`

```gherkin
Feature: Baseline-ratcheted static type checking in root verification and CI
  Scenario: Type error count within baseline ceiling passes root verification
    Given pyproject.toml defines mypy in dev dependencies and [tool.mypy] with python_version = "3.14"
    And mypy-baseline.json matches the current mypy error counts for src and scripts
    When make typecheck or make verify runs
    Then mypy executes against src and scripts, mypy_ratchet.py passes with exit 0, and verify succeeds

  Scenario: New mypy error above baseline or fatal mypy exit code 2 fails verification
    Given a code change introduces a new type error not present in mypy-baseline.json
    When make verify runs
    Then mypy_ratchet.py prints the regression file and error code and exits 1
    And if mypy itself crashes with exit 2, verify.sh aborts immediately with exit 2
```

### 2.5 `scripts/sdlc_doctor.py` (`make doctor`)

```gherkin
Feature: Read-only repository health diagnostic command
  Scenario: Healthy workspace passes doctor in text and JSON modes with zero side effects
    Given a repository with core.hooksPath=.githooks, Python >= 3.9, valid guard config, synced docs, and synced surfaces
    When make doctor or python3 scripts/sdlc_doctor.py --json runs
    Then no files are created or modified in the workspace
    And stdout emits valid JSON containing layout, stack, summary counts, and all check statuses when --json is set
    And the command exits 0

  Scenario: Broken guard config or drifted docs index fails doctor; missing optional plugin only emits info
    Given sdlc-guard.json is malformed JSON or docs/INDEX.md is stale, and optional companion plugins are absent
    When python3 scripts/sdlc_doctor.py runs
    Then companion_plugins reports status "info" and never fails the run
    And the broken check reports status "fail" with concrete remediation text and exits 1
```

### 2.6 Repository Hygiene Files

```gherkin
Feature: Starter hygiene metadata and downstream .editorconfig parity
  Scenario: Starter repository includes hygiene files and preserves bootstrapped tidy root invariant
    Given the project-start starter repository after Phase 4 completes
    Then LICENSE, SECURITY.md, .github/CODEOWNERS, and .editorconfig exist at their canonical paths
    And bootstrapping a downstream tidy repository installs .editorconfig without adding non-dot files outside AGENTS.md, CLAUDE.md, Makefile, and README.md
```

---

## 3. Architecture & Interface Contracts

### 3.1 System Architecture Diagram (Mermaid)

```mermaid
flowchart TD
    Dev["Developer / CI Workflow"] -->|"make verify / make doctor / make clean"| RootMK["Root Starter Makefile & ci.yml"]
    Dev -->|"bootstrap.sh --stack=... [--update]"| BS["bootstrap.sh (assembled by build_bootstrap.py)"]

    subgraph RootGates["Starter & Shared Verification Core (Python 3.9+ stdlib unless noted)"]
        VerifySh["scripts/verify.sh"] --> Todos["scripts/check_todos.py (tokenize + diff comments)"]
        VerifySh --> Aff["scripts/check_affected_tests.py (code_prefixes + TS/Go/Rust + unittest)"]
        VerifySh --> Ratchet["mypy (py3.14) -> scripts/mypy_ratchet.py (mypy-baseline.json)"]
        RootMK --> Doctor["scripts/sdlc_doctor.py (--json / --strict, read-only)"]
    end

    RootMK --> VerifySh

    subgraph Bootstrap["Stack-Native Downstream Scaffolds"]
        BS -->|"python | typescript | go | rust | generic"| StackT["Makefile.<stack> + verify.<stack>.sh + sdlc-ci.<stack>.yml"]
        BS -->|"verbatim embeds"| Shipped["sdlc_doctor.py + check_todos.py + check_affected_tests.py + .editorconfig"]
        Corpus["corpus.json ({hashes, templates})"] -->|"--update pristine hash check"| BS
    end

    Hygiene["Starter-Only Hygiene: LICENSE, SECURITY.md, .github/CODEOWNERS"] --> RootMK
```

### 3.2 Sequence Diagram: Stack Bootstrap, Verify, TODO Gate & Doctor (Mermaid)

```mermaid
sequenceDiagram
    actor User
    participant BS as bootstrap.sh
    participant MK as Stack Makefile
    participant V as verify.<stack>.sh
    participant T as check_todos.py
    participant M as mypy + mypy_ratchet.py
    participant D as sdlc_doctor.py

    User->>BS: bootstrap.sh --stack=typescript --with-ci
    BS->>BS: Validate stack in {python,typescript,go,rust,generic}
    BS-->>User: Emit Makefile.typescript, verify.typescript.sh, sdlc-ci.typescript.yml, .editorconfig, sdlc_doctor.py, check_todos.py

    User->>MK: make doctor --json (or python3 .../sdlc_doctor.py --json)
    MK->>D: Run read-only checks (hooks, python, tools, guard, docs, surfaces, boundaries, plugins)
    D-->>MK: Emit JSON summary (exit 0 / 1)

    User->>MK: make verify
    MK->>V: Execute stack verify.sh
    V->>T: Scan added code lines vs base ref / staging
    alt New untracked TODO/FIXME in code comment
        T-->>V: Print file:line violation (exit 1)
        V-->>User: Verification failed
    else Clean or sdlc:allow-todo or shallow/empty fallback
        T-->>V: Exit 0
        opt Root starter repo with pyproject.toml + mypy-baseline.json
            V->>M: Capture mypy src scripts (rc 0/1 OK, rc 2 aborts) -> ratchet check
            M-->>V: Exit 0 if count <= mypy-baseline.json else exit 1
        end
        V-->>User: Verification passed (exit 0)
    end
```

---

### 3.3 Detailed Component Design

#### 3.3.A Stack-Native Scaffolds (`python`, `typescript`, `go`, `rust`, `generic`) and `clean:` Targets

1. **CLI Validation & Stack Detection (`scripts/bootstrap/template.sh`)**:
   - Replace `for arg in "$@"` CLI iteration with a `while [ $# -gt 0 ]; do ... shift; done` loop so both `--stack=<value>` and space-separated `--stack <value>` are parsed without treating `<value>` as `TARGET_DIR`. If `--stack` appears at end-of-arguments or is followed by `-*`, treat it as empty (`STACK=""`). Normalize via lowercase `tr '[:upper:]' '[:lower:]'`.
   - Permitted values: exact set `{python, typescript, go, rust, generic}`. Any other value (including empty `--stack=` or missing `--stack` value, printing `Error: Unsupported --stack ''. Expected one of: python, typescript, go, rust, generic.`) prints `Error: Unsupported --stack '<val>'. Expected one of: python, typescript, go, rust, generic.` to stderr and exits `1` **before** creating `TARGET_DIR` or writing files.
   - Auto-detection order when `--stack` is omitted:
     1. Existing manifest field `"stack"` in `.sdlc/manifest.json` (on `--update` when valid).
     2. Target file detection (`STACK_SOURCE="auto"`): `package.json` or `tsconfig.json` -> `typescript`; `requirements.txt`, `pyproject.toml`, or `Pipfile` -> `python`; `go.mod` -> `go`; `Cargo.toml` -> `rust`.
     3. Default fallback (`STACK_SOURCE="default"`): `generic`.
   - Record `"stack": "$STACK"` inside `.sdlc/manifest.json` written by `write_manifest_file`.

2. **Template File Matrix (`scripts/bootstrap/templates/` & `scripts/bootstrap/embeds.json`)**:
   - Replace single generic `templates/Makefile`, `templates/verify.sh`, `templates/sdlc-ci.yml` with 15 explicit stack templates:
     - `Makefile.{python,typescript,go,rust,generic}` -> `embeds.json` IDs `makefile-{python,typescript,go,rust,generic}` (`mode: "template"`, `target: "Makefile"`).
     - `verify.{python,typescript,go,rust,generic}.sh` -> `embeds.json` IDs `verify-{python,typescript,go,rust,generic}` (`mode: "template"`, `target: "@SDLC_SCRIPTS_REL@/verify.sh"`).
     - `sdlc-ci.{python,typescript,go,rust,generic}.yml` -> `embeds.json` IDs `sdlc-ci-{python,typescript,go,rust,generic}` (`mode: "template"`, `target: ".github/workflows/sdlc-ci.yml"`).
   - Inside `emit_sdlc_tree` in `template.sh`, wrap the three `: SDLC_EMBED ...` groups in `case "$STACK" in python) ... typescript) ... go) ... rust) ... generic) ... esac` (matching existing conditional `: SDLC_EMBED dsh-md` pattern so `build_bootstrap.py` resolves all 15 marker lines cleanly), and emit `: SDLC_EMBED editorconfig` guarded by `[ ! -f ".editorconfig" ] || [ "$EMIT_FORCE" = true ]`.
   - `Makefile.<stack>` and `sdlc-ci.<stack>.yml` use the existing `apply_layout_tokens` placeholders (`@SDLC_SCRIPTS_REL@`, `@GUARD_CFG_REL@`, `@SURFACE_CFG_REL@`, `@BOUNDARIES_CFG_REL@`, `@BANDS_CFG_REL@`, `@LIVE_SUITES_CFG_REL@`, `@REVIEW_REL@`, `@PROJECT_NAME@`, `@STACK@`, `@DATE_TODAY@`) across both `tidy` and `legacy` layouts. All five `verify.<stack>.sh` templates contain **zero** `@...@` tokens and resolve `ROOT_DIR` / `SDLC_SCRIPTS_DIR` dynamically from `BASH_SOURCE[0]` (matching existing `scripts/bootstrap/templates/verify.sh`, which is not in `apply_layout_tokens` `targets`).
   - Add `".editorconfig"` to `write_manifest_file` `user_owned_set` (automatically tracked via `is_tracked_sdlc_path`), `run_safe_update` `user_owned_set`, and `PRISTINE_UPGRADE`, and add `"check_todos.py"` and `"sdlc_doctor.py"` to `SDLC_SCRIPT_NAMES` in `scripts/bootstrap/template.sh`.

3. **Exact `Makefile` Target Contracts**:
   - **Root starter `Makefile`**:
     - Keep `.PHONY` and add `typecheck`, `doctor`. Update `help` accordingly.
     - Add `typecheck:` (runs `mypy` + `scripts/mypy_ratchet.py` per §3.3.D) and `doctor:` (`@python3 scripts/sdlc_doctor.py $(ARGS)`).
     - Refine `clean:` to remove `.pytest_cache .mypy_cache .ruff_cache .uv_cache .coverage htmlcov build dist *.egg-info` and recursive `__pycache__` / `*.py[cod]` (`find . -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true`), **without** deleting `.venv` so `make clean && make verify` remains self-contained.
   - **Bootstrapped `Makefile.<stack>` (all 5 stacks)**:
     - Common `.PHONY`: `all help init install-hooks verify verify-fast test lint format eval new-intent audit check-bands doctor update-sdlc clean`.
     - Common targets across all 5 stacks: `init`, `install-hooks`, `verify`, `verify-fast` (`bash ./$(SDLC_SCRIPTS)/verify.sh --fast`), `eval`, `new-intent`, `audit`, `check-bands`, `doctor` (`@python3 ./$(SDLC_SCRIPTS)/sdlc_doctor.py $(ARGS)`), `update-sdlc`.
     - Stack-specific `test:`, `lint:`, `format:`, and `clean:` behavior (each skips native package checks cleanly with an explicit `[skip]` notice when the project manifest does not exist yet on an empty bootstrapped skeleton, and executes native tools once initialized):
       - **`python`**:
         - `test`: only when `[ -d "tests" ]`, run `uv run pytest` (if `uv` + (`pyproject.toml` or `.venv`) and `pytest` runs cleanly), else `pytest` (if in `PATH`), else `python3 -m unittest discover -s tests -v`. When `tests/` is absent, emit `[skip] No tests/ directory yet` and exit `0` (prevents `pytest` exit code `5` on empty skeletons or early `pyproject.toml`).
         - `lint`: `check-artifacts.sh` + `check_agents_md.py` + (`ruff check .` via `uv run` or `PATH` if installed) + (`mypy` ratchet if `mypy-baseline.json` + `mypy` exist).
         - `format`: `uv run ruff format .` or `ruff format .` (notice if `ruff` missing).
         - `clean`: `rm -rf .pytest_cache .mypy_cache .ruff_cache .uv_cache .coverage htmlcov .eggs *.egg-info build dist` + recursive `__pycache__` / `*.py[cod]` removal (preserves `.venv`).
       - **`typescript`**:
         - Package manager rule (shared by Makefile & `verify.typescript.sh`): `pnpm` if `pnpm-lock.yaml` exists and `pnpm` is in `PATH`, else `npm`.
         - `test`: if `package.json` exists -> run `<pm> test` when `"test"` script is defined in `package.json`, else `./node_modules/.bin/vitest run` if `vitest` exists.
         - `lint`: `check-artifacts.sh` + `check_agents_md.py`; if `tsconfig.json` exists -> resolve `[ -x ./node_modules/.bin/tsc ]` before `command -v tsc` on `PATH` and run `tsc --noEmit`; if `package.json` has `"lint"` script -> `<pm> run lint`, else `./node_modules/.bin/eslint .` if `eslint` exists.
         - `format`: if `package.json` has `"format"` script -> `<pm> run format`, else `prettier --write .` if `prettier` installed.
         - `clean`: `rm -rf dist build .next .turbo coverage .eslintcache *.tsbuildinfo` (preserves `node_modules`).
       - **`go`**:
         - `test`: if `go.mod` exists -> `go test ./...`.
         - `lint`: `check-artifacts.sh` + `check_agents_md.py`; if `go.mod` exists -> `go vet ./...` (plus `golangci-lint run` if installed).
         - `format`: if `go.mod` exists and `gofmt` in `PATH` -> `gofmt -w .`.
         - `clean`: if `go.mod` exists and `go` in `PATH` -> `go clean -cache -testcache`; plus `rm -rf bin coverage.out coverage.html`.
       - **`rust`**:
         - `test`: if `Cargo.toml` exists -> `cargo test`.
         - `lint`: `check-artifacts.sh` + `check_agents_md.py`; if `Cargo.toml` exists -> `cargo fmt --check` and `cargo clippy --all-targets -- -D warnings`.
         - `format`: if `Cargo.toml` exists -> `cargo fmt`.
         - `clean`: if `Cargo.toml` exists and `cargo` in `PATH` -> `cargo clean`; plus `rm -rf coverage`.
       - **`generic`**:
         - `test`: if `tests/` exists and `python3` in `PATH` -> `python3 -m unittest discover -s tests -v`; else if `./scripts/test.sh` executable -> run it.
         - `lint`: `check-artifacts.sh` + `check_agents_md.py` + `agent_surfaces.py check`.
         - `format`: print no-op notice (project-specific formatter not configured).
         - `clean`: `rm -rf build dist .cache coverage` + recursive `__pycache__` / `*.py[cod]` removal.

4. **Exact Stack-Native `verify.<stack>.sh` & `sdlc-ci.<stack>.yml`**:
   - All 5 `verify.<stack>.sh` templates contain zero `@...@` tokens (resolving paths dynamically via `BASH_SOURCE[0]`) and accept optional `--fast`:
     1. Step 1 (Artifacts & Governance): preserve all existing checks from `scripts/bootstrap/templates/verify.sh`: `core.hooksPath == .githooks` check (when `.git` exists and neither `CI` nor `GITHUB_ACTIONS` is set), `check-artifacts.sh`, `check_docs_chain.py`, `generate_docs_index.py --check`, `check_agents_md.py`, `agent_surfaces.py check`, `check_boundaries.py --check` (when `.sdlc/boundaries.json` or `boundaries.json` exists), and `check_feature_map.py` (when `.sdlc/surface.json` or `sdlc-surface.json` and `docs/FEATURE-MAP.md` exist).
     2. Step 2 (Stack-Native Syntax/Lint/Typecheck — always run `bash -n` on `.sdlc/scripts/*.sh` and `scripts/*.sh` when present, plus stack checks):
        - `python`: `py_compile` on `.py` files (excluding `.venv`/`__pycache__`), `ruff check .` (when `ruff` available), `mypy` ratchet (when `mypy-baseline.json` + `mypy` available).
        - `typescript`: when `tsconfig.json` exists -> require `./node_modules/.bin/tsc` or `tsc` in `PATH` and run `tsc --noEmit` (fail exit `1` if missing); when `package.json` exists -> run `"lint"` script or local `eslint` if present; fall back to `node -c` on `.js`/`.mjs` when no TS/PM lint script is configured yet.
        - `go`: when `go.mod` exists -> check `test -z "$(gofmt -l .)"` and run `go vet ./...`.
        - `rust`: when `Cargo.toml` exists -> run `cargo fmt --check` and `cargo clippy --all-targets -- -D warnings`.
        - `generic`: `py_compile` on existing `.py` files and `node -c` on existing `.js`/`.mjs` files (if any).
     3. Step 3 (Tests):
        - If `--fast` and `check_affected_tests.py` exists -> `python3 "$SDLC_SCRIPTS_DIR/check_affected_tests.py" --run`.
        - Otherwise run stack tests: `python` (only when `[ -d "tests" ]`: `uv run pytest` / `pytest` / `unittest`; skip with `[skip]` notice and exit `0` when `tests/` is absent so empty scaffolds never hit `pytest` exit `5`), `typescript` (`<pm> test` if script exists / `vitest run` if `vitest` binary exists when `package.json` exists), `go` (`go test ./...` when `go.mod` exists), `rust` (`cargo test` when `Cargo.toml` exists), `generic` (`unittest` when `tests/` exists).
     4. Step 4 (Diff `TODO` / `FIXME` Gate): run `python3 "$SDLC_SCRIPTS_DIR/check_todos.py" --repo "$ROOT_DIR"` (with `--staged` when `--fast` is active and staged changes exist), guarded by `[ -f "$SDLC_SCRIPTS_DIR/check_todos.py" ]`.
   - All 5 `sdlc-ci.<stack>.yml` templates MUST preserve the exact job display names expected by `tests/integration/test_bootstrap_e2e.py` and keep existing security/traceability steps from `scripts/bootstrap/templates/sdlc-ci.yml`:
     - Job `docs`: `name: Docs & SDLC Gates (zero-dependency)` — `actions/checkout@v7` (`fetch-depth: 0`), `check_docs_chain.py`, `check_docs_chain.py --require-plan-for-code --base "origin/${{ github.base_ref }}"`, `generate_docs_index.py --check`, `check_agents_md.py`, `check_feature_map.py`, `check_boundaries.py --check`, plus the `.claude/settings.local.json` tracked check and tracked workstation home-path leak `git grep` check.
     - Job `verify`: `name: Verify Review Policies & Harness` — `actions/checkout@v7` with `with: { fetch-depth: 0 }`, `actions/setup-python@v7` (for SDLC scripts), **native stack toolchain setup + conditional dependency install**:
       - `python`: `astral-sh/setup-uv@v7` + conditional `if [ -f uv.lock ]; then uv sync --locked --dev; elif [ -f pyproject.toml ]; then uv sync --dev; elif [ -f requirements.txt ]; then uv pip install --system -r requirements.txt; fi`
       - `typescript`: `actions/setup-node@v7` (Node 22), conditional `pnpm/action-setup@v6` if `pnpm-lock.yaml` exists, conditional `pnpm install --frozen-lockfile` / `npm ci` / `npm install` when `package.json` exists
       - `go`: `actions/setup-go@v7` (`go-version-file: go.mod` if exists, else `stable`)
       - `rust`: `dtolnay/rust-toolchain@stable` with `components: clippy, rustfmt`
       - `generic`: Python 3.9+ minimal runtime
       - Followed by `make verify` and `make eval`. Note: `tests/unit/test_workflows.py` validates starter `.github/workflows/*.yml`, while downstream `sdlc-ci.*.yml` aligns shared actions (`checkout@v7`, `setup-python@v7`, `setup-uv@v7`, `setup-node@v7`, `setup-go@v7`, `pnpm/action-setup@v6`, `dtolnay/rust-toolchain@stable`) and is validated by `tests/integration/test_bootstrap_e2e.py`.

5. **`--update` Migration & `corpus.json` Multi-Variant Matching (`scripts/build_bootstrap.py` & `template.sh`)**:
   - Keep the existing `corpus.json` schema strictly `{"hashes", "templates"}` required by `canonical_corpus` in `scripts/build_bootstrap.py`. Because `harvest()` already appends every heredoc variant into list-valued `corpus["templates"][key]` (for token-bearing `Makefile` and `.github/workflows/sdlc-ci.yml`) and into `corpus["hashes"][key]` (for token-free `scripts/verify.sh` and `.editorconfig`), and `PY_CORPUS_MOD` already iterates all entries in `templates[key]` across `LAYOUT_TOKEN_VALUES`, no new schema key is needed.
   - Note operational order: `build_bootstrap.py refresh-corpus` reads committed `bootstrap.sh` history via `git show <sha>:bootstrap.sh` (`until` defaulting to `HEAD`), so Track 4 refreshes `corpus.json` once updated `bootstrap.sh` is committed on the branch before PR submission.
   - Behavior under `--update`:
     - `Makefile` and `.editorconfig` are `user_owned` (`PRISTINE_UPGRADE`): upgraded ONLY if current file matches any historical or stack-native `known_upstream` digest (or `--force` is passed); locally modified files are preserved with a warning.
     - `verify.sh` and `sdlc-ci.yml` (`WITH_CI=true`) follow `PRISTINE_UPGRADE` managed behavior, migrating smoothly from legacy unstacked templates to the target stack templates unless locally customized.

---

#### 3.3.B Generalize `scripts/check_affected_tests.py`

Must remain pure stdlib and Python 3.9+ compatible (`test_py39_compat.py`).

1. **Code Prefix Loading (`load_code_prefixes(repo_root: Path) -> list[str]`)**:
   - Check `.sdlc/guard.json`, then `sdlc-guard.json` for `code_prefixes` list. Normalize entries by stripping trailing `/`, deduplicating while preserving order.
   - Default fallback if neither config exists or `code_prefixes` is missing/empty: `["src"]`.
   - When discovering changed **Python source** files, include any `.py` file under a directory or exact path matching `code_prefixes` (excluding test files under `tests/`/`test_`/`_test.py` and excluding `scripts/bootstrap/templates/`), while keeping `discover_python_tests(repo_root, changed, src_dir="src", tests_dir="tests", src_dirs=None)` signature backwards-compatible for existing callers and unit tests.
2. **TypeScript / JavaScript Workspace Expansion (`discover_ts_tests`)**:
   - Support root `package.json`, `*/package.json`, and 2-level monorepo `packages/*/package.json` / `apps/*/package.json`.
   - Inside each workspace, treat non-test `.ts`/`.tsx`/`.js`/`.jsx`/`.mts`/`.cts` files under workspace-relative `src/`, `lib/`, `app/`, or any configured prefix in `code_prefixes` as source modules, and match reverse imports against `*.test.*`, `*.spec.*`, and `__tests__/` files in that workspace.
3. **Go & Rust Target Discovery**:
   - **`discover_go_targets(repo_root, changed) -> list[str]`**: For `.go` files (excluding `vendor/`), emit owning package directory `./<dir>` when `*_test.go` files exist in `<dir>` (or `./` for root); emit `["./..."]` if `go.mod` or `go.sum` changed.
   - **`discover_rust_targets(repo_root, changed) -> list[str]`**: For `.rs` or `Cargo.toml` changes, walk upward to nearest `Cargo.toml`, parse `[package] name = "..."` strictly scoped to the `[package]` TOML section (resetting state on any subsequent `[...]` section header, regex-based with no `tomllib` since scripts stay Python 3.9+ compatible), and emit crate names (or `["--workspace"]` when root `Cargo.lock` or workspace `Cargo.toml` changed).
4. **Structured Output & Runner Fallback (`--run`, `--json`)**:
   - Add `--json` flag printing `{"python": [...], "typescript": [...], "go": [...], "rust": [...], "broad": bool}`. Keep human-readable output default unchanged for existing callers.
   - **Python test runner order (`run_affected`)**:
     1. If `shutil.which("uv")` and (`(repo_root / "pyproject.toml").is_file()` or `(repo_root / ".venv").is_dir()`) and (`(repo_root / ".venv/bin/pytest").is_file()` or `uv run --no-sync pytest --version` exits `0`) -> `["uv", "run", "pytest", "-q", *py_tests]` (offline probe never triggers implicit package downloads).
     2. Else if `shutil.which("pytest")` -> `["pytest", "-q", *py_tests]`.
     3. Else fallback to stdlib `unittest`: print `[fallback] pytest unavailable; using python3 -m unittest` to stderr and invoke `[sys.executable, "-m", "unittest", *unittest_targets]` where each `.py` path converts to a dotted module (`tests.unit.test_foo`) when every segment is an identifier, or keeps the file path otherwise.
   - Go runner: `["go", "test", *go_targets]` if `go_targets` non-empty and `go` on `PATH`; Rust runner: `cargo test` per crate (`cargo test -p <crate>`) or `cargo test --workspace` if `cargo` on `PATH`.

---

#### 3.3.C Diff-Based `TODO` / `FIXME` Gate (`scripts/check_todos.py`)

Pure stdlib Python 3.9+ script (`scripts/check_todos.py`), packed `verbatim` in `embeds.json` so both starter and downstream `verify.sh` share identical semantics.

1. **CLI Contract**:
   - `python3 scripts/check_todos.py [--repo PATH] [--base REF] [--staged] [--json]`
   - `--repo`: defaults to `_resolve_repo_root(__file__)` (resolving `.sdlc/guard.json`, `sdlc-guard.json`, or `.git` upward from `__file__`, matching sibling scripts when invoked from subdirectories such as `repo/docs/`).
   - Exit codes: `0` (no new untracked `TODO`/`FIXME`), `1` (one or more violations), `2` (invalid arguments, nonexistent `--repo`, or explicitly passed `--base <ref>` that cannot be resolved).
2. **File Selection**:
   - Read `code_prefixes` from `.sdlc/guard.json` -> `sdlc-guard.json` (fallback: `["src", "scripts", "app", "lib"]`).
   - Scan only changed/added files matching `code_prefixes` AND code suffixes `{".py", ".pyi", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts", ".go", ".rs", ".sh", ".bash", ".zsh", ".java", ".kt", ".rb", ".c", ".cc", ".cpp", ".h", ".hpp", ".sql"}`.
   - Exclude non-code docs/configs (`.md`, `.txt`, `.json`, `.yaml`, `.yml`, `.toml`, etc.) and exclude test trees/files (`tests/`, `test/`, `/__tests__/`, `test_*.py`, `*_test.py`, `*_test.go`, `*.test.*`, `*.spec.*`).
3. **Diff Scope & Base-Ref Fallback**:
   - **`--staged` mode** (used by `verify.sh --fast` / `pre-commit` when index has staged changes): inspect ONLY `+` added line numbers from `git diff -U0 --cached -- <paths>`.
   - **Default mode** (used by full `verify.sh` / CI):
     1. Resolve base ref in priority order: explicit `--base` -> `origin/$GITHUB_BASE_REF` (when `GITHUB_BASE_REF` set) -> `origin/main` -> `main` -> `origin/master` -> `master` -> `HEAD~1`.
     2. If `HEAD` exists and base ref resolves: compute `merge_base = git merge-base <base> HEAD` (fall back to `<base>` if disjoint history), inspect added lines from `git diff -U0 <merge_base>..HEAD` PLUS `git diff -U0 --cached` + `git diff -U0` + all lines of untracked non-ignored files (`git ls-files --others --exclude-standard`).
     3. **Shallow / single-commit fallback** (`HEAD` exists, no `--base`, no base ref resolvable): emit `[info] Base ref unavailable (shallow or single-commit history); scanning working-tree and untracked changes only.` to stderr and scan `git diff -U0 --cached` + `git diff -U0` + untracked non-ignored files.
     4. **Empty repo fallback** (no `HEAD` commit yet, e.g., fresh `git init`): inspect staged (`git diff -U0 --cached` when index has entries) + untracked non-ignored files (`git ls-files --others --exclude-standard`). Never crash when `git rev-parse --verify HEAD` fails.
4. **Comment-Only Detection & Opt-Out (Zero False Positives on Strings/Regexes)**:
   - Always check `if not (repo_root / rel_path).is_file(): continue` before reading or tokenizing files from `git diff` so deleted or renamed-away files are skipped cleanly.
   - **Python (`.py`, `.pyi`)**: tokenize post-change file content via stdlib `tokenize.generate_tokens`. Collect ONLY `tokenize.COMMENT` tokens whose line number is in the file's added line set and whose comment text matches case-sensitive `\b(TODO|FIXME)\b` without containing `sdlc:allow-todo`. String literals, f-strings, docstrings, and regex patterns (such as `r"(TODO|FIXME):"`) are never tokenized as `COMMENT`. (If `tokenize` raises `TokenError`/`IndentationError`, fall back to comment-prefix regex.)
   - **Non-Python code files**: examine only added lines (leading `+` removed). Match ONLY if a language comment token (`#` for `.sh`/`.bash`/`.zsh`/`.rb`, `//` or `/*` or leading `* ` for TS/JS/Go/Rust/C/Java/Kotlin, `--` for SQL) appears outside quote delimiters (checked by a left-to-right quote-state scanner ignoring escaped quotes over `'`, `"`, and backtick `` ` `` for JS/TS template literals) AND the text after that comment token matches case-sensitive `\b(TODO|FIXME)\b` without `sdlc:allow-todo`.
   - **Opt-out contract**: explicit per-line token `sdlc:allow-todo` inside the same comment (e.g., `# TODO: upstream parser bug (sdlc:allow-todo)`). No global env-var bypass.
5. **Harness Integration & Isolation**:
   - Root `scripts/verify.sh` Step 4 replaces the warning-only `grep -rnE "(TODO|FIXME):" src/` with `[ -f "${SDLC_SCRIPTS_DIR}/check_todos.py" ] && python3 "${SDLC_SCRIPTS_DIR}/check_todos.py" ...`. Keeping the `-f` file guard ensures `tests/unit/test_verify_harness.py` (which copies only `scripts/verify.sh` into an isolated directory) continues to pass.

---

#### 3.3.D `mypy` Dev Dependency & `scripts/mypy_ratchet.py`

1. **`pyproject.toml` & `uv.lock`**:
   - Add `"mypy>=1.14.0"` to `[dependency-groups] dev` and run `uv lock && uv sync --dev` in Stage 3.
   - Add `[tool.mypy]` matching `requires-python = ">=3.14"` (required by `scripts/check_agents_md.py`):
     ```toml
     [tool.mypy]
     python_version = "3.14"
     mypy_path = "."
     explicit_package_bases = true
     warn_unused_configs = true
     exclude = [
       "^scripts/bootstrap/templates/",
       "^\\.venv/",
       "^build/",
     ]

     [[tool.mypy.overrides]]
     module = ["yaml", "yaml.*", "pytest", "pytest.*", "ruff", "ruff.*"]
     ignore_missing_imports = true
     ```
     Excluding `scripts/bootstrap/templates/` prevents duplicate-module errors (`check-control-bands`) against `scripts/check-control-bands.py`, while third-party-only `ignore_missing_imports` still catches broken internal `src.*` imports.
2. **Baseline File (`mypy-baseline.json`)**:
   - Captured deterministically in Stage 3 (not hand-fabricated) via:
     `uv run mypy src scripts | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json --update`
   - Committed at repo root (`mypy-baseline.json`).
3. **`scripts/mypy_ratchet.py` Refinements**:
   - Keep Python 3.9+ compatibility (`test_py39_compat.py`).
   - Normalize path separators (`file_path.replace("\\", "/")`) inside `parse()` for cross-OS determinism. Preserve exact `--baseline`, `--update`, and exit codes `0` / `1` / `2`.
4. **Root Verification & CI Wiring**:
   - Root `Makefile`: add `typecheck:` target executing the safe capture helper below.
   - Root `scripts/verify.sh` (full mode; skipped under `--fast` to keep pre-commit under 2s): when `pyproject.toml` and `mypy-baseline.json` exist:
     - Resolve runner: `uv run mypy src scripts` if `USE_UV=true` (matching `uv run pytest`/`uv run ruff` in root `Makefile`), else `.venv/bin/mypy src scripts` or `mypy src scripts`. If neither `uv` nor `mypy` exists when `mypy-baseline.json` is present, fail exit `1` (`mypy missing; run uv sync --dev`).
     - Handle `set -euo pipefail` safely so `mypy` exit `1` (expected when baseline errors > 0) feeds `mypy_ratchet.py`, while `mypy` exit `>= 2` (config/syntax/crash) aborts immediately without feeding empty/partial output to `mypy_ratchet.py`:
       ```bash
       MYPY_RC=0
       MYPY_OUT="$(uv run mypy src scripts 2>&1)" || MYPY_RC=$?
       if [ "$MYPY_RC" -ge 2 ]; then
           printf '%s\n' "$MYPY_OUT"
           exit "$MYPY_RC"
       fi
       printf '%s\n' "$MYPY_OUT" | python3 "${SDLC_SCRIPTS_DIR}/mypy_ratchet.py" --baseline "${REPO_ROOT}/mypy-baseline.json"
       ```
   - `.github/workflows/ci.yml`: already configures `actions/checkout@v7` with `fetch-depth: 0` and `astral-sh/setup-uv@v7` + `make verify` on the `verify` job (no `fetch-depth` change needed; `uv run mypy` installs/runs cleanly from `uv.lock` without `--no-sync`). Leave `docs` (zero-dep) and `compat-py39` (bootstrapped demo without `mypy-baseline.json`) free of `mypy`.

---

#### 3.3.E `scripts/sdlc_doctor.py` (`make doctor`)

Pure stdlib Python 3.9+, strictly read-only (zero file writes, zero network calls), shipped in both starter (`scripts/sdlc_doctor.py`) and downstream bootstraps (`verbatim` embed `sdlc-doctor` -> `@SDLC_SCRIPTS_REL@/sdlc_doctor.py`).

1. **CLI & Exit Codes**:
   - `python3 scripts/sdlc_doctor.py [--repo PATH] [--json] [--strict]`
   - `--repo`: defaults to discovering repo root upward from `cwd` (`.sdlc/` or `.git` or `Makefile` / `AGENTS.md`), matching `test_sdlc_layout_resolution.py` so running inside `repo/docs/` works without `--repo`.
   - Status levels: `pass`, `warn`, `info`, `fail`.
   - Exit codes: `0` if `fail == 0` (and `warn == 0` when `--strict`); `1` if `fail > 0` (or `warn > 0` under `--strict`); `2` on bad CLI flags or missing `--repo`.
2. **Checks Matrix (Deterministic Order)**:
   1. `python_version`: `sys.version_info >= (3, 9)` -> `pass` (warn if `pyproject.toml` `requires-python` exceeds active interpreter).
   2. `git_hooks`: inside git worktree -> check `git config --get core.hooksPath` equals `.githooks` (warn + `make install-hooks` if unset/different when `.githooks/` exists) and check `.githooks/pre-commit` & `.githooks/pre-push` executable bits.
   3. `guard_config`: resolve `.sdlc/guard.json` or `sdlc-guard.json` -> valid JSON, non-empty `code_prefixes` list, boolean flags valid (`fail` on missing/corrupt).
   4. `toolchain`: inspect stack (`manifest.json` `"stack"`, else manifest auto-detect) -> check `git`, `python3` (`fail` if missing) plus stack tools (`uv`/`pytest`/`ruff`/`mypy` for starter/python, `node` + `pnpm`/`npm`/`tsc` for typescript, `go` for go, `cargo` for rust -> `warn` with install hint if missing when manifest exists, else `info`).
   5. `docs_chain`: invoke `python3 <scripts_dir>/check_docs_chain.py --repo <repo>` (`pass`/`fail`).
   6. `docs_index`: invoke `python3 <scripts_dir>/generate_docs_index.py --repo <repo> --check` (`pass`/`fail`).
   7. `agent_surfaces`: invoke `python3 <scripts_dir>/agent_surfaces.py check --root <repo>` (`pass`/`fail`).
   8. `boundaries`: check `(repo / ".sdlc" / "boundaries.json").is_file() or (repo / "boundaries.json").is_file()`; when present invoke `python3 <scripts_dir>/check_boundaries.py --repo <repo> --check` (`pass`/`fail`, else `info`).
   9. `bootstrap_parity`: ONLY when `(repo / "scripts" / "bootstrap" / "embeds.json").is_file()` (starter repo) -> invoke `python3 <scripts_dir>/build_bootstrap.py --repo <repo> --check` (`pass`/`fail`; in downstream repos without `embeds.json`, report `info` `"skipped in downstream repo"`).
   10. `companion_plugins`: detect presence of `.claude/`, `.codex/`, `.github/agents/`, `.codegraph/`, `.agents/` (`info` only; never `warn` or `fail`).
3. **JSON Output Schema (`--json`)**:
   ```json
   {
     "repo_root": "/abs/path",
     "layout": "tidy",
     "stack": "python",
     "ok": true,
     "summary": { "pass": 8, "warn": 0, "info": 2, "fail": 0 },
     "checks": [
       { "id": "git_hooks", "name": "Git Hooks", "status": "pass", "detail": "...", "remediation": "" }
     ]
   }
   ```

---

#### 3.3.F Repository Hygiene Files & Embed Parity

| File | Location | Scope | Exact Contract |
| :--- | :--- | :--- | :--- |
| `LICENSE` | Root (`LICENSE`) | Starter-only | Standard MIT License, `Copyright (c) 2026 Antigravity Team`. Bind `license = "MIT"` in `pyproject.toml`. Do not inject into downstream repos (preserves tidy root & adopter license autonomy). |
| `SECURITY.md` | Root (`SECURITY.md`) | Starter-only | Supported branch policy, private vulnerability reporting (`sdlc@antigravity.ai` / GitHub Security Advisories), 72-hour acknowledgment SLA, secret-scanning / SDLC guardrail boundaries. |
| `CODEOWNERS` | `.github/CODEOWNERS` | Starter-only | Global default `* @antigravity-ai/maintainers` plus section routes (`/.github/workflows/`, `/scripts/`, `/AGENTS.md`, `/REVIEW.md`, `/docs/templates/`) with prominent header comment to update handles on fork. |
| `.editorconfig` | Root (`.editorconfig`) | **Starter + Downstream (`verbatim`)** | `root = true`; UTF-8 / LF / final newline / trim trailing whitespace / 4-space default; 2-space for `*.{yml,yaml,json,ts,tsx,js,jsx,mjs,cjs,css,html}`; tab indent for `Makefile` and `*.go`; `trim_trailing_whitespace = false` for `*.md`. Shipped as `verbatim` embed `editorconfig` marked `user_owned` (protects local customizations on `--update`) and hidden dotfile (passes `test_bootstrap_e2e.py` tidy non-dot root check). |

- **Embed Parity Counts (`tests/unit/test_bootstrap_embed_parity.py`)**: `embeds.json` at `21238de` contains `35` `verbatim`, `23` `template`, and `13` `tokenized` embeds (`71` total). Adding `check-todos`, `sdlc-doctor`, and `editorconfig` raises `verbatim` from `35` to `38`; `tokenized` remains `13`; replacing the `3` generic templates (`makefile`, `verify-sh`, `sdlc-ci`) with `15` stack-native templates raises `template` from `23` to `35` (`86` total). Add the `2` new script filenames (`"check_todos.py"` and `"sdlc_doctor.py"`) to `SDLC_SCRIPT_NAMES` in `scripts/bootstrap/template.sh`, keeping `test_bootstrap_e2e.py` expected `.sdlc/scripts/` file lists synchronized (`check_affected_tests.py` and `mypy_ratchet.py` are already listed; `.editorconfig` is a root dotfile, not a script).
- **Directives Python Version Rule (`scripts/check_agents_md.py`)**: whenever documenting `sdlc_doctor.py` or `check_todos.py` or `make doctor` / `make typecheck` in `AGENTS.md`, `CLAUDE.md`, `DSH.md`, `README.md`, or `templates/AGENTS.md`, never write literal `Python 3.9` (rejected by `check_agents_md.py` when `requires-python = ">=3.14"`): phrase as `` `python3` >= 3.9 `` or `Python 3.14 (starter); zero-dependency stdlib scripts`.

---

### 3.4 Interface Contracts

| Artifact / Function | Inputs / Signature | Outputs / Side Effects | Exit Codes |
| :--- | :--- | :--- | :--- |
| `bootstrap.sh --stack=<val>` | `--stack` in `{python,typescript,go,rust,generic}`, optional `--update`, `--with-ci` | Writes stack-native `Makefile`, `verify.sh`, `sdlc-ci.yml` + `.editorconfig`, `sdlc_doctor.py`, `check_todos.py`; records `stack` in `manifest.json` | `0` ok, `1` invalid stack / unsafe conflict |
| `scripts/check_todos.py` | `[--repo PATH] [--base REF] [--staged] [--json]` | Scans newly added comment lines in `code_prefixes` code files (excludes docs, tests, string/regex literals, `sdlc:allow-todo`) | `0` clean, `1` violations, `2` CLI/base error |
| `scripts/check_affected_tests.py` | `[--repo PATH] [--base REF] [--staged] [--run] [--json]` | Discovers Python (`code_prefixes`), TS/JS, Go, Rust test targets; `--run` uses `uv`/`pytest` with `unittest` fallback, `vitest`, `go test`, `cargo test` | `0` pass/clean, `1` test failure |
| `scripts/mypy_ratchet.py` | `--baseline PATH [--update]` via stdin (`mypy src scripts`) | Compares `file\tcode` counts against `mypy-baseline.json` (or writes baseline on `--update`) | `0` `<=` baseline, `1` regression, `2` usage/input error |
| `scripts/sdlc_doctor.py` | `[--repo PATH] [--json] [--strict]` | Read-only 10-check workspace health report in text or JSON | `0` healthy, `1` fail (or warn if `--strict`), `2` bad args |

---

### 3.5 File-Disjoint Parallel Track Split & Integration Order

Implementers run in two phases so parallel workers never collide on `bootstrap.sh`, `embeds.json`, or `Makefile`, and so `enable_stop_gate: true` is handled deterministically:

| Track | Phase | Exclusive Owned Files (Zero Overlap) | Deliverable Summary |
| :--- | :--- | :--- | :--- |
| **Track 1: Quality Gates & Type Ratchet** | Phase A (parallel) | `pyproject.toml`, `uv.lock`, `mypy-baseline.json`, `scripts/check_todos.py`, `scripts/check_affected_tests.py`, `scripts/mypy_ratchet.py`, `scripts/verify.sh`, `.github/workflows/ci.yml`, `tests/unit/test_check_todos.py`, `tests/unit/test_check_affected_tests.py`, `tests/unit/test_mypy_ratchet.py`, `tests/unit/test_verify_harness.py`, `tests/unit/test_workflows.py`, `tests/unit/test_packaging.py` | Diff TODO gate, multi-prefix/multi-stack `check_affected_tests.py` + `unittest` fallback, `mypy` install + `license = "MIT"` in `pyproject.toml` (with `test_packaging.py` check) + generated `mypy-baseline.json` + safe pipe wiring in `verify.sh` (`ci.yml` already has `fetch-depth: 0`). |
| **Track 2: Diagnostics & Repo Hygiene** | Phase A (parallel) | `scripts/sdlc_doctor.py`, `LICENSE`, `SECURITY.md`, `.github/CODEOWNERS`, `.editorconfig`, `tests/unit/test_sdlc_doctor.py`, `tests/unit/test_repo_hygiene.py` | Pure-stdlib read-only `sdlc_doctor.py` (`--json`, `--strict`, 10 checks), starter hygiene files (`LICENSE`, `SECURITY.md`, `.github/CODEOWNERS`) + `.editorconfig` (`pyproject.toml` `license = "MIT"` metadata is applied in Track 1). |
| **Track 3: Stack Templates & Manifest Logic** | Phase A (parallel) | `scripts/bootstrap/templates/{Makefile,verify,sdlc-ci}.*`, removal of legacy single `templates/{Makefile,verify.sh,sdlc-ci.yml}`, `scripts/bootstrap/templates/AGENTS.md`, `scripts/bootstrap/template.sh` | Author 15 stack templates, `while`-loop `--stack` validation, `manifest.json` `"stack"`, `".editorconfig"` fresh guard + `user_owned_set`/`PRISTINE_UPGRADE`, and `"check_todos.py"`/`"sdlc_doctor.py"` in `SDLC_SCRIPT_NAMES` (do **not** edit `embeds.json` or `bootstrap.sh` in Phase A). |
| **Track 4: Integration, Packing & Surface Sync** | Phase B (sequential after A) | `scripts/bootstrap/embeds.json`, `scripts/bootstrap/corpus.json`, `bootstrap.sh`, root `Makefile`, `AGENTS.md`, `README.md`, `docs/FEATURE-MAP.md`, `tests/unit/test_bootstrap_embed_parity.py`, `tests/unit/test_bootstrap_cli.py`, `tests/unit/test_sdlc_layout_resolution.py`, `tests/unit/test_check_agents_md.py`, `tests/integration/test_bootstrap_e2e.py` | Wire new embeds (`check-todos`, `sdlc-doctor`, `editorconfig`, 15 stack templates -> `38` verbatim / `35` template / `13` tokenized), run `build_bootstrap.py build`; update `Makefile` (`typecheck`, `doctor`, `clean:`), `AGENTS.md`, `README.md`, `FEATURE-MAP.md`, parity/E2E/layout tests (adding `check_todos.py` & `sdlc_doctor.py` to `test_sdlc_layout_resolution.py` with no-`--repo` from `repo/docs` checks); run `agent_surfaces.py sync`, `generate_docs_index.py`, `make verify`, `make doctor`; run `build_bootstrap.py refresh-corpus` once updated `bootstrap.sh` is committed on branch. |

**Mandatory Stop-Gate Coordination (`enable_stop_gate: true`)**:
- `sdlc-guard.json` sets `enable_stop_gate: true`, running `build_bootstrap.py --check`, `agent_surfaces.py check`, `check_docs_chain.py`, and `generate_docs_index.py --check` on every worker stop.
- While Track 1 edits `scripts/check_affected_tests.py` and `scripts/mypy_ratchet.py` (embedded in `bootstrap.sh`) during Phase A, `build_bootstrap.py --check` will report embed drift until Track 4 integrates and packs `bootstrap.sh`. Tracks 1–3 must **not** work around this by prematurely editing `bootstrap.sh` or `embeds.json` or weakening `sdlc-guard.json`; Track 4 clears all four stop gates before handoff to Stage 4 verification.

---

## 4. Alternatives Considered & Trade-Offs

| Decision | Chosen Option | Rejected Alternative & Reason |
| :--- | :--- | :--- |
| **Stack template packaging** | 15 explicit files (`Makefile.<stack>`, `verify.<stack>.sh`, `sdlc-ci.<stack>.yml`) in `scripts/bootstrap/templates/` | Single runtime Jinja/Python generator script — harder to validate per stack with `bash -n`, `yaml.safe_load`, and `make -n`, and risks template logic regressions across `tidy`/`legacy` layouts. |
| **TODO/FIXME comment detection** | Dedicated Python 3.9+ `scripts/check_todos.py` using `tokenize.COMMENT` + unquoted comment-token scan | Extending shell `grep -rnE` over `git diff` — triggers false positives on regex/string fixtures (`r"(TODO\|FIXME):"` in `check_todos.py` and tests), ignores multi-stack extensions, and breaks when `verify.sh` is run standalone without helper files. |
| **`mypy` baseline scope & runner** | `python_version = "3.14"`, `mypy src scripts`, exclude `scripts/bootstrap/templates/`, third-party `ignore_missing_imports` overrides, capture `rc >= 2` separately | Checking `src` only (misses regressions in `scripts/`), or piping `mypy \| mypy_ratchet.py` directly with `\|\| true` (silently hides exit-2 config/syntax crashes). |
| **`sdlc_doctor.py` distribution** | Ship `verbatim` downstream via `embeds.json`, skipping `embeds.json` parity check gracefully when absent | Starter-only tool — forces downstream adopters to debug `.githooks`, `guard.json`, `docs_chain`, and stack tools manually without `make doctor`. |
| **Hygiene files & `.editorconfig`** | `LICENSE`, `SECURITY.md`, `.github/CODEOWNERS` starter-only; `.editorconfig` starter + downstream `user_owned` dotfile | Injecting `LICENSE`/`SECURITY.md`/`CODEOWNERS` into all bootstrapped repos — violates `test_bootstrap_e2e.py` tidy non-dot root file invariant (`["AGENTS.md", "CLAUDE.md", "Makefile", "README.md"]`) and imposes wrong license/owner contacts on adopter projects. |
| **Root & TS `clean:` boundaries** | Remove caches/build artifacts (`__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `dist`, `coverage`) while preserving `.venv` and `node_modules` | Deleting `.venv` / `node_modules` inside `clean` — breaks immediate `make clean && make verify` workflows when offline or iterating quickly. |

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Likelihood & Impact | Mitigation |
| :--- | :--- | :--- |
| **Pipe exit masking in `verify.sh` for `mypy`** | High (`mypy` exits `1` on baseline errors, aborting `set -euo pipefail`, or `\|\| true` hides crash exit `2`) | Capture `MYPY_OUT` + `MYPY_RC` explicitly; abort immediately on `MYPY_RC >= 2`, pass stdout to `mypy_ratchet.py` on `0` or `1`. |
| **False-positive `TODO` failure in `check_todos.py` or `test_verify_harness.py`** | Medium (test fixtures, regex literals, or empty repo with no `HEAD` / no helper script) | `verify.sh` guards `-f check_todos.py`; `check_todos.py` uses `tokenize.COMMENT` for Python, excludes `tests/` & `test_*`, handles empty `git init` and shallow history safely. |
| **`corpus.json` misses unmodified stack templates during `--update`** | High if newly added stack heredocs in `bootstrap.sh` are not harvested | Keep existing `{"hashes", "templates"}` schema (`canonical_corpus`); `harvest()` collects all stack `templates` (`Makefile`, `sdlc-ci.yml`) and static `hashes` (`verify.sh`, `.editorconfig`) once `refresh-corpus` runs on committed `bootstrap.sh`. |
| **Empty bootstrapped repos failing stack checks (`test_bootstrap_e2e.py`, `compat-py39`)** | High (`--stack=typescript`/`go` tested before user adds `package.json`/`go.mod`) | Gate stack-specific checks on manifest existence (`package.json`, `tsconfig.json`, `go.mod`, `Cargo.toml`) while keeping SDLC gates unconditional; fail on missing binary only when its manifest exists. |
| **Literal `Python 3.9` mention breaking `check_agents_md.py`** | Medium if added to `AGENTS.md`/`README.md` | Document minimum stdlib version in directives as `` `python3` >= 3.9 `` or `zero-dependency stdlib` instead of `Python 3.9`, enforced in Track 4 checks. |
| **Unmeasured `mypy-baseline.json` until Stage 3 `uv sync`** | Certain (offline spec time lacks `mypy` package) | Track 1 runs `uv add --dev mypy`, `uv lock`, `uv sync --dev`, and captures genuine `mypy-baseline.json` via `--update` before wiring CI enforcement. |

---

## 6. Policy, Security & Quality Constraints

- **Python 3.9+ Stdlib Portability**: `scripts/check_todos.py`, `scripts/check_affected_tests.py`, `scripts/mypy_ratchet.py`, `scripts/sdlc_doctor.py`, and all inline `PY_*` heredocs in `scripts/bootstrap/template.sh` MUST pass `tests/unit/test_py39_compat.py` (no PEP 604 `X | Y` runtime annotations without `from __future__ import annotations`, no Python 3.10+ stdlib like `tomllib` / `match`).
- **Read-Only Doctor & No Secret Leakage**: `sdlc_doctor.py` performs zero writes and zero network calls; `check_todos.py` never prints secret env vars; `SECURITY.md` avoids hardcoding tokens or private workstation paths.
- **Verification Gate**: Stage 3 completion requires `make verify`, `make doctor`, `make eval`, and Stage 4 fresh `verifier` approval before opening a PR.

---

## 7. Adversarial Review & Sign-Off

- [x] **Spec Gate Verdict**: PASSED by `adversarial-review` (stateless Goldfish review; Pass 1 board #116, Pass 2 board #120)
- [x] All Gherkin scenarios cover happy path, failure/rejection, and shallow/empty fallbacks (verified in Pass 2 #120)
- [x] Parallel track ownership is 100% file-disjoint with explicit integration order under `enable_stop_gate: true` (verified in Pass 2 #120)
- [x] **Sign-off**: Approved by Maintainer on 2026-12-05 (explicit chat instruction; `status: approved`, `approved_by: Maintainer`, `approved_on: 2026-12-05`)
- **Ready for Stage 2b (Plan)**: [`2026-12-04-stack-native-scaffolds-and-dx-plan.md`](../plans/2026-12-04-stack-native-scaffolds-and-dx-plan.md)
