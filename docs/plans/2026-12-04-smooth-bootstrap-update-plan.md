---
slug: smooth-bootstrap-update
kind: plan
status: shipped
parent: docs/specs/2026-12-04-smooth-bootstrap-update-design.md
shipped: bcc931c
---

# Plan: Hardened Legacy-to-Tidy & Customized-Repo `bootstrap.sh --update` Migration

**Linked Spec**: [`2026-12-04-smooth-bootstrap-update-design.md`](../specs/2026-12-04-smooth-bootstrap-update-design.md)  
**Author**: Architect Agent  
**Date**: 2026-12-04  

---

## 1. Scope & Strategy

- **Objective**: Implement all 15 updater migration, tool-detection, idempotency, dry-run parity, wrapper-flag, and corpus fixes defined in [`2026-12-04-smooth-bootstrap-update-design.md`](../specs/2026-12-04-smooth-bootstrap-update-design.md) across `bootstrap.sh`, `scripts/bootstrap.sh`, and `scripts/update-sdlc.sh`, backed by deterministic TDD regression tests.
- **Strategy**: Vertical-slice Red -> Green -> Refactor TDD across 4 sequential execution groups. Every behavior is locked by a failing unit or integration test before editing `scripts/update-sdlc.sh` or `bootstrap.sh`; `scripts/bootstrap.sh` is synced byte-for-byte after every `bootstrap.sh` change; `docs/FEATURE-MAP.md` prose is updated in Group 1 (keeping the existing reachable stamp `07befb0` until post-commit ship-stamp in Step 4.3) so `make verify` (`check_feature_map.py`) passes at every execution group boundary.
- **Blast Radius & Callers**:
  - `bootstrap.sh` and `scripts/bootstrap.sh` (byte-identical standalone installer/updater; invoked by `scripts/update-sdlc.sh`, `tests/integration/test_bootstrap_e2e.py`, `tests/unit/test_bootstrap_cli.py`, `tests/unit/test_bootstrap_embed_parity.py`, and `docs/FEATURE-MAP.md` via `sdlc-surface.json` registry trigger `bootstrap.sh`).
  - `scripts/update-sdlc.sh` (embedded verbatim inside `bootstrap.sh` at `${SDLC_SCRIPTS_REL}/update-sdlc.sh`; invoked by target `Makefile` `update-sdlc` target and tested by `tests/unit/test_bootstrap_cli.py`, `tests/unit/test_bootstrap_embed_parity.py`, and `tests/integration/test_bootstrap_e2e.py`).
  - No changes to `src/`, `.agents/`, `.claude/`, or existing gate scripts in `scripts/` other than `scripts/bootstrap.sh` and `scripts/update-sdlc.sh`.
- **Zero-Decision Settled Contracts**:
  - Temp corpus module path: `${BOOTSTRAP_TMP_DIR}/sdlc_corpus.py` (`BOOTSTRAP_TMP_DIR="$(mktemp -d)"` created before `PY_INSPECT`, strictly outside `STAGING_DIR`, deleted in `cleanup_staging()` on `EXIT`).
  - Corpus module API: `RELEASE_CORPUS_B64`, `LAYOUT_TOKEN_VALUES`, `CORPUS_KEYS`, `sha256_bytes(data)`, `normalize_eval_manifest(data)`, `known_upstream(rel, data, *, project_name, stack)`.
  - `PY_INSPECT` header fallback order: `.sdlc/manifest.json` -> `README.md` -> `GEMINI.md` (`Project: **<name>**` / `Stack: **<stack>**`), resolved before pre-manifest `tools_csv` detection.
  - `PRISTINE_UPGRADE`: `{"AGENTS.md", "CLAUDE.md", "DSH.md", "README.md", "Makefile", ".gitignore", ".claude/settings.json", ".agents/hooks.json"}`.
  - `LAYOUT_PATH_RULES`: `r"(?<!\.sdlc/)(?<!sdlc/)(?<![\w.-])scripts/(?=(?:" + _script_alt + r")\b)"` for scripts; `r"(?:(?<=\./)|(?<![\w./-]))"` prefix for the 6 config/REVIEW rules; only the script rule runs on `.py` files (config paths in `.py` use explicit per-config guards).
  - Phase order: Phase A (moves/removals + `--dry-run` virtual map `virtual_moved`/`virtual_removed`) -> Phase B (classify/apply, structural `UNCHANGED` for `evals/manifest.json`, required empty dirs, `legacy_max_number` auto-detection for newly created `.sdlc/guard.json` or `sdlc-guard.json` across `docs/{intent,specs,plans,reviews,reports}/`, enqueue both skipped `PRISTINE_UPGRADE` and `WARN+SKIP (modified)` files in `upstream_copies`) -> Phase C (syntax-verified `bash -n`/`ast.parse`/`json.loads` rewrites on preserved `WARN+SKIP` and `SKIP (user-owned)` files, `TEXT_REWRITES` before generic path rewrites, idempotent `.gitignore` normalization) -> Post-Phase-C Finalizers (backup + `audit_eval_integrity.py --update-manifest`, conditional `upstream/` copies reusing matching prior snapshot path in advisories/manual items on no-op re-runs, `agent_surfaces.py sync`, `FEATURE-MAP.md` stamp, `generate_docs_index.py`, non-destructive `core.hooksPath`, idempotent `.sdlc/manifest.json` write never overwriting `WARN+SKIP` baseline, `agent_surfaces.py check`).
  - Wizard: `wiz_ask` `tools)` calls `compute_migration_summary`; `SDLC_MIGRATION_SUMMARY_ONLY=1` runs Phase A + staging-free Phase C preview without reading `STAGING_DIR`; wizard row label remains `"Old Gemini-era files"`.
- **Estimated Execution Groups**: 4 sequential groups.

---

## 2. File Change Map

*Target Scope & File Boundary (`Create | Modify | Delete`) & Zero-Decision Rule: Every file path below exists today or is explicitly marked `Create`. Every change maps directly to an approved spec section.*

| Path | Change Type | Purpose / Description |
| :--- | :--- | :--- |
| `docs/plans/2026-12-04-smooth-bootstrap-update-plan.md` | Create | This Stage 2b execution plan |
| `scripts/update-sdlc.sh` | Modify | Accept and forward `--with-eval-integrity`, `--with-live-gate`, `--stack=*`, `--name=*` and document them in `--help` |
| `bootstrap.sh` | Modify | Sync embedded `update-sdlc.sh`, add `BOOTSTRAP_TMP_DIR/sdlc_corpus.py`, refresh `RELEASE_CORPUS_B64` through `d85bc47`, fix pre-manifest `PY_INSPECT` tool inference & wizard refresh, implement 3-phase + post-Phase-C `run_safe_update` with virtual `--dry-run` map, syntax-verified Phase C patcher, structural `evals/manifest.json` handling, idempotent `.gitignore`/manifest/`upstream/`, and non-destructive `core.hooksPath` |
| `scripts/bootstrap.sh` | Modify | Byte-identical mirror of `bootstrap.sh` (`cp bootstrap.sh scripts/bootstrap.sh`) |
| `tests/unit/test_bootstrap_embed_parity.py` | Modify | Add `scripts/update-sdlc.sh` to `_parity_set()` |
| `tests/unit/test_bootstrap_cli.py` | Modify | Add unit test for `scripts/update-sdlc.sh` forwarding `--with-eval-integrity`, `--with-live-gate`, `--stack=*`, `--name=*` |
| `tests/integration/test_bootstrap_e2e.py` | Modify | Add end-to-end tests for Scenarios 1.1–1.3, 2.1–2.3, 3.1–3.2, and 4.1–4.3 |
| `docs/FEATURE-MAP.md` | Modify | Update §3 (`bootstrap.sh`) and §4 (`scripts/update-sdlc.sh`) prose in Group 1; update `Verified against` commit stamp in Step 4.3 after the implementation commit |
| `docs/plans/00-ROADMAP.md` | Modify | Add completed milestone row in Step 4.3 at ship time |
| `docs/INDEX.md` | Modify | Regenerated via `python3 scripts/generate_docs_index.py` |

---

## 3. Micro-Stepped Execution Groups

### Execution Group 1: `scripts/update-sdlc.sh` Flag Forwarding, Embed Parity & Feature Map Prose (TDD)
- [x] **Step 1.1 (Red)**:
  - In `tests/unit/test_bootstrap_embed_parity.py`, append `"scripts/update-sdlc.sh"` to `_parity_set()`.
  - In `tests/unit/test_bootstrap_cli.py`, add `test_update_sdlc_wrapper_forwards_tier3_stack_and_name_flags`: copy `scripts/update-sdlc.sh` into `<tmpdir>/.sdlc/scripts/update-sdlc.sh`, create an executable `<tmpdir>/stub_bootstrap.sh` that prints its `$@` arguments one per line, invoke `bash <tmpdir>/.sdlc/scripts/update-sdlc.sh --from=<tmpdir>/stub_bootstrap.sh --with-eval-integrity --with-live-gate --stack=python --name=Demo --dry-run --yes`, assert exit 0 and argv equals `[str(<tmpdir>), "--update", "--with-eval-integrity", "--with-live-gate", "--stack=python", "--name=Demo", "--dry-run", "--yes"]`, and assert `--help` lists all 4 flags.
  - Run `uv run pytest tests/unit/test_bootstrap_cli.py tests/unit/test_bootstrap_embed_parity.py -v` and confirm the new CLI test fails (Red).
- [x] **Step 1.2 (Green)**:
  - Update `scripts/update-sdlc.sh` `usage()` and option `case` (`--with-eval-integrity|--with-live-gate|--stack=*|--name=*`) to accept and append those flags to `PASS_ARGS`.
  - Sync the exact updated `scripts/update-sdlc.sh` into `bootstrap.sh` (`cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/update-sdlc.sh"`) and mirror `cp bootstrap.sh scripts/bootstrap.sh`.
  - Update `docs/FEATURE-MAP.md` §3 and §4 prose (keeping the existing reachable stamp `07befb0`) so `check_feature_map.py` stays green across Groups 1–3.
- [x] **Step 1.3 (Refactor / Verify)**:
  - Run `uv run pytest tests/unit/test_bootstrap_cli.py tests/unit/test_bootstrap_embed_parity.py -v` and `make verify`. Confirm green.

### Execution Group 2: Shared Corpus Module, Refreshed Corpus, Pre-Manifest `PY_INSPECT` & Wizard Refresh (TDD)
- [x] **Step 2.1 (Red)**:
  - In `tests/integration/test_bootstrap_e2e.py`, add failing E2E tests covering:
    - Scenario 3.1: `10e955f` `--update --yes` WITHOUT `--tools` removes untouched `DSH.md`, `CODEX.md`, `.cursorrules`, `.github/copilot-instructions.md`, does NOT create `.codex/agents/` or `.github/agents/`, and sets `manifest["tools"] == ["antigravity", "claude"]`.
    - Scenario 3.2 (pre-manifest custom + manifest-enabled): (a) `10e955f` with locally customized `DSH.md` running `--update --yes` without `--tools` auto-detects `"dsh"` and keeps the customized `DSH.md`; (b) a manifest-backed repo (`9766f28` or fresh tidy install with `--tools=dsh` and untouched `DSH.md`) running `--update --yes` WITHOUT `--tools` keeps `"dsh"` in `manifest["tools"]` and keeps `DSH.md` on disk.
    - Scenario 2.3 (`92c63bc` custom `--name=CustomLegacy --stack=go` without `README.md`): `PY_INSPECT` reads `GEMINI.md` headers so untouched `GEMINI.md` is recognized and removed.
    - Wizard tool-toggle refresh: changing row `3` (`tools`) in the interactive wizard refreshes the displayed migration preview count before proceeding.
  - Run `uv run pytest tests/integration/test_bootstrap_e2e.py -k "pre_manifest_prunes_unused_tools or dsh_preserved or 92c63bc or wizard_tools_refreshes"` and confirm tests fail (Red).
- [x] **Step 2.2 (Green)**:
  - In `bootstrap.sh`:
    - Add `BOOTSTRAP_TMP_DIR=""`, create it with `mktemp -d` before `PY_INSPECT` (strictly separate from `STAGING_DIR`), and remove both `STAGING_DIR` and `BOOTSTRAP_TMP_DIR` inside `cleanup_staging()`.
    - Implement `write_corpus_module()` writing `${BOOTSTRAP_TMP_DIR}/sdlc_corpus.py` containing refreshed `RELEASE_CORPUS_B64` (generated programmatically from full `git rev-list HEAD -- bootstrap.sh` history through `main @ d85bc47`, including `scripts/update-sdlc.sh`, `92c63bc` `GEMINI.md`, and structural normalized `evals/manifest.json` hashes), `LAYOUT_TOKEN_VALUES`, `CORPUS_KEYS`, `sha256_bytes`, `normalize_eval_manifest`, and `known_upstream`.
    - Update `PY_INSPECT` to import `sdlc_corpus` from `BOOTSTRAP_TMP_DIR`, extract `project_name` and `stack` first (with `GEMINI.md` header fallback when `README.md` is absent), and detect pre-manifest optional tools only when an adapter directory exists or the legacy file fails `known_upstream(...)`.
    - Update `run_safe_update` to import `sdlc_corpus` from `BOOTSTRAP_TMP_DIR` instead of duplicating `RELEASE_CORPUS_B64`.
    - In `wiz_ask` `tools)` case, call `compute_migration_summary` when `$csv != $before`.
  - Sync `cp bootstrap.sh scripts/bootstrap.sh`.
- [x] **Step 2.3 (Refactor / Verify)**:
  - Run the new tests plus existing wizard/update tests and `make verify`. Confirm green.

### Execution Group 3: 3-Phase `run_safe_update`, Virtual `--dry-run` Map, Syntax-Verified Phase C Patcher & Post-Phase-C Finalizers (TDD)
- [x] **Step 3.1 (Red)**:
  - In `tests/integration/test_bootstrap_e2e.py`, add failing E2E tests covering:
    - Scenario 1.1: Legacy `10e955f` repo with locally customized `scripts/check-artifacts.sh`, `scripts/verify.sh` (including a real unit test in `tests/` that must execute and pass, plus `./boundaries.json` / `./sdlc-surface.json` checks), `scripts/generate_docs_index.py`, `scripts/check_feature_map.py`, `scripts/check-control-bands.py`, `scripts/install-hooks.sh`, and `scripts/check_agents_md.py` -> `--update --yes` moves and patches all 7 scripts, preserves local edits, saves `.sdlc/.backup/<ts>/upstream/.sdlc/scripts/*`, regenerates `docs/INDEX.md` after Phase C, and passes `make verify`, `make audit`, `make check-bands` while proving `tests/` actually executed.
    - Scenario 1.2: Already-migrated `layout: "tidy"` repo with single-parent `.sdlc/scripts/verify.sh`, `.sdlc/scripts/check-control-bands.py`, and `.gemini/` in `evals/manifest.json` self-heals on `--update --yes` and passes `make verify` and `make eval`.
    - Scenario 1.3: Moved customized `scripts/verify.sh` containing both a legacy `ROOT_DIR=..` trigger and invalid Bash syntax, plus `scripts/check-control-bands.py` containing both a legacy `parent.parent` trigger and invalid Python syntax -> Phase C enters syntax validation, refuses to write invalid syntax, leaves exact original disk bytes untouched, and emits `[MANUAL MIGRATION]` naming the existing `.sdlc/.backup/<timestamp>/upstream/.sdlc/scripts/<name>` copy.
    - Scenario 2.1: Clean `10e955f` with `--with-eval-integrity --with-live-gate` -> `--update --yes` passes `make verify`, `make eval`, `make audit`, and `python3 .sdlc/scripts/verify_live_receipt.py --mint`.
    - Scenario 2.2: Customized `evals/eval-config.json` + (a) untouched `evals/manifest.json` and (b) customized `evals/manifest.json` (with custom `forbidden_tokens` and `scan_dirs: [".gemini/skills", ".gemini/agents", "src"]`) -> Run 1 backs up `evals/manifest.json`, cleans `.gemini/`, refreshes digest, passes `make verify` & `make eval`; Run 2 classifies untouched as `UNCHANGED` and customized as `WARN+SKIP (modified)` with zero disk writes and zero new backup dirs.
    - Scenario 2.3: Missing `docs/reviews/` (`92c63bc`) created automatically; pre-YAML numbered docs in `docs/specs/001..004-*.md` and `docs/reports/005-*.md` auto-set `legacy_max_number: 5` on freshly created `.sdlc/guard.json` and `sdlc-guard.json` (`--keep-layout`).
    - Scenario 4.1: Customized `.gitignore` (with `!.claude/agents/`, `!.claude/commands/`, `!.claude/skills/`, plus custom entries) normalizes idempotently to `!.claude/skills` + `!.claude/agents` + `.sdlc/.backup/`, passes `agent_surfaces.py check`, and emits 0 rewrites on Run 2.
    - Scenario 4.2: Customized `.githooks/pre-commit`, `.githooks/pre-push`, `.github/workflows/{artifact-integrity,ai-evals,ai-pr-review}.yml` (both flow and block sequence lists in `ai-evals.yml`), `evals/{run_evals.py,eval-config.json,README.md}` (including `"GEMINI.md"` in `run_evals.py`), `Makefile` (with `./boundaries.json`, `./sdlc-surface.json`, `SDLC_SCRIPTS ?= scripts`), `.claude/settings.json` & `.agents/hooks.json` (both customized layout rewrite AND pristine manifest-baselined `PRISTINE_UPGRADE`), `docs/references/lessons.md`, customized `CLAUDE.md` missing `@AGENTS.md` (asserts `[MANUAL MIGRATION]`), customized `AGENTS.md` missing `## SDLC Trigger Matrix` (asserts `[MANUAL MIGRATION]`), plus non-SDLC `scripts/nested/job.py` and `.github/workflows/ci.yml` -> asserts `.sdlc/surface.json` keeps `"scripts/"` + appends `".sdlc/scripts/"` and `.sdlc/live-suites.json` keeps `"scripts/*.py"` + appends `".sdlc/scripts/*.py"`; under `--keep-layout`, asserts `.githooks/{pre-commit,pre-push}` and `evals/README.md` do NOT rewrite `scripts/` to `.sdlc/scripts/`.
    - Scenario 4.3 + staging-free summary: Custom `core.hooksPath=.husky` preserved with advisory (switched only under `--force`); `--dry-run` on customized legacy repo makes zero disk changes while matching real-run classifications (`UPDATE`/`WARN+SKIP`/`SKIP`, never false `CREATE`) and `[REWRITE]`/`[MKDIR]` previews; `SDLC_MIGRATION_SUMMARY_ONLY=1` with `"/nonexistent-staging"` reports non-zero Phase C `REWRITE` and `MANUAL` counts; consecutive second `--update --yes` makes zero file writes (including `.sdlc/manifest.json`) and zero new backup dirs.
  - Run `uv run pytest tests/integration/test_bootstrap_e2e.py -v` and confirm the new tests fail (Red).
- [x] **Step 3.2 (Green)**:
  - Refactor `run_safe_update` in `bootstrap.sh` to implement the exact Phase A -> Phase B -> Phase C -> Post-Phase-C Finalizer architecture per Spec §3.3.3–§3.3.6:
    - Idempotent `_backup(rel)` tracking pre-move source backups so original files are never overwritten by intermediate states.
    - Virtual path map (`virtual_moved`, `virtual_removed`, `_effective_path`, `_exists_effective`, `_read_effective_bytes`) shared across Phases A, B, and C for exact `--dry-run` parity and `SDLC_MIGRATION_SUMMARY_ONLY=1` staging-free Phase A + Phase C preview.
    - Fixed `LAYOUT_PATH_RULES` with `(?:(?<=\./)|(?<![\w./-]))` for configs/REVIEW.md and script-only subset for `.py` files.
    - Phase B: `PRISTINE_UPGRADE` expanded with `.claude/settings.json` and `.agents/hooks.json`; structural `UNCHANGED` check for `evals/manifest.json`; `eval_manifest_changed = True` on `evals/manifest.json` `CREATE`/`UPDATE`; append BOTH skipped `PRISTINE_UPGRADE` files AND `WARN+SKIP (modified)` managed files to `upstream_copies`; remove the premature Phase B `.gitignore` `.sdlc/.backup/` advisory (`bootstrap.sh:8679-8682`) since Phase C auto-appends `.sdlc/.backup/` (emit only if `.gitignore` is unreadable/non-UTF-8); required empty directory creation (`[MKDIR]`); `legacy_max_number` auto-detection when freshly creating `.sdlc/guard.json` or `sdlc-guard.json` scanning `docs/{intent,specs,plans,reviews,reports}/`.
    - Phase C: syntax-verified (`bash -n`, `ast.parse`, `json.loads`) patchers for preserved `.sdlc/scripts/*.{sh,py}` (including per-config Python guards and `check_agents_md.py` `PRIMARY_DIRECTIVES`), `.githooks/{pre-commit,pre-push}`, `.claude/settings.json`, `.agents/hooks.json`, `.github/workflows/*` (flow + block dedup in `ai-evals.yml`), `evals/{run_evals.py,eval-config.json,manifest.json,README.md}`, `.sdlc/{guard,surface,live-suites}.json` (using recursive `rglob` `has_non_sdlc_scripts` / `has_non_sdlc_py_scripts`), idempotent `.gitignore`, `Makefile`, `TEXT_REWRITES` before generic path substitutions on directives and living docs, and `[MANUAL MIGRATION]` advisories for missing `@AGENTS.md` / `## SDLC Trigger Matrix`.
    - Post-Phase-C Finalizers: backup + `audit_eval_integrity.py --update-manifest`, conditional `upstream/` snapshots (written only when mutations occurred or no prior `.sdlc/.backup/*/upstream/<rel>` matches `src_sha`, resolving printed advisory/manual paths to the actual existing backup path on no-op re-runs), `agent_surfaces.py sync`, `FEATURE-MAP.md` stamp, `generate_docs_index.py`, non-destructive `core.hooksPath`, idempotent `.sdlc/manifest.json` write (recording on-disk `evals/manifest.json` hash only on `CREATE`/`UPDATE`/`UNCHANGED`, skipping write when non-timestamp fields match and zero mutations occurred), and `agent_surfaces.py check`.
  - Sync `cp bootstrap.sh scripts/bootstrap.sh`.
- [x] **Step 3.3 (Refactor / Verify)**:
  - Run `/bin/bash -n bootstrap.sh scripts/bootstrap.sh scripts/update-sdlc.sh`, `cmp -s bootstrap.sh scripts/bootstrap.sh`, and `make verify`. Confirm all unit & integration tests pass cleanly.

### Execution Group 4: Final Verification, Commit & Ship Stamp
- [x] **Step 4.1**: Run `python3 scripts/generate_docs_index.py`, `make verify`, `make eval`, `make review-pr`, and `python3 scripts/check_docs_chain.py --require-plan-for-code --base main`.
- [x] **Step 4.2**: Commit implementation changes (explicit `git add -- <paths>`) on `fix/smooth-bootstrap-update` and record the short implementation commit SHA `<sha>`.
- [x] **Step 4.3**: Update `docs/FEATURE-MAP.md` `Verified against` stamp to `<sha>` (`2026-12-04`), append completed milestone row in `docs/plans/00-ROADMAP.md`, stamp this plan `status: shipped` + `shipped: <sha>`, regenerate `docs/INDEX.md`, run final `make verify && make eval`, and commit the ship-stamp update on the branch.

*After the final checkbox, set the front matter to `status: shipped` and add `shipped: <sha>` (the implementation commit) on the feature branch before merging.*

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| Regex/text rewrite on a customized script introduces invalid Bash/Python/JSON syntax | High | Validate every candidate write with `bash -n`, `ast.parse()`, or `json.loads()` before touching disk; keep original untouched and emit `[MANUAL MIGRATION]` on failure |
| Rewriting a managed file before `known_upstream()` downgrades pristine `UPDATE` to `WARN+SKIP` | High | Strict 3-phase ordering: Phase B classifies pre-patch bytes; Phase C runs strictly on files not replaced in Phase B |
| Backing up an already-moved/patched file overwrites the pre-migration original in `.sdlc/.backup/<ts>/` | High | Idempotent `_backup(rel)` skips re-backup when a file or its pre-move Phase A source is already backed up in this run |
| Python config regex corrupts `/ ".sdlc" / "bands.yaml"` or defeats fallback checks | High | Restrict `.py` files to the `scripts/<sdlc>` regex only and guard each config path rewrite with its own per-config `.sdlc` check |
| `bootstrap.sh` and `scripts/bootstrap.sh` or embedded `scripts/update-sdlc.sh` drift out of sync | High | Enforce `cmp -s bootstrap.sh scripts/bootstrap.sh` and add `scripts/update-sdlc.sh` to `tests/unit/test_bootstrap_embed_parity.py` |
| Shared corpus module placed in `STAGING_DIR` gets installed into target repo root | Medium | Isolate `sdlc_corpus.py` inside dedicated `BOOTSTRAP_TMP_DIR` outside `STAGING_DIR`, cleaned up by `trap cleanup_staging EXIT` |
| Second consecutive `--update` rewrites `.sdlc/manifest.json` or creates `.sdlc/.backup/<ts>/upstream/` | Medium | Compare non-timestamp manifest payload before writing; reuse existing `src_sha`-matching `upstream/` snapshot on no-op re-runs |
| Preserving custom `core.hooksPath` (e.g. `.husky`) conflicts with local `verify.sh`'s `.githooks` gate | Medium | Print explicit `[ADVISORY]` naming the conflict and remediation (`make init` or `--update --force`) instead of silently clobbering user hooks |
| Pre-manifest repo user genuinely used untouched `DSH.md` | Low | Backed up to `.sdlc/.backup/<ts>/DSH.md`, previewed in wizard and `--dry-run`, and restorable via `--tools=dsh` |
| Rebuilding `RELEASE_CORPUS_B64` omits a historical variant and regresses past-release upgrades | Medium | Generate corpus directly from full `git rev-list HEAD -- bootstrap.sh` history and verify against `92c63bc`, `10e955f`, and `9766f28` in E2E tests |
| Bash 4+ construct breaks macOS default `/bin/bash` (3.2) | Medium | Validate all `.sh` files with `/bin/bash -n` and check zero Bash 4+ constructs |

---

## 5. Proof of Correctness & Harness

- [x] **Parity & Bash 3.2 Syntax**: `cmp -s bootstrap.sh scripts/bootstrap.sh && /bin/bash -n bootstrap.sh scripts/update-sdlc.sh` exits 0.
- [x] **Single-Command Verification**: `make verify` exits 0 with zero lint warnings and zero test failures.
- [x] **AI Regression Evals**: `make eval` exits 0 (including dataset SHA-256 lock and grader meta-validation).
- [x] **Branch Traceability**: `python3 scripts/check_docs_chain.py --require-plan-for-code --base main` and `python3 scripts/check_feature_map.py --base main` exit 0.
- [x] **PR Diff Review**: `make review-pr` exits 0 with zero Blockers.
- [x] **Zero Anti-Shortcuts**: Zero `TODO`/`FIXME` stubs, weakened tests, or skipped assertions.
