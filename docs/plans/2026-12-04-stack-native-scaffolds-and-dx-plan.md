---
slug: stack-native-scaffolds-and-dx
kind: plan
status: shipped
shipped: 326761d
approved_by: Maintainer
approved_on: 2026-12-05
parent: docs/specs/2026-12-04-stack-native-scaffolds-and-dx-design.md
---

# Plan: Stack-Native Scaffolds and Developer Experience

**Linked Spec**: [`2026-12-04-stack-native-scaffolds-and-dx-design.md`](../specs/2026-12-04-stack-native-scaffolds-and-dx-design.md)  
**Author**: Architect Agent (`p4-architect`)  
**Date**: 2026-12-04  
**Approval**: Approved by Maintainer on 2026-12-05 (explicit chat instruction)  

---

## 1. Scope & Strategy

- **Objective**: Implement all six pillars of the approved Phase 4 spec (`2026-12-04-stack-native-scaffolds-and-dx-design.md`):
  - **a**: Stack-native downstream templates (`python`, `typescript`, `go`, `rust`, `generic`) for `Makefile`, `verify.sh`, and `sdlc-ci.yml`; `--stack` validation & `"stack"` manifest persistence; non-destructive `clean:` targets in root and bootstrapped Makefiles.
  - **b**: Generalized `scripts/check_affected_tests.py` supporting `code_prefixes`, expanded TS/JS workspaces, Go package & Rust `[package]`-scoped crate targets, `--run` alias / `--staged` / `--json`, and stdlib `python3 -m unittest` fallback.
  - **c**: Diff-scoped `TODO` / `FIXME` gate via pure-stdlib `scripts/check_todos.py`, wired into root `scripts/verify.sh` and all 5 stack `verify.<stack>.sh` scripts.
  - **d**: `mypy` dev dependency + `[tool.mypy]` (`python_version = "3.14"`), captured `mypy-baseline.json`, and safe `rc >= 2` ratchet enforcement via `scripts/mypy_ratchet.py` in root `Makefile` / `scripts/verify.sh` / CI.
  - **e**: Pure-stdlib read-only `scripts/sdlc_doctor.py` (`make doctor`, `--json`, `--strict`, 10 checks), shipped downstream via `embeds.json`.
  - **f**: Starter hygiene files (`LICENSE`, `SECURITY.md`, `.github/CODEOWNERS`) plus starter + downstream `user_owned` `.editorconfig`.
- **Strategy**: Pre-Flight Group 0 (`enable_stop_gate: false` transient Stop-gate coordination), strict Red -> Green -> Verify TDD across three file-disjoint Phase A parallel tracks (`Tracks 1–3`), sequential Phase B integration (`Track 4`: `embeds.json` packing, root `Makefile`/docs sync, Stop-gate restoration, full `make verify`, implementation commit, and post-commit `refresh-corpus` + rebuild), followed by Stage 5 Ship (`pr-review` only).
- **Estimated Execution Groups**: 13 groups total (`Group 0` pre-flight -> `Groups 1–3` Track 1 `||` `Groups 4–5` Track 2 `||` `Groups 6–7` Track 3 -> `Groups 8–11` Track 4 sequential -> `Group 12` Stage 5 Ship).
- **Callers & Blast Radius** (CodeGraph absent — `.codegraph/` missing; inspected via targeted search on `21238de`):
  - `scripts/verify.sh`: invoked by `Makefile` (`verify`, `verify-fast`), `.githooks/pre-commit`, `.github/workflows/ci.yml` (`verify` job), and `tests/unit/test_verify_harness.py` (which copies ONLY `scripts/verify.sh` into an empty `git init` directory with no `HEAD` and no helper scripts -> Step 4 `check_todos.py` and `mypy-baseline.json` checks MUST keep `[ -f ... ]` guards).
  - `scripts/check_affected_tests.py`: invoked by `tests/unit/test_check_affected_tests.py` and `tests/unit/test_sdlc_layout_resolution.py` (from `repo/docs` cwd using `--dry-run --working-tree`); packed verbatim (`check-affected-tests`); scanned by `tests/unit/test_py39_compat.py`. Existing default behavior executes unless `--dry-run` is passed — `--run` is added as an explicit alias alongside `--staged` and `--json` so both legacy callers and `verify.<stack>.sh` work cleanly.
  - `scripts/mypy_ratchet.py`: invoked by `tests/unit/test_mypy_ratchet.py`; listed in `SDLC_SCRIPT_NAMES` and packed verbatim (`mypy-ratchet`); scanned by `tests/unit/test_py39_compat.py`.
  - `pyproject.toml`: validated by `tests/unit/test_packaging.py` and `scripts/check_agents_md.py` (`[tool.mypy] python_version` MUST equal `"3.14"` to match `requires-python = ">=3.14"`).
  - `.github/workflows/ci.yml`: validated strictly by `tests/unit/test_workflows.py`. `verify` job already configures `actions/checkout@v7` with `fetch-depth: 0`, `astral-sh/setup-uv@v7`, `actions/setup-python@v7`, and runs `make verify` + `make eval`; no `.github/workflows/ci.yml` edit is required.
  - `scripts/bootstrap/template.sh`, `scripts/bootstrap/embeds.json`, `bootstrap.sh`, `scripts/bootstrap/corpus.json`: packed/checked by `scripts/build_bootstrap.py`, `tests/unit/test_bootstrap_embed_parity.py` (parity counts change from `35` verbatim / `13` tokenized to `38` verbatim / `13` tokenized; `23` template -> `35` template, `86` total), `tests/unit/test_bootstrap_cli.py`, and `tests/integration/test_bootstrap_e2e.py` (asserts tidy non-dot root files `== ["AGENTS.md", "CLAUDE.md", "Makefile", "README.md"]`, exact `sdlc-ci.yml` job display names `"Docs & SDLC Gates (zero-dependency)"` and `"Verify Review Policies & Harness"`, `.sdlc/scripts/` expected file set, and `--stack=typescript`/`--stack=go` empty-repo `make verify`).
  - `Makefile`, `bootstrap.sh`, `scripts/`: listed in `sdlc-surface.json` triggers, so `docs/FEATURE-MAP.md` §§2, 3, and 4 MUST be updated in Track 4 (`scripts/check_feature_map.py`). Keep `**Verified against \`4a68fc7\` (2026-12-04).**` unchanged in the implementation commit; Stage 5 Ship updates the stamp to `<sha>` and adds the Phase 4 row to `docs/plans/00-ROADMAP.md`.
  - `AGENTS.md`, `README.md`, `Makefile`, `scripts/bootstrap/templates/AGENTS.md`: checked by `scripts/check_agents_md.py` (rejects literal `Python <X.Y>` != `3.14` — phrase minimum runtime as `` `python3` >= 3.9 ``), `scripts/agent_surfaces.py check` (rules 1–11), `tests/unit/test_readme_cleanliness.py` (`img.shields.io`, `3.14`, `uv`, `codegraph`, `ONBOARDING.md`), `tests/unit/test_docs_alignment.py` (`RETIRED` tokens), and `tests/unit/test_bootstrap_cli.py::test_makefile_without_args_shows_help` (`"AI-Native SDLC Lifecycle Commands:"`, `"make help"`, `"make verify"`).
  - `sdlc-guard.json`: has `"enable_stop_gate": true` at `21238de`. Group 0 transiently sets `"enable_stop_gate": false` while Phase A workers modify packed scripts so Stop-hook `build_bootstrap.py --check` drift does not trap Phase A turns in retry loops; Group 10 restores `"enable_stop_gate": true` before verification and commit (`0` net diff on `sdlc-guard.json`).
- **Zero-Decision Settled Contracts**: Every schema, CLI flag, exit code, regex/tokenizer rule, stack recipe, embed ID, and fallback behavior follows spec §3.3.A–F verbatim with zero open decisions.

---

## 2. File Change Map

*Target Scope & File Boundary (`Create | Modify | Delete`) & Zero-Decision Rule: every path below belongs to exactly one track. Parallel Phase A tracks (1, 2, 3) do not touch any file outside their assigned rows, and do not run repo-wide `make verify`, `build_bootstrap.py --check`, or repo-wide `ruff`.*

| Path | Change Type | Track | Purpose / Description |
| :--- | :--- | :--- | :--- |
| `sdlc-guard.json` | Modify (transient) | Pre-Flight / 4 | Group 0 sets `"enable_stop_gate": false` before Phase A; Group 10 restores `"enable_stop_gate": true` prior to commit (`0` net commit diff) |
| `pyproject.toml` | Modify | 1 | Add `license = "MIT"`, `"mypy>=1.14.0"` to `[dependency-groups] dev`, `[tool.mypy]` (`python_version = "3.14"`, excludes `scripts/bootstrap/templates/`), third-party `ignore_missing_imports` overrides |
| `uv.lock` | Modify | 1 | Regenerated via `uv lock && uv sync --dev` including `mypy` |
| `mypy-baseline.json` | Create | 1 | Captured via `uv run mypy src scripts \| python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json --update` |
| `scripts/check_todos.py` | Create | 1 | Pure-stdlib Python >= 3.9 diff-scoped `TODO` / `FIXME` gate (Python `tokenize.COMMENT`, quote/backtick-aware non-Python scan, `sdlc:allow-todo`, shallow/empty git fallback, `--staged`, `--json`) |
| `scripts/check_affected_tests.py` | Modify | 1 | Read guard `code_prefixes` (preserving `src_dir=` default compatibility), expand JS/TS monorepo workspaces, add Go package & Rust `[package]`-scoped crate discovery, add `--run`/`--staged`/`--json`, offline `uv` probe, `unittest` fallback |
| `scripts/mypy_ratchet.py` | Modify | 1 | Normalize backslash separators (`\\` -> `/`) in `parse()`; keep Python 3.9+ compatibility |
| `scripts/verify.sh` | Modify | 1 | Step 2 full-mode `uv run mypy src scripts` with `rc >= 2` crash abort piped to `mypy_ratchet.py` (when `pyproject.toml` + `mypy-baseline.json` exist); Step 4 `[ -f ... ]`-guarded `check_todos.py` gate |
| `tests/unit/test_check_todos.py` | Create | 1 | Red/Green tests for TODO comments vs literals/regexes/docs/tests/`sdlc:allow-todo`/shallow/empty git/deleted files/`--staged`/`--json` |
| `tests/unit/test_check_affected_tests.py` | Modify | 1 | Preserve `(char)` discovery test; add Red tests for `code_prefixes`, TS nested workspace, Go/Rust targets, `--run`, `--json`, `unittest` fallback |
| `tests/unit/test_mypy_ratchet.py` | Modify | 1 | Preserve `(char)` ratchet test; add Red tests for backslash path normalization and empty stdin |
| `tests/unit/test_verify_harness.py` | Modify | 1 | Preserve `(char)` isolated harness & pre-commit tests; add Red tests for `verify.sh` TODO failure, `sdlc:allow-todo`, `mypy` rc 1 pass/fail & rc 2 abort |
| `tests/unit/test_packaging.py` | Modify | 1 | Preserve `(char)` metadata tests; add Red assertions for `license = "MIT"`, `mypy` dev dep, `[tool.mypy] python_version = "3.14"` |
| `scripts/sdlc_doctor.py` | Create | 2 | Pure-stdlib Python >= 3.9 read-only 10-check workspace health diagnostic (`--repo`, `--json`, `--strict`) |
| `LICENSE` | Create | 2 | Starter-only MIT License (`Copyright (c) 2026 Antigravity Team`) |
| `SECURITY.md` | Create | 2 | Starter-only security policy (`sdlc@antigravity.ai`, 72h SLA, secret-scanning boundary) |
| `.github/CODEOWNERS` | Create | 2 | Starter-only owner routes (`* @antigravity-ai/maintainers` + fork-customization header) |
| `.editorconfig` | Create | 2 | Cross-editor formatting config (starter + downstream `user_owned` embed) |
| `tests/unit/test_sdlc_doctor.py` | Create | 2 | Red/Green tests for 10 checks, `--json` schema, `--strict`, zero side effects, `.sdlc/boundaries.json`, `--repo`/`--root` forwarding, `companion_plugins` info-only, downstream `embeds.json` skip |
| `tests/unit/test_repo_hygiene.py` | Create | 2 | Red/Green assertions for `LICENSE`, `SECURITY.md`, `.github/CODEOWNERS`, `.editorconfig` content and rules |
| `scripts/bootstrap/templates/Makefile` | Delete | 3 | Replaced by 5 stack-native `Makefile.<stack>` templates |
| `scripts/bootstrap/templates/verify.sh` | Delete | 3 | Replaced by 5 stack-native `verify.<stack>.sh` templates |
| `scripts/bootstrap/templates/sdlc-ci.yml` | Delete | 3 | Replaced by 5 stack-native `sdlc-ci.<stack>.yml` templates |
| `scripts/bootstrap/templates/Makefile.python` | Create | 3 | Python-native Makefile with `verify-fast`, `doctor`, `[ -d "tests" ]`-guarded `pytest`/`unittest`, `ruff`, `mypy` ratchet, non-destructive `clean:` |
| `scripts/bootstrap/templates/Makefile.typescript` | Create | 3 | TypeScript-native Makefile (`pnpm`/`npm`, `./node_modules/.bin/tsc` first, `eslint`/`vitest`, `verify-fast`, `doctor`, `clean:` preserving `node_modules`) |
| `scripts/bootstrap/templates/Makefile.go` | Create | 3 | Go-native Makefile (`go test ./...`, `go vet ./...`, `gofmt`, `verify-fast`, `doctor`, `clean:`) |
| `scripts/bootstrap/templates/Makefile.rust` | Create | 3 | Rust-native Makefile (`cargo test`, `cargo clippy`/`fmt`, `verify-fast`, `doctor`, `clean:`) |
| `scripts/bootstrap/templates/Makefile.generic` | Create | 3 | Generic Makefile (`unittest` / `scripts/test.sh` when present, `verify-fast`, `doctor`, `clean:`) |
| `scripts/bootstrap/templates/verify.python.sh` | Create | 3 | Zero-token `BASH_SOURCE[0]` Python verify script (`--fast`, preserved hooks/feature-map/`bash -n`, `[ -d "tests" ]` guard, `check_todos.py`) |
| `scripts/bootstrap/templates/verify.typescript.sh` | Create | 3 | Zero-token `BASH_SOURCE[0]` TypeScript verify script (`--fast`, preserved governance/hooks, `tsc`/`eslint`/`vitest`, `check_todos.py`) |
| `scripts/bootstrap/templates/verify.go.sh` | Create | 3 | Zero-token `BASH_SOURCE[0]` Go verify script (`--fast`, preserved governance/hooks, `gofmt -l`/`go vet`/`go test`, `check_todos.py`) |
| `scripts/bootstrap/templates/verify.rust.sh` | Create | 3 | Zero-token `BASH_SOURCE[0]` Rust verify script (`--fast`, preserved governance/hooks, `cargo fmt --check`/`clippy`/`cargo test`, `check_todos.py`) |
| `scripts/bootstrap/templates/verify.generic.sh` | Create | 3 | Zero-token `BASH_SOURCE[0]` generic verify script (`--fast`, preserved governance/hooks, `py_compile`/`node -c`, `unittest`, `check_todos.py`) |
| `scripts/bootstrap/templates/sdlc-ci.python.yml` | Create | 3 | Stack CI (`checkout@v7` `fetch-depth: 0`, `setup-python@v7`, `setup-uv@v7`, `uv.lock`-gated `--locked`, preserved `docs` checks & job names) |
| `scripts/bootstrap/templates/sdlc-ci.typescript.yml` | Create | 3 | Stack CI (`checkout@v7` `fetch-depth: 0`, `setup-python@v7`, `setup-node@v7`, `pnpm/action-setup@v6`, preserved `docs` checks & job names) |
| `scripts/bootstrap/templates/sdlc-ci.go.yml` | Create | 3 | Stack CI (`checkout@v7` `fetch-depth: 0`, `setup-python@v7`, `setup-go@v7`, preserved `docs` checks & job names) |
| `scripts/bootstrap/templates/sdlc-ci.rust.yml` | Create | 3 | Stack CI (`checkout@v7` `fetch-depth: 0`, `setup-python@v7`, `dtolnay/rust-toolchain@stable`, preserved `docs` checks & job names) |
| `scripts/bootstrap/templates/sdlc-ci.generic.yml` | Create | 3 | Stack CI (`checkout@v7` `fetch-depth: 0`, `setup-python@v7`, preserved `docs` checks & job names) |
| `scripts/bootstrap/templates/AGENTS.md` | Modify | 3 | Document `make verify-fast`, `make doctor`, `make clean`, and stack-native `test`/`lint`/`format` in Essential Commands |
| `scripts/bootstrap/template.sh` | Modify | 3 | `while [ $# -gt 0 ]` `--stack` validation pre-`mkdir`, `manifest.json` `"stack"`, `case "$STACK"` `: SDLC_EMBED` arms, `.editorconfig` overwrite guard + `user_owned_set` + `PRISTINE_UPGRADE`, `"check_todos.py"` + `"sdlc_doctor.py"` in `SDLC_SCRIPT_NAMES` |
| `scripts/bootstrap/embeds.json` | Modify | 4 | Add `check-todos`, `sdlc-doctor`, `editorconfig` (`verbatim` `35 -> 38`); swap 3 generic templates to 15 stack templates (`template` `23 -> 35`); `tokenized` stays `13` (`86` total) |
| `bootstrap.sh` | Modify | 4 | Rebuilt via `python3 scripts/build_bootstrap.py build` (in Group 8 and refreshed after Group 11 corpus update) |
| `scripts/bootstrap/corpus.json` | Modify | 4 | Harvested via `python3 scripts/build_bootstrap.py refresh-corpus` in Group 11 after committed `bootstrap.sh` |
| `Makefile` | Modify | 4 | Add `typecheck`, `doctor`, update `help`, refine `clean:` preserving `.venv` |
| `AGENTS.md` | Modify | 4 | Add `make doctor`, `make typecheck`, `make clean` in Essential Commands (using `` `python3` >= 3.9 `` wording if runtime noted) |
| `README.md` | Modify | 4 | Summarize stack-native scaffolds, diff TODO gate, `mypy` ratchet, `make doctor`, hygiene files (no `Python 3.9` literal) |
| `docs/FEATURE-MAP.md` | Modify | 4 / Ship | Group 9 updates §§2, 3, 4 (keeping `Verified against 4a68fc7` stamp); Stage 5 Ship refreshes stamp to `<impl_sha>` |
| `docs/INDEX.md` | Modify | 4 / Ship | Regenerated via `python3 scripts/generate_docs_index.py` |
| `tests/unit/test_bootstrap_embed_parity.py` | Modify | 4 | Update `test_parity_set_counts` to `38` verbatim / `13` tokenized; preserve all `(char)` parity checks |
| `tests/unit/test_bootstrap_cli.py` | Modify | 4 | Preserve `(char)` CLI tests; add Red assertions for invalid/missing `--stack` exit `1` pre-`mkdir` |
| `tests/unit/test_sdlc_layout_resolution.py` | Modify | 4 | Preserve `(char)` tests; add `check_todos.py` and `sdlc_doctor.py` under tidy/legacy layouts and `repo/docs` cwd without `--repo` |
| `tests/integration/test_bootstrap_e2e.py` | Modify | 4 | Preserve `(char)` tests; update `.sdlc/scripts/` expected file lists (`check_todos.py`, `sdlc_doctor.py`); assert `.editorconfig` + `user_owned` `--update` preservation; test all 5 stacks on empty + populated dirs and `--update` |
| `docs/plans/2026-12-04-stack-native-scaffolds-and-dx-plan.md` | Modify | Ship | Stage 5 `pr-review` only: tick `Ship` box and set `status: shipped` + `shipped: <impl_sha>` |
| `docs/plans/00-ROADMAP.md` | Modify | Ship | Stage 5 `pr-review` only: append Phase 4 row (`COMPLETED`, `<impl_sha>`) |

---

## 3. Micro-Stepped Execution Groups

### Pre-Flight — Execution Group 0: Coordinator Stop-Gate Coordination
- [x] **Step 0.1**: In `sdlc-guard.json`, set `"enable_stop_gate": false` (transient Phase A edit so parallel Track 1–3 edits to packed scripts do not trigger repetitive `build_bootstrap.py --check` Stop-hook loops before Track 4 integration). Verify `.venv/bin/pytest` and `.venv/bin/ruff` exist.

---

### Track 1 — Execution Group 1 (`scripts/check_todos.py` & `scripts/verify.sh` Step 4, TDD)
- [x] **Step 1.1 (Red)**: Create `tests/unit/test_check_todos.py` testing: (a) new `# TODO:` / `# FIXME:` in Python under `code_prefixes` fails exit `1`, (b) Python regex/string literals (`r"(TODO|FIXME):"`), docs (`*.md`), test files (`tests/`, `test_*.py`, `*.test.ts`), deleted files (`is_file()` false), and pre-existing lines exit `0`, (c) JS/TS backtick template strings + line comments, shell `# TODO`, `sdlc:allow-todo` opt-out, `--staged`, `--json`, shallow history fallback, empty `git init` fallback, and explicit unresolved `--base` exit `2`. In `tests/unit/test_verify_harness.py`, keep `test_verify_rejects_unknown_arguments` `(char)` and `test_pre_commit_prefers_verify_fast_when_defined` `(char)` intact; add Red tests for `verify.sh` failing on untracked added `TODO` and passing with `sdlc:allow-todo`. Run `.venv/bin/pytest tests/unit/test_check_todos.py -v` and confirm failure.
- [x] **Step 1.2 (Green)**: Implement `scripts/check_todos.py` per spec §3.3.C (Python 3.9+ stdlib-only, `_resolve_repo_root(__file__)` default `--repo`, `tokenize.COMMENT` for `.py`/`.pyi`, quote/backtick-aware comment delimiter scan for non-Python code, `sdlc:allow-todo` suppression, deleted-file guard, empty/shallow fallback). Update `scripts/verify.sh` Step 4 to replace warning-only `grep` with `[ -f "${SDLC_SCRIPTS_DIR}/check_todos.py" ]` + `python3 "${SDLC_SCRIPTS_DIR}/check_todos.py" --repo "${REPO_ROOT}" ...` (`--staged` under `--fast` when staged diff non-empty). Confirm `test_check_todos.py` and updated `test_verify_harness.py` TODO tests pass.

### Track 1 — Execution Group 2 (`scripts/check_affected_tests.py` Generalization, TDD)
- [x] **Step 2.1 (Red)**: In `tests/unit/test_check_affected_tests.py`, preserve `test_python_ast_and_ts_reverse_import_discovery_dry_run` `(char)`; add Red tests for `load_code_prefixes` beyond `src/` (`app/`, `scripts/`), monorepo `packages/*/package.json` TS discovery, `discover_go_targets`, `discover_rust_targets` (verifying `[package] name = "..."` ignores `[dependencies]`/`[workspace]` names), `--run` alias, `--staged`, `--json` schema, and `python3 -m unittest` fallback when `uv`/`pytest` are absent. Confirm new tests fail.
- [x] **Step 2.2 (Green)**: Implement updates in `scripts/check_affected_tests.py` per spec §3.3.B (preserve `src_dir=` default arg on `discover_python_tests`, probe `.venv/bin/pytest` or `uv run --no-sync pytest --version` offline before running, dotted-module conversion for `unittest`, Python 3.9+ stdlib-only). Confirm `test_check_affected_tests.py` passes cleanly.

### Track 1 — Execution Group 3 (`mypy` Dev Dependency, `mypy_ratchet.py`, Baseline & Track 1 Done, TDD)
- [x] **Step 3.1 (Red)**: Preserve `test_pyproject_toml_exists` `(char)` and `test_pyproject_conforms_to_pep621_and_python314` `(char)` in `tests/unit/test_packaging.py`; add Red assertions checking `license == "MIT"`, `"mypy>=1.14.0"` in `dev`, `[tool.mypy] python_version == "3.14"`, and template exclusion. Preserve `test_update_check_phrasing_invariance_and_new_error_rejection` `(char)` and empty-stdin baseline handling `(char)` in `tests/unit/test_mypy_ratchet.py`; add Red test for Windows backslash (`\\` -> `/`) path normalization. Add Red tests in `tests/unit/test_verify_harness.py` stubbing `mypy` exit `1` (ratchet check) vs exit `2` (abort immediately). Confirm new Red tests fail.
- [x] **Step 3.2 (Green)**: Update `pyproject.toml` per spec §3.3.D & §3.3.F; run `uv lock && uv sync --dev`. Update `scripts/mypy_ratchet.py` path separator normalization (`\\` -> `/`). Capture genuine baseline via `uv run mypy src scripts | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json --update`. Wire `mypy` ratchet into `scripts/verify.sh` full mode (guarded on `pyproject.toml` + `mypy-baseline.json`, capturing `MYPY_RC` without `--no-sync` and aborting on `MYPY_RC >= 2`). Keep `.github/workflows/ci.yml` untouched and re-verify `tests/unit/test_workflows.py` `(char)`.
- [x] **Step 3.3 (Verify Track 1 Done — scoped to Track 1 files only)**: Run:
  - `.venv/bin/pytest tests/unit/test_check_todos.py tests/unit/test_check_affected_tests.py tests/unit/test_mypy_ratchet.py tests/unit/test_verify_harness.py tests/unit/test_packaging.py tests/unit/test_workflows.py -v`
  - `.venv/bin/ruff check scripts/check_todos.py scripts/check_affected_tests.py scripts/mypy_ratchet.py tests/unit/test_check_todos.py tests/unit/test_check_affected_tests.py tests/unit/test_mypy_ratchet.py tests/unit/test_verify_harness.py tests/unit/test_packaging.py`
  - `bash -n scripts/verify.sh`
  - `/usr/bin/python3 -m py_compile scripts/check_todos.py scripts/check_affected_tests.py scripts/mypy_ratchet.py`
  - `MYPY_RC=0; MYPY_OUT="$(uv run mypy src scripts 2>&1)" || MYPY_RC=$?; [ "$MYPY_RC" -le 1 ] && printf '%s\n' "$MYPY_OUT" | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json` (must exit `0`; never masks `MYPY_RC >= 2`). Post `@coordinator [done] Track 1`.

---

### Track 2 — Execution Group 4 (`scripts/sdlc_doctor.py`, TDD)
- [x] **Step 4.1 (Red)**: Create `tests/unit/test_sdlc_doctor.py` covering: healthy repo text & `--json` output schema (`repo_root`, `layout`, `stack`, `ok`, `summary`, 10 `checks`), read-only guarantee (mtimes/git status unchanged), `git_hooks` warn when `core.hooksPath` unset, `guard_config` fail on corrupt JSON, `.sdlc/boundaries.json` detection in tidy layout, explicit `--repo <other>` / `--root <other>` propagation to Checks #6–#9 (`cwd` outside target repo), downstream `embeds.json` missing -> `bootstrap_parity` `info`, `companion_plugins` `info`-only never failing, and `--strict` promoting `warn` -> exit `1`. Run `.venv/bin/pytest tests/unit/test_sdlc_doctor.py -v` and confirm failure.
- [x] **Step 4.2 (Green)**: Implement `scripts/sdlc_doctor.py` per spec §3.3.E (Python 3.9+ stdlib-only, read-only, exit codes `0`/`1`/`2`, explicit `--repo` / `--root` args including `build_bootstrap.py --repo <repo> --check`). Confirm `test_sdlc_doctor.py` passes.

### Track 2 — Execution Group 5 (Hygiene Files, `.editorconfig` & Track 2 Done, TDD)
- [x] **Step 5.1 (Red)**: Create `tests/unit/test_repo_hygiene.py` asserting: `LICENSE` contains MIT + `Copyright (c) 2026 Antigravity Team`; `SECURITY.md` documents supported branches, `sdlc@antigravity.ai`, 72-hour SLA, and disclosure boundary; `.github/CODEOWNERS` includes fork-customization comment and `* @antigravity-ai/maintainers`; `.editorconfig` enforces `root = true`, `charset = utf-8`, `end_of_line = lf`, `indent_size = 2` on JS/TS/YAML/JSON, `tab` on `Makefile` & `*.go`, `trim_trailing_whitespace = false` on `*.md`. Confirm failure.
- [x] **Step 5.2 (Green)**: Create `LICENSE`, `SECURITY.md`, `.github/CODEOWNERS`, and `.editorconfig` per spec §3.3.F. Confirm `test_repo_hygiene.py` passes.
- [x] **Step 5.3 (Verify Track 2 Done — scoped to Track 2 files only)**: Run:
  - `.venv/bin/pytest tests/unit/test_sdlc_doctor.py tests/unit/test_repo_hygiene.py -v`
  - `.venv/bin/ruff check scripts/sdlc_doctor.py tests/unit/test_sdlc_doctor.py tests/unit/test_repo_hygiene.py`
  - `/usr/bin/python3 -m py_compile scripts/sdlc_doctor.py`
  Post `@coordinator [done] Track 2`.

---

### Track 3 — Execution Group 6 (15 Stack Templates & `templates/AGENTS.md`)
- [x] **Step 6.1**: Remove legacy `scripts/bootstrap/templates/Makefile`, `verify.sh`, and `sdlc-ci.yml`. Author all 15 stack templates under `scripts/bootstrap/templates/`:
  - `Makefile.{python,typescript,go,rust,generic}` per spec §3.3.A.3 (`verify-fast`, `doctor`, `clean:`, stack-native `test`/`lint`/`format` gated on project manifest, `./node_modules/.bin/tsc` before `PATH` in `Makefile.typescript`, `[ -d "tests" ]` guard in `Makefile.python`).
  - `verify.{python,typescript,go,rust,generic}.sh` per spec §3.3.A.4 (`0` `@...@` tokens, `BASH_SOURCE[0]` path resolution, `[--fast]`, preserved `core.hooksPath` / `check_feature_map.py` / `bash -n`, `[ -d "tests" ]` guard in Python, `[ -f "$SDLC_SCRIPTS_DIR/check_todos.py" ]` Step 4).
  - `sdlc-ci.{python,typescript,go,rust,generic}.yml` per spec §3.3.A.4 (exact job names `"Docs & SDLC Gates (zero-dependency)"` and `"Verify Review Policies & Harness"`, preserved `docs` security/home-path/traceability steps, `@v7`/`@v6`/`@stable` action pins, `uv.lock`-gated `--locked` in `sdlc-ci.python.yml`).
- [x] **Step 6.2**: Update `scripts/bootstrap/templates/AGENTS.md` Essential Commands to reflect `make verify-fast`, `make doctor`, `make clean`, and stack-native `test`/`lint`/`format`, keeping Trigger Matrix and `check_agents_md.py` Python phrasing rules intact.

### Track 3 — Execution Group 7 (`scripts/bootstrap/template.sh` & Track 3 Done)
- [x] **Step 7.1**: Update `scripts/bootstrap/template.sh`: convert arg parsing to `while [ $# -gt 0 ]`, enforce `{python,typescript,go,rust,generic}` validation before `mkdir`, persist `"stack"` in `.sdlc/manifest.json`, replace single `makefile`/`verify-sh`/`sdlc-ci` embeds with `case "$STACK"` `: SDLC_EMBED` arms, add `: SDLC_EMBED editorconfig` under `[ ! -f ".editorconfig" ] || [ "$EMIT_FORCE" = true ]`, add `".editorconfig"` to `write_manifest_file` & `run_safe_update` `user_owned_set` and `PRISTINE_UPGRADE`, add `"check_todos.py"` and `"sdlc_doctor.py"` to `SDLC_SCRIPT_NAMES`.
- [x] **Step 7.2 (Verify Track 3 Done — scoped to Track 3 files only; no `build_bootstrap.py` / `make verify`)**: Run:
  - `bash -n scripts/bootstrap/template.sh`
  - Five separate `bash -n scripts/bootstrap/templates/verify.<stack>.sh` invocations (`python`, `typescript`, `go`, `rust`, `generic`)
  - `.venv/bin/python -c` parsing all 5 `scripts/bootstrap/templates/sdlc-ci.*.yml` via `yaml.safe_load` and checking both required job display names
  - `grep -nE '@[A-Z0-9_]+@' scripts/bootstrap/templates/verify.*.sh` (plain `grep` rather than `git grep` so newly created untracked files are scanned; must return exit `1` / `0` token hits)
  - `grep -n "Python 3\.9" scripts/bootstrap/templates/AGENTS.md` (must return exit `1` / `0` hits)
  Post `@coordinator [done] Track 3`.

---

### Track 4 — Execution Group 8 (Phase B: Embeds, Bootstrap Rebuild & Parity/E2E Tests, sequential after Tracks 1–3)
- [x] **Step 8.1 (Red — Parity, CLI, Layout & E2E Tests)**:
  - Update `tests/unit/test_bootstrap_embed_parity.py`: set `test_parity_set_counts` -> `38` verbatim / `13` tokenized (fails Red before Step 8.2 rebuild), while preserving `test_every_surface_file_is_embedded_identically` `(char)`, `test_build_bootstrap_check_passes` `(char)`, `test_no_legacy_surface_heredocs_remain` `(char)`, and `test_embedded_rule_files_carry_matrix_and_import` `(char)`.
  - Update `tests/unit/test_bootstrap_cli.py`: preserve existing `(char)` CLI/help/wrapper tests (`test_bootstrap_without_args_shows_help`, `test_bootstrap_with_help_flag_shows_help`, `test_refuses_python_older_than_3_9`, `test_bootstrap_rejects_unknown_tools_token`, `test_bootstrap_safety_guard_prevents_starter_repo_overwrite`, `test_update_sdlc_wrapper_forwards_tier3_stack_and_name_flags`, `test_makefile_without_args_shows_help`); add Red assertions (before Step 8.2 `bootstrap.sh` rebuild) for `--stack=ruby`, `--stack ruby`, and trailing `--stack` exit `1` pre-`mkdir`.
  - Update `tests/unit/test_sdlc_layout_resolution.py`: preserve `(char)` layout/guard/bash resolution tests; extend `test_python_gate_scripts_resolve_root_and_configs_under_sdlc_and_legacy` to test `check_todos.py` and `sdlc_doctor.py` under both tidy and legacy layouts from `repo/docs` cwd without `--repo`.
  - Update `tests/integration/test_bootstrap_e2e.py`: preserve existing `(char)` tests including `test_default_typescript_scaffold_passes_verify_and_eval` `(char)` and legacy `10e955f` `--update` tests `(char)`; update expected `.sdlc/scripts/` file lists with `check_todos.py` and `sdlc_doctor.py` (fails Red before Step 8.2 rebuild), assert `.editorconfig` dotfile + `user_owned` `--update` preservation, and test all 5 stacks on empty skeletons and manifest-populated projects plus `make clean` and manifest-tracked / `10e955f` `--update` migrations. *(Note: `corpus.json` does not contain Phase 4 stack hashes until `Step 11.1`; any un-manifested Phase 4 `corpus.json` match assertion belongs in `Step 11.1` after `refresh-corpus`.)*
- [x] **Step 8.2 (Green)**: Update `scripts/bootstrap/embeds.json` (add `check-todos`, `sdlc-doctor`, `editorconfig` verbatim `35 -> 38`; replace 3 generic templates with 15 stack templates `23 -> 35`; `13` tokenized = `86` total). Run `python3 scripts/build_bootstrap.py build && python3 scripts/build_bootstrap.py --check`.
- [x] **Step 8.3 (Verify)**: Run `.venv/bin/pytest tests/unit/test_bootstrap_embed_parity.py tests/unit/test_bootstrap_cli.py tests/unit/test_sdlc_layout_resolution.py tests/unit/test_py39_compat.py tests/integration/test_bootstrap_e2e.py -v` (`test_py39_compat.py` `(char)` scans all `scripts/*.py` and `PY_*` heredocs) and confirm exit `0`.

### Track 4 — Execution Group 9 (Root `Makefile`, Directives, `FEATURE-MAP.md` & Surface Sync)
- [x] **Step 9.1**: Update root `Makefile` (`typecheck`, `doctor`, `help`, refined `clean:` preserving `.venv` and keeping `test_makefile_without_args_shows_help` `(char)` phrases `"AI-Native SDLC Lifecycle Commands:"`, `"make help"`, `"make verify"`), `AGENTS.md` (Essential Commands including `make doctor`, `make typecheck`, `make clean`, avoiding literal `Python 3.9` and preserving `test_docs_alignment.py` `(char)`), `README.md` (stack-native scaffolds, diff TODO gate, `mypy` ratchet, `make doctor`, hygiene files; zero `Python 3.9` literal; preserving `test_readme_cleanliness.py` `(char)` badges/link/no-tree and `test_docs_alignment.py` `(char)`), and `docs/FEATURE-MAP.md` (§§2, 3, 4 counts/commands/scripts — **keep `**Verified against \`4a68fc7\` (2026-12-04).**` stamp unchanged**).
- [x] **Step 9.2**: Run `python3 scripts/agent_surfaces.py sync`, `python3 scripts/agent_surfaces.py check`, `python3 scripts/check_agents_md.py`, `python3 scripts/check_feature_map.py`, and `python3 scripts/generate_docs_index.py`. Confirm exit `0`. Also run `.venv/bin/pytest tests/unit/test_readme_cleanliness.py tests/unit/test_docs_alignment.py tests/unit/test_multi_tool_directives.py tests/unit/test_check_agents_md.py -v`.

### Track 4 — Execution Group 10 (Restore Stop Gate, Full Verification & Implementation Commit)
- [x] **Step 10.1**: Restore `"enable_stop_gate": true` in `sdlc-guard.json`; verify `git diff sdlc-guard.json` is empty.
- [x] **Step 10.2**: Run full verification sequence:
  - `make verify && make eval && make doctor`
  - `make clean && make verify` (proves non-destructive `clean:`)
  - `python3 scripts/build_bootstrap.py --check`
  - `python3 scripts/check_docs_chain.py --require-plan-for-code --base main`
  - `python3 scripts/generate_docs_index.py --check`
  - `/usr/bin/python3 -m py_compile scripts/check_todos.py scripts/check_affected_tests.py scripts/mypy_ratchet.py scripts/sdlc_doctor.py`
- [x] **Step 10.3**: Stage explicit Phase 4 paths (`git add -- <paths>`, no `-A`, no `--no-verify`) and commit implementation (`feat(p4): stack-native scaffolds, diff TODO gate, mypy ratchet, sdlc doctor, hygiene`).

### Track 4 — Execution Group 11 (Corpus Refresh & Final Rebuild)
- [x] **Step 11.1**: Run `python3 scripts/build_bootstrap.py refresh-corpus` (harvests the committed 5-stack `bootstrap.sh` heredocs, `check_todos.py`, `sdlc_doctor.py`, and `.editorconfig` into `scripts/bootstrap/corpus.json`), then `python3 scripts/build_bootstrap.py build`, then verify an un-manifested Phase 4 `--update` `corpus.json` hash match (scaffold `--stack=go`, remove `.sdlc/manifest.json`, run `bootstrap.sh --update --dry-run --yes` and confirm unmodified stack `Makefile` / `.editorconfig` resolve against `corpus.json`), then `make verify && make eval && make doctor`.
- [x] **Step 11.2**: Commit `scripts/bootstrap/corpus.json` and rebuilt `bootstrap.sh` (`chore(bootstrap): refresh release corpus for stack-native templates` -> `<impl_sha>`), and confirm clean working tree prior to Stage 4 `verifier` final audit.

---

### Execution Group 12: Ship (Stage 5, `pr-review` only)
- [x] **Ship**: `pr-review` ticks this box and, in the same edit, sets `status: shipped` and `shipped: <sha>` (`<impl_sha>`) on the feature branch before the merge. The engineer never ticks it. *(Stamped `status: shipped` / `shipped: 326761d` following `@verifier` `#152` `VERDICT: pass`, 0 findings.)*

*The same ship commit also refreshes the `docs/FEATURE-MAP.md` `Verified against` stamp to `<sha>`, adds the Phase 4 row to `docs/plans/00-ROADMAP.md` (status `COMPLETED`, SHA `<sha>`), and regenerates `docs/INDEX.md`.*

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| Live Stop gate (`enable_stop_gate: true`) interrupts Phase A turns when packed scripts drift | Medium | Group 0 sets `enable_stop_gate: false` transiently and Group 10 restores `true` (`0` net diff on `sdlc-guard.json`) |
| `mypy` baseline count unknown at `21238de` until `uv add --dev mypy` runs | Medium | Group 3 installs `mypy`, captures genuine `mypy-baseline.json` via `--update`, and validates `rc 0/1/2` behavior |
| `verify.sh` pipe exit masking on `mypy` (`rc 1` vs crash `rc 2`) under `set -euo pipefail` | High | Capture `MYPY_OUT` and `MYPY_RC` explicitly; abort on `MYPY_RC >= 2`, pipe stdout to `mypy_ratchet.py` otherwise |
| `test_verify_harness.py` isolates `scripts/verify.sh` without helpers or commits | High | Guard `check_todos.py` and `mypy-baseline.json` behind `[ -f ... ]`; `check_todos.py` handles empty `git init` and shallow history |
| `check_affected_tests.py` CLI regression on existing `--dry-run --working-tree` callers | High | Keep execution default unless `--dry-run`; add `--run` as explicit alias alongside `--staged` and `--json` |
| Empty bootstrapped scaffolds fail native tests (`pytest` exit `5` or missing `package.json`/`go.mod`) | High | Gate Python runners on `[ -d "tests" ]` and JS/TS/Go/Rust runners on manifest existence |
| `refresh-corpus` reads committed `bootstrap.sh` (`HEAD`), not dirty working tree | Medium | Group 11 runs `refresh-corpus` + `build_bootstrap.py build` right after Group 10 commits `bootstrap.sh` |
| Literal `Python 3.9` in `AGENTS.md` / `README.md` fails `check_agents_md.py` | Low | Document runtime floor as `` `python3` >= 3.9 `` in root directives and verify via `check_agents_md.py` in Group 9 |

---

## 5. Proof of Correctness & Harness

- [x] **Full Verification**: `make verify` exits 0 (`--fast` and full mode; non-destructive `make clean && make verify` exits 0). *(Verified at `326761d` in `#152`: `make verify` `436 passed, 370 subtests passed`, `make verify-fast` `387 passed, 357 subtests passed`, `make clean && make verify-fast` `387 passed, 357 subtests passed`; `make clean && make verify` verified at `9b33fe9` `436 passed, 370 subtests passed`.)*
- [x] **Diagnostics**: `make doctor` and `python3 scripts/sdlc_doctor.py --json` exit 0 with zero side effects. *(Verified at `326761d` in `#152`: `pass=9 warn=0 info=1 fail=0 ok=True`.)*
- [x] **AI Evals**: `make eval` exits 0 with dataset integrity and grader checks passing. *(Verified at `326761d` in `#152`: `5 Passed, 0 Failed`, `1` dataset SHA-256 lock, `4/4` ref, `3/3` mutants `100%`.)*
- [x] **Type Ratchet**: `MYPY_RC=0; MYPY_OUT="$(uv run mypy src scripts 2>&1)" || MYPY_RC=$?; [ "$MYPY_RC" -le 1 ] && printf '%s\n' "$MYPY_OUT" | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json` exits `0`. *(Verified at `326761d` in `#152`: `15 known, 15 allowed`.)*
- [x] **Packer & Surfaces**: `python3 scripts/build_bootstrap.py --check`, `python3 scripts/agent_surfaces.py check`, `python3 scripts/check_docs_chain.py --require-plan-for-code --base main`, `python3 scripts/generate_docs_index.py --check`, and `python3 scripts/check_feature_map.py` all exit 0. *(Verified at `326761d` in `#152`: `86 embeds`, `41` YAML artifacts, `51` citations, `4` approval stamps, `0` violations.)*
- [x] **Python 3.9 Compatibility**: `tests/unit/test_py39_compat.py` and `/usr/bin/python3 -m py_compile` pass on `check_todos.py`, `check_affected_tests.py`, `mypy_ratchet.py`, and `sdlc_doctor.py`. *(Verified at `326761d` in `#152` on `/usr/bin/python3` `3.9.6`.)*
- [x] **Zero Anti-Shortcuts**: `scripts/check_todos.py` passes with zero untracked `TODO`/`FIXME` lines in added code. *(Verified at `326761d` in `#152`: `0` TODO stubs.)*
