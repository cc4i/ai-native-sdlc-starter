---
slug: brownfield-adopt-and-updater-safety
kind: plan
status: shipped
shipped: 07aa686
approved_by: Maintainer
approved_on: 2026-12-07
parent: docs/specs/2026-12-06-brownfield-adopt-and-updater-safety-design.md
---

# Plan: Brownfield Adopt, Updater Safety & Modular Bootstrap Engine

Implementation plan for [docs/specs/2026-12-06-brownfield-adopt-and-updater-safety-design.md](docs/specs/2026-12-06-brownfield-adopt-and-updater-safety-design.md), delivering [docs/intent/2026-12-06-brownfield-adopt-and-updater-safety-intent.md](docs/intent/2026-12-06-brownfield-adopt-and-updater-safety-intent.md).

---

## 1. Scope & Strategy

### 1.1 Objectives & Spec Traceability

This plan delivers all 4 user stories, Scenarios 1.1–4.4, and §3.1–§3.4 contracts from the approved Stage 2a specification:

1. **Story 1 — Modular Python 3.9+ Engine & Deterministic Zipapp Packer (Scenarios 1.1–1.3, §3.3.3, §3.4.1, §3.4.9)**:
   - Extract all inline Python heredocs and Bash logic from `scripts/bootstrap/template.sh` into pure stdlib Python 3.9+ modules under `scripts/bootstrap/engine/` (`__init__`, `__main__`, `constants`, `corpus`, `inspect_repo`, `emit`, `manifest`, `plugins`, `wizard`, `update`, `adopt`, `cli`), packed as a deterministic base64 `ZIP_DEFLATED` archive (`SDLC_PYZ_B64`) behind a slim POSIX/Bash 3.2 shim (`template.sh`).
   - Preserve top-level `SDLC_VERSION="1.1.0"` SSOT parity across `scripts/release.sh` and `.github/workflows/release.yml`, export `SDLC_BOOTSTRAP_VERSION="$SDLC_VERSION"` and `SDLC_BOOTSTRAP_PROG="$PROG_NAME"` from `template.sh` into `sdlc.pyz`, resolve them dynamically in `engine/constants.py` / `cli.py` / `manifest.py` / `wizard.py` (preserving literal `'"bootstrap_version": version'` inside packed `engine/manifest.py`), support stdin streaming (`curl | bash -s -- ...` using heredoc decode + `/dev/tty` / `SDLC_PROMPT_INPUT`), zero-dependency `--help`/zero-arg handling before checking `python3 >= 3.9`, deterministic `build` (`ZipInfo.date_time = (2026, 1, 1, 0, 0, 0)`), semantic zipapp member `--check`, dual-format `refresh-corpus` (both legacy heredoc and zipapp `SDLC_PYZ_B64` commits), `.gitattributes` (`bootstrap.sh -diff`), and `src/ai_sdlc/tools/secret_scanner.py` skip for `SDLC_PYZ_B64` blocks.
2. **Story 2 — Updater Safety & Provenance Protection (Scenarios 2.1–2.5, §3.4.3–§3.4.5)**:
   - Enforce provenance classification precedence (`sdlc-tidy` -> `sdlc-legacy` -> `foreign-sdlc` before `REVIEW.md`-only legacy fallback -> `brownfield` -> `greenfield`) so `--update` fails with exit `2` on unmanaged repos even with `--force` and directs the user to `--adopt --audit`.
   - Protect gitignored `.agents/` via `ensure_agents_unignored` (`^\s*/?\.agents(?:/(?:\*{1,2})?)?\s*(?:#.*)?$` rewritten to `.agents/*` + 3 negations, `.claude/*` trailing-slash normalization `!.claude/skills`/`!.claude/agents`, `git check-ignore -q` re-check before moves), preserve customized `MANAGED_LEGACY_AGENTS` (saving upstream snapshot under `.sdlc/.backup/<UTC>/upstream/`), enforce `_exact_regular_file` + symlink/APFS case-collision guards across Phases A/B/C, guard `SCRIPT_LAYOUT_RULE` with `if moved_sdlc_scripts:`, and apply conditional `core.hooksPath` activation (`--activate-hooks`, `--no-hooks`, custom hook preservation).
3. **Story 3 — Forward-Only Ratcheted Gates & CI Home-Path Hygiene (Scenarios 3.1–3.4, §3.4.6–§3.4.7)**:
   - Extend `.sdlc/guard.json` / `sdlc-guard.json` and ratcheted gates: `allow_inherited_root_stamps` (`--max-parents=0`, valid hex SHA, clean status, shallow-repo skip) + `feature_map_rule_from` + undated `spec_mermaid_since` consistency in `scripts/check_docs_chain.py`; `agents_md_word_ceiling` + `repo.iterdir()` exact-case check before reading `PRIMARY_DIRECTIVES` on APFS in `scripts/check_agents_md.py`; `docs_index_unspeced` (`## Shipped without any artifact`) in `scripts/generate_docs_index.py`; and NUL-safe `mapfile -d '' docs_files` PR/push-diff `docs/` home-path gate across all 6 `sdlc-ci.*.yml` templates.
4. **Story 4 — Brownfield `--adopt`, Polyglot Stack & `adopt-sdlc` Skill (Scenarios 4.1–4.4, §3.3, §3.4.2, §3.4.8–§3.4.9)**:
   - Implement `--adopt` with read-only `--audit --json` (`sdlc-adopt-audit/v1`), `--components=<baseline,surfaces,gates,ci,all>`, persistent `manifest["components"]` & `manifest["detected_stacks"]`, `surfaces`-without-`gates` hook preservation/wiring, allowlisted `code_prefixes` & Python 3.9 TOML multi-line array parser, `UNSPECED` AST/index parser, `auto_baseline_guard` defaults, `polyglot` stack detection/scaffolds (`Makefile.polyglot`, `verify.polyglot.sh`, `sdlc-ci.polyglot.yml`), `scripts/sdlc_doctor.py` polyglot + `allow_inherited_root_stamps` + `docs_index_unspeced` support, `scripts/update-sdlc.sh` flag forwarding, `.agents/skills/adopt-sdlc/SKILL.md` (`90` total embeds: `38` verbatim + `14` tokenized + `38` template), and CodaHive-shaped E2E tests.

### 1.2 Pre-Resolved Decisions & Parallel Track Invariants (Zero-Decision Contract)

- **Package Imports & Zipapp Entrypoint**: All modules under `scripts/bootstrap/engine/` target Python 3.9+ stdlib only, use intra-package relative imports (`from .constants import ...`), and keep zero runtime dependencies on `src/ai_sdlc` or third-party packages. Root zip entry `__main__.py` (generated by `build_bootstrap.py`) and `engine/__main__.py` invoke `cli.main()`.
- **Runtime Version & Program Name Env Contract (`SDLC_BOOTSTRAP_VERSION`, `SDLC_BOOTSTRAP_PROG`)**:
  - `scripts/release.sh --sync-version <ver>` updates only `pyproject.toml`, `src/ai_sdlc/__init__.py`, `scripts/bootstrap/template.sh` (`SDLC_VERSION="<ver>"`), and rebuilds `bootstrap.sh` (`build_bootstrap.py build`) — it does NOT rewrite `scripts/bootstrap/engine/constants.py`.
  - `scripts/bootstrap/template.sh` exports `SDLC_BOOTSTRAP_VERSION="$SDLC_VERSION"` and `SDLC_BOOTSTRAP_PROG="$PROG_NAME"` (normalizing `bash`, `-bash`, `sh` to `"bootstrap.sh"`) when running `python3 "${TMP_DIR}/sdlc.pyz" "$@"`.
  - `engine/constants.py` provides fallback `SDLC_VERSION = "1.1.0"` plus `resolve_bootstrap_version() -> str` (`os.environ.get("SDLC_BOOTSTRAP_VERSION") or SDLC_VERSION`) and `resolve_bootstrap_prog() -> str` (`os.environ.get("SDLC_BOOTSTRAP_PROG") or "bootstrap.sh"`).
  - `engine/cli.py`, `engine/manifest.py` (`write_manifest` resolving `version = version or resolve_bootstrap_version()` and preserving literal `'"bootstrap_version": version'`), and `engine/wizard.py` consume `resolve_bootstrap_version()` and `resolve_bootstrap_prog()` so `--sync-version` and `curl | bash` preserve exact version and program-name reporting dynamically.
- **CLI Flag & Exit Code Contract (`engine/cli.py`, Spec §3.4.2)**:
  - **Exit `0`**: `--help`/`-h`/zero-args, `--adopt --audit [--json]`, `--adopt --dry-run`, `--update --dry-run`, clean `init`/`--update`/`--adopt`.
  - **Exit `1`**: legacy CLI errors (`--stack` unsupported/empty/missing value, unknown `--tools` or `--install-plugins`, `--no-ci` + `--with-ci`, `--interactive` + `--force`, `--dry-run` without `--update`/`--adopt`, `--interactive` without `--update`, missing target on `--update`/`--adopt`, starter-repo self-overwrite guard, missing `python3` or `< 3.9`, missing `/dev/tty` under `--interactive`).
  - **Exit `2`**: `--adopt` + `--update`; `--audit` without `--adopt` or with `--interactive`/`--force`; `--json` without `--audit`; `--components=<csv>` without `--adopt`, empty, or outside `baseline,surfaces,gates,ci,all`; `--components` including `ci` with `--no-ci` or omitting `ci` with `--with-ci`; `--activate-hooks` + `--no-hooks`; `--update` on `foreign-sdlc`/`brownfield`/`greenfield` (even with `--force`).
- **Front-Matter Parity Preservation**: `tests/unit/test_front_matter_parity.py` requires byte-identical `_front_matter_value` and `_split_front_matter` across `agent_guard.py`, `check_docs_chain.py`, `generate_docs_index.py`, and `agent_surfaces.py`, and byte-identical `_approval_stamp_problems` across `agent_guard.py` and `check_docs_chain.py`. Track B MUST NOT alter those shared helper definitions.
- **`adopt-sdlc` Tokenization & `LEGACY_TOKENS` Hygiene**: `.agents/skills/adopt-sdlc/SKILL.md` must be `<= 600` words, keep `description <= 1024` chars, include `## Do NOT use when` and `## Output checklist` (`- ` bullets), contain zero `LEGACY_TOKENS` and zero retired tokens checked by `test_docs_alignment.py`, and contain `scripts/` (never `.sdlc/scripts/`) plus `` `sdlc-guard.json` `` for `embeds.json` tokenized roundtrip parity. New test files (`tests/unit/test_bootstrap_engine.py`, `tests/unit/test_bootstrap_adopt_and_update.py`) are not in `TOKEN_SCAN_ALLOWLIST` and MUST construct any legacy harness path strings dynamically or import from `scripts.bootstrap.engine.constants`.
- **Parallel Coordination (`Group 0` + Disjoint `Tracks A/B/C` -> `Track D` -> `Track E` -> `Ship`)**:
  - Group 0 sets `"enable_stop_gate": false` in `sdlc-guard.json` before spawning parallel `share` workers; Track E restores `true`.
  - Tracks A, B, C own 100% disjoint file sets and run track-scoped verification only (`make verify` and live `bootstrap.sh` parity checks require `template.sh` + `embeds.json` + `bootstrap.sh` rebuilt together in Track D).
  - Track A `uv run mypy` runs directly on Track A paths (`uv run mypy src/ai_sdlc/tools/secret_scanner.py scripts/build_bootstrap.py scripts/bootstrap/engine`); Track B and Track D capture `MYPY_RC=0; MYPY_OUT="$(uv run mypy ... 2>&1)" || MYPY_RC=$?; if [ "$MYPY_RC" -ge 2 ]; then printf '%s\n' "$MYPY_OUT"; exit "$MYPY_RC"; fi; printf '%s\n' "$MYPY_OUT" | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json` (matching `Makefile:77-92` so baselined `rc=1` errors do not trip `pipefail` while `rc>=2` crashes fail loudly; do not add new mypy errors vs `mypy-baseline.json`).

---

## 2. File Change Map

| Path | Change Type | Track | Purpose / Description |
| :--- | :--- | :--- | :--- |
| `sdlc-guard.json` | Modify | Group 0 | Temporarily set `"enable_stop_gate": false` for parallel `share` worker turns; restored in Track E |
| `scripts/bootstrap/engine/__init__.py` | Create | Track A | Package marker for modular Python 3.9+ bootstrap engine |
| `scripts/bootstrap/engine/constants.py` | Create | Track A | `SDLC_VERSION`, `resolve_bootstrap_version()` (`SDLC_BOOTSTRAP_VERSION` fallback `SDLC_VERSION`), `resolve_bootstrap_prog()` (`SDLC_BOOTSTRAP_PROG` fallback `"bootstrap.sh"`), `SUPPORTED_STACKS` (`polyglot`), `SUPPORTED_TOOLS`, `CATALOG_SKILLS`, `DEFAULT_CODE_PREFIXES`, legacy/foreign markers |
| `scripts/bootstrap/engine/corpus.py` | Create | Track A | Zipapp `payload/corpus.json` + file-path loader, SHA normalization, `_pristine` lookup (`templates["README.md#append"]`) |
| `scripts/bootstrap/engine/inspect_repo.py` | Create | Track A | Provenance classification (`sdlc-tidy`, `sdlc-legacy`, `foreign-sdlc`, `brownfield`, `greenfield`), multi-stack `detect_stacks`, Py3.9 multi-line TOML parser, git/root-commit/`UNSPECED`/APFS case/symlink/gitignore inspection |
| `scripts/bootstrap/engine/emit.py` | Create | Track A | Packed `payload/files/<id>` reader, layout token expansion, `_exact_regular_file`, APFS case/symlink write guards, `ensure_agents_unignored`, backup-before-write `.gitignore`/asset emission |
| `scripts/bootstrap/engine/manifest.py` | Create | Track A | Atomic `.sdlc/manifest.json` read/write (`version or resolve_bootstrap_version()`, literal `'"bootstrap_version": version'`, `detected_stacks`, `components`) |
| `scripts/bootstrap/engine/plugins.py` | Create | Track A | Companion plugin summary display and safe on-`PATH` `--install-plugins` runner |
| `scripts/bootstrap/engine/wizard.py` | Create | Track A | `/dev/tty` + `SDLC_PROMPT_INPUT` setup/update/adopt wizard (`wiz_choice` with `polyglot`), `resolve_bootstrap_version()` / `resolve_bootstrap_prog()`, non-TTY fallback, clean abort |
| `scripts/build_bootstrap.py` | Modify | Track A | Deterministic `ZIP_DEFLATED` `SDLC_PYZ_B64` packer (`build`, dynamic `sorted(engine_dir.glob("*.py"))`), semantic zip-member `--check`, dual-format heredoc+zipapp `refresh-corpus` (`payload/embeds.json`, `payload/files/<id>`, `payload/corpus.json`), zero AST findings |
| `.gitattributes` | Create | Track A | Set `bootstrap.sh -diff` at repository root |
| `src/ai_sdlc/tools/secret_scanner.py` | Modify | Track A | Skip `SDLC_PYZ_B64` heredoc blob lines in `bootstrap.sh` alongside `RELEASE_CORPUS_B64` while keeping shell/repo scans strict |
| `tests/unit/test_tools.py` | Modify | Track A | Preserve 12 `TestSecretScannerTool` `(char)` tests; add `SDLC_PYZ_B64` skip and shell-outside-blob secret leak tests |
| `tests/unit/test_bootstrap_engine.py` | Create | Track A | Unit tests for Track A engine modules (`constants`, `corpus`, TOML multi-line & `foreign-sdlc` `inspect_repo`, `emit`, `manifest`, `plugins`, `wizard`) and isolated `tmp_path` zipapp `build` / semantic `--check` / dual-format `refresh-corpus` |
| `scripts/check_docs_chain.py` | Modify | Track B | Support `allow_inherited_root_stamps`, `feature_map_rule_from`, undated `spec_mermaid_since`, date validation (exit `1`), shallow-repo skip; leave parity helpers untouched |
| `scripts/check_agents_md.py` | Modify | Track B | Add `repo.iterdir()` exact-case check before reading `PRIMARY_DIRECTIVES`, symlink handling, and `agents_md_word_ceiling` config support (`--word-ceiling` > config > `2500`) |
| `scripts/generate_docs_index.py` | Modify | Track B | Validate/render optional `docs_index_unspeced` (`## Shipped without any artifact`); leave parity helpers untouched |
| `scripts/sdlc_doctor.py` | Modify | Track B | Add `"polyglot"` to `SUPPORTED_STACKS`, `"allow_inherited_root_stamps"` to `KNOWN_GUARD_BOOL_FLAGS`, `docs_index_unspeced` validation, multi-stack `detect_stack` / toolchain checks |
| `scripts/bootstrap/templates/sdlc-ci.python.yml` | Modify | Track B | Scope `docs/` home-path scan to NUL-safe PR/push-diff `mapfile -d '' docs_files` with `GITHUB_BASE_REF`/`GITHUB_EVENT_BEFORE` and empty-array guard |
| `scripts/bootstrap/templates/sdlc-ci.typescript.yml` | Modify | Track B | Same NUL-safe PR/push-diff `docs/` home-path check update |
| `scripts/bootstrap/templates/sdlc-ci.go.yml` | Modify | Track B | Same NUL-safe PR/push-diff `docs/` home-path check update |
| `scripts/bootstrap/templates/sdlc-ci.rust.yml` | Modify | Track B | Same NUL-safe PR/push-diff `docs/` home-path check update |
| `scripts/bootstrap/templates/sdlc-ci.generic.yml` | Modify | Track B | Same NUL-safe PR/push-diff `docs/` home-path check update |
| `tests/unit/test_check_docs_chain.py` | Modify | Track B | Preserve 30 `(char)` tests; add `allow_inherited_root_stamps`, shallow-repo, `feature_map_rule_from`, undated `spec_mermaid_since`, invalid-date tests |
| `tests/unit/test_check_agents_md.py` | Modify | Track B | Preserve 8 `(char)` tests; add APFS exact-case `agents.md` detection, symlinked directive, and `agents_md_word_ceiling` override/validation tests |
| `tests/unit/test_generate_docs_index.py` | Modify | Track B | Preserve 5 `(char)` tests; add `docs_index_unspeced` table and malformed-config exit-1 tests |
| `tests/unit/test_sdlc_doctor.py` | Modify | Track B | Preserve 14 `(char)` tests; add `polyglot` stack/toolchain detection, `allow_inherited_root_stamps`, and `docs_index_unspeced` validation tests |
| `scripts/bootstrap/templates/Makefile.polyglot` | Create | Track C | Polyglot root `Makefile` template matching sibling `Makefile.*` conventions (`UV_CACHE_DIR`, 16 `.PHONY` targets `all..clean`, root manifest delegation) |
| `scripts/bootstrap/templates/verify.polyglot.sh` | Create | Track C | 4-stage polyglot verification script enforcing `[ -d "tests" ]`, `SDLC_VERIFY_CMD`, `PM`, `gofmt`/`go vet`, `cargo fmt`/`check` |
| `scripts/bootstrap/templates/sdlc-ci.polyglot.yml` | Create | Track C | Polyglot CI template with `docs_files=()` NUL-safe `docs/` home-path gate, `fetch-depth: 0`, and conditional `hashFiles()` toolchain steps |
| `.agents/skills/adopt-sdlc/SKILL.md` | Create | Track C | `/adopt-sdlc` skill (`<= 600` words, `<= 1024`-char desc, `scripts/` + `` `sdlc-guard.json` `` tokens, zero `LEGACY_TOKENS` / retired tokens) |
| `scripts/agent_surfaces.py` | Modify | Track C | Add `"adopt-sdlc"` to `CATALOG_SKILLS` |
| `AGENTS.md` | Modify | Track C | Wire `` `adopt-sdlc` `` in `6. Maintain` row of `## SDLC Trigger Matrix` (`< 2500` words) |
| `scripts/bootstrap/templates/AGENTS.md` | Modify | Track C | Mirror `` `adopt-sdlc` `` wiring in `6. Maintain` row of `## SDLC Trigger Matrix` |
| `scripts/update-sdlc.sh` | Modify | Track C | Document in `usage()` and forward `--adopt`, `--audit`, `--json`, `--components=*`, `--activate-hooks`, `--no-hooks`, `--stack=polyglot` |
| `tests/unit/test_multi_tool_directives.py` | Modify | Track C | Preserve 27 `(char)` tests; update `SKILLS` tuple to 11 including `"adopt-sdlc"` |
| `tests/unit/test_update_sdlc.py` | Modify | Track C | Preserve 9 `(char)` tests; test `--help` and forwarding for `--adopt`, `--audit`, `--json`, `--components=*`, `--activate-hooks`, `--no-hooks`, `--stack=polyglot` |
| `scripts/bootstrap/engine/__main__.py` | Create | Track D | Package entrypoint calling `cli.main()` |
| `scripts/bootstrap/engine/cli.py` | Create | Track D | Flag parsing, `SDLC_BOOTSTRAP_VERSION`/`SDLC_BOOTSTRAP_PROG` env resolution, exit code `0/1/2` validation before target writes, starter-repo self-overwrite guard, dispatch to init/`--update`/`--adopt` |
| `scripts/bootstrap/engine/update.py` | Create | Track D | Provenance guard, component-filtered Phase A/B/C with `_pristine()`, APFS/symlink guards, `if moved_sdlc_scripts:`, conditional hooks |
| `scripts/bootstrap/engine/adopt.py` | Create | Track D | `--adopt --audit [--json]` (`sdlc-adopt-audit/v1`), `auto_baseline_guard` generator (`code_prefixes`, `UNSPECED`), `surfaces`-without-`gates` hooks, component apply |
| `scripts/bootstrap/template.sh` | Modify | Track D | Slim Bash 3.2 shim (`SDLC_VERSION`, minimal-`PATH` `--help`, `python3 >= 3.9` check, `PROG_NAME`, `SDLC_PYZ_B64` heredoc decode, trap cleanup) |
| `scripts/bootstrap/embeds.json` | Modify | Track D | Expand to `90` embeds (`38` verbatim + `14` tokenized incl. `skill-adopt-sdlc` + `38` template incl. 3 `.polyglot` assets) |
| `bootstrap.sh` | Modify | Track D | Packed self-extracting shim + `SDLC_PYZ_B64` zipapp built by `make build-bootstrap` |
| `tests/unit/test_bootstrap_adopt_and_update.py` | Create | Track D | Unit tests for `cli.py` exit codes, `adopt.py` audit schema/components/`auto_baseline_guard`/`surfaces`-only hooks, `update.py` provenance/APFS/`moved_sdlc_scripts` |
| `tests/unit/test_build_bootstrap.py` | Modify | Track D | Preserve 7 `(char)` tests; verify `# @@SDLC_PYZ_B64@@`, semantic `--check`, dual-format `refresh-corpus` |
| `tests/unit/test_bootstrap_embed_parity.py` | Modify | Track D | Preserve 5 `(char)` tests; decode `SDLC_PYZ_B64` and verify `38` verbatim + `14` tokenized = `52` parity entries (`90` total) |
| `tests/unit/test_py39_compat.py` | Modify | Track D | Preserve 3 `(char)` tests; scan `scripts/bootstrap/engine/*.py` and decoded `SDLC_PYZ_B64` members |
| `tests/unit/test_release_script.py` | Modify | Track D | Preserve 11 `(char)` tests; decode `SDLC_PYZ_B64` to assert `'"bootstrap_version": version'` and `resolve_bootstrap_version` / `SDLC_BOOTSTRAP_VERSION` wiring inside packed `engine/manifest.py` & `constants.py` |
| `tests/unit/test_bootstrap_cli.py` | Modify | Track D | Preserve 11 `(char)` tests; test `--stack=polyglot`, `--adopt`/`--audit`/`--components` exit-2 rules, `--activate-hooks`/`--no-hooks` |
| `sdlc-guard.json` | Modify | Track E | Restore `"enable_stop_gate": true` after Track D merges |
| `docs/FEATURE-MAP.md` | Modify | Track E | Document brownfield `--adopt`, `polyglot` stack, `adopt-sdlc` skill, and zipapp engine; keep existing `Verified against` stamp for Ship |
| `tests/unit/test_workflows.py` | Modify | Track E | Preserve 11 `(char)` tests; assert `COMPAT_COMMANDS` / `release.yml` template & build parity |
| `tests/integration/test_bootstrap_e2e.py` | Modify | Track E | Preserve all 49 `(char)` E2E tests; add Scenarios 1.1–4.4 E2E tests (CodaHive-shaped polyglot `foreign-sdlc`, gitignored `.agents/`, `.claude/*`, custom `verifier.md`, APFS case/symlinks, inherited root-commit stamps, `curl \| bash`, `sdlc_doctor.py --json`) |
| `scripts/bootstrap/corpus.json` | Modify | Track E | Refreshed post-impl commit via `refresh-corpus` so historical zipapp+heredoc hashes match |
| `docs/INDEX.md` | Modify | Track E | Regenerated cleanly via `python3 scripts/generate_docs_index.py` |
| `docs/plans/2026-12-07-brownfield-adopt-and-updater-safety-plan.md` | Modify | Track E | Tick Track A–E build & proof checkboxes; leave `- [ ] **Ship**` unticked |
| `docs/plans/00-ROADMAP.md` | Modify | Ship | Stage 5 `pr-review` marks brownfield adoption milestone shipped |

---

## 3. Micro-Stepped Execution Groups

### Execution Group 0: Pre-Flight Coordination (Sequential)

- [x] **0.1**: Verify clean branch state on `feat/brownfield-adopt-and-updater-safety`, approved spec `docs/specs/2026-12-06-brownfield-adopt-and-updater-safety-design.md` (`status: approved`), and draft plan `docs/plans/2026-12-07-brownfield-adopt-and-updater-safety-plan.md` (`status: draft`).
- [x] **0.2**: Edit `sdlc-guard.json` to set `"enable_stop_gate": false` transiently before launching parallel `share`-workspace workers (restored in Track E).

---

### Execution Group 1 (Parallel Track A): `engine-packer-foundation`

**Owned paths (disjoint)**: `scripts/bootstrap/engine/{__init__,constants,corpus,inspect_repo,emit,manifest,plugins,wizard}.py`, `scripts/build_bootstrap.py`, `.gitattributes`, `src/ai_sdlc/tools/secret_scanner.py`, `tests/unit/test_tools.py`, `tests/unit/test_bootstrap_engine.py`.

1. **Red — Author Unit & Secret-Scanner Tests**:
   - [x] **A1**: In `tests/unit/test_tools.py`, preserve **all 12 existing `TestSecretScannerTool` `(char)` tests**:
     - `test_detect_openai_api_key`
     - `test_detect_private_key_header`
     - `test_clean_code_no_secrets`
     - `test_suppress_secrets_with_pragma`
     - `test_redacts_secrets_across_all_patterns_and_multi_secret_lines`
     - `test_long_prefix_line_preserves_redacted_marker`
     - `test_suppression_requires_explicit_comment_token_outside_strings`
     - `test_scan_respects_added_lines_filter`
     - `test_detect_sec_005_to_009_and_enforce_exact_prefix_case`
     - `test_sec_010_dsn_and_placeholder_exemptions_and_password_only_masking`
     - `test_sec_011_high_entropy_gated_context_masking_and_exemptions`
     - `test_sec_002_case_sensitive_boundaries_and_bootstrap_corpus_clean`
     Add Red tests verifying `SecretScannerTool` ignores lines inside `SDLC_PYZ_B64` heredoc blocks in `bootstrap.sh` while still flagging secrets injected into shell logic outside `SDLC_PYZ_B64` / `RELEASE_CORPUS_B64` or other files (`TestAstSecurityCheckerTool` and `TestSpecComplianceTool` remain untouched).
   - [x] **A2**: Create `tests/unit/test_bootstrap_engine.py` (dynamically constructing legacy harness token strings or importing from `constants.py` so zero raw `LEGACY_TOKENS` appear in `tests/unit/`) covering:
     - `constants.py`: `SUPPORTED_STACKS` (`polyglot`), `CATALOG_SKILLS` (11 skills), `SUPPORTED_TOOLS`, `SDLC_VERSION`, `DEFAULT_CODE_PREFIXES`, `resolve_bootstrap_version()` (`SDLC_BOOTSTRAP_VERSION` > `SDLC_VERSION`), `resolve_bootstrap_prog()` (`SDLC_BOOTSTRAP_PROG` > `"bootstrap.sh"`).
     - `corpus.py`: `payload/corpus.json` and file-path load, normalized SHA matching, `README.md#append` entries.
     - `inspect_repo.py`: 5-class provenance priority (`sdlc-tidy` > `sdlc-legacy` > `foreign-sdlc` checked before `REVIEW.md`-only legacy fallback > `brownfield` > `greenfield`), `detect_stacks` (`polyglot` ordering `python, typescript, go, rust`), pure-Python 3.9 TOML parser handling `[tool.uv.workspace]` / multi-line string arrays / inline comments, root-commit `inherited_root_stamps`, `.agents/` ignore + `.claude/*` detection, APFS exact-case (`case_mismatches`) and symlinked directives, and `UNSPECED` AST/index parsing.
     - `emit.py`: `_exact_regular_file`, symlink/case-collision skip without `--force` (and `unlink()` on `--force`), `ensure_agents_unignored` (`^\s*/?\.agents(?:/(?:\*{1,2})?)?\s*(?:#.*)?$`, `.claude/*` negation normalization, `git check-ignore -q` abort + `[MANUAL MIGRATION]`), layout token substitution, backup-before-write under `.sdlc/.backup/<UTC>/`.
     - `manifest.py`, `plugins.py`, `wizard.py`: atomic `.sdlc/manifest.json` roundtrip (consuming `resolve_bootstrap_version()`, preserving literal `'"bootstrap_version": version'`, `detected_stacks`, `components`), pre-write unknown plugin rejection, `SDLC_PROMPT_INPUT` & `/dev/tty` handling (`wiz_choice` supporting `polyglot`, `resolve_bootstrap_version()`, `resolve_bootstrap_prog()`), non-TTY wizard fallback, and clean abort.
     - `build_bootstrap.py` (using isolated `tmp_path` fixtures with partial/dynamic `engine/*.py` trees via `sorted(engine_dir.glob("*.py"))`, NEVER reading/writing live repo `bootstrap.sh`): deterministic `ZIP_DEFLATED` packing (`ZipInfo.date_time = (2026, 1, 1, 0, 0, 0)`, `compresslevel=9`), semantic zip-member `--check` (ignores zlib level/timestamps, reports drifted `embed` ID or `engine/` path without dumping base64), and dual-format `refresh-corpus` harvesting both heredoc (`APPEND_RE`) and `SDLC_PYZ_B64` (`payload/embeds.json` + `payload/files/<id>` + `payload/corpus.json`) commits while refusing shallow clones with exit `2`.

2. **Green — Implement Engine Foundation, Packer, `.gitattributes`, and Secret Scanner**:
   - [x] **A3**: Create `scripts/bootstrap/engine/{__init__,constants,corpus,inspect_repo,emit,manifest,plugins,wizard}.py` in pure Python 3.9+ stdlib using relative imports and matching §3.3–§3.4 contracts cleanly (`constants.py` defines `resolve_bootstrap_version()` reading `os.environ.get("SDLC_BOOTSTRAP_VERSION") or SDLC_VERSION` and `resolve_bootstrap_prog()` reading `os.environ.get("SDLC_BOOTSTRAP_PROG") or "bootstrap.sh"`; `manifest.py` defaults `version` via `resolve_bootstrap_version()` and preserves literal `'"bootstrap_version": version'`; `wizard.py` uses `resolve_bootstrap_version()` and `resolve_bootstrap_prog()`).
   - [x] **A4**: Update `scripts/build_bootstrap.py` to build `SDLC_PYZ_B64` zipapps collecting `sorted((repo / "scripts" / "bootstrap" / "engine").glob("*.py"))` dynamically (allowing Track A `tmp_path` fixtures and scoped tests to pass before Track D adds `__main__.py`/`cli.py`/`update.py`/`adopt.py`, while Track D `D6` and `test_build_bootstrap.py` verify all 12 expected `engine/*.py` modules are present in live `bootstrap.sh`), with `build`, semantic `--check`, dual-format `refresh-corpus`, exit `2` on validation errors, and zero `AST-001`..`AST-008` findings.
   - [x] **A5**: Create `.gitattributes` containing `bootstrap.sh -diff`. Update `src/ai_sdlc/tools/secret_scanner.py` to skip `SDLC_PYZ_B64` heredoc blob lines in `bootstrap.sh` cleanly.

3. **Track A Scoped Verify (do NOT run `make verify` or live `build_bootstrap.py --check`)**:
   - [x] **A6**: Run:
     - `uv run pytest tests/unit/test_bootstrap_engine.py tests/unit/test_tools.py`
     - `uv run ruff check scripts/bootstrap/engine scripts/build_bootstrap.py src/ai_sdlc/tools/secret_scanner.py tests/unit/test_tools.py tests/unit/test_bootstrap_engine.py`
     - `uv run mypy src/ai_sdlc/tools/secret_scanner.py scripts/build_bootstrap.py scripts/bootstrap/engine` (0 errors)
     - `python3 -m py_compile scripts/bootstrap/engine/*.py scripts/build_bootstrap.py` (and `/usr/bin/python3 -m py_compile` if Python >= 3.9).

---

### Execution Group 2 (Parallel Track B): `ratcheted-gates-and-ci`

**Owned paths (disjoint)**: `scripts/{check_docs_chain,check_agents_md,generate_docs_index,sdlc_doctor}.py`, `scripts/bootstrap/templates/sdlc-ci.{python,typescript,go,rust,generic}.yml`, `tests/unit/test_{check_docs_chain,check_agents_md,generate_docs_index,sdlc_doctor}.py`.

1. **Red — Author Gate & CI Template Unit Tests**:
   - [x] **B1**: In `tests/unit/test_check_docs_chain.py`, preserve **all 30 existing `(char)` tests**:
     - `test_review_reports_are_validated`, `test_unfilled_spec_template_fails_alternatives_gate`, `test_valid_chain_passes`, `test_legacy_numbered_artifacts_are_grandfathered`, `test_new_dated_artifact_missing_front_matter_fails`, `test_invalid_status_and_wrong_kind_fail`, `test_intent_left_proposed_with_spec_fails`, `test_started_plan_outrunning_draft_spec_fails`, `test_plan_parent_must_be_matching_spec_or_none`, `test_shipped_sha_validation_rejects_head_and_unknown_sha`, `test_bidirectional_checkbox_gates`, `test_dead_citation_in_tracked_file_fails`, `test_legacy_grandfathering_is_bounded_by_legacy_max_number`, `test_require_plan_for_code_blocks_historical_only_plans_and_allows_active_or_branch_shipped`, `test_spec_mermaid_diagram_gate_enforced_from_cutoff_and_configurable`, `test_spec_alternatives_gate_enforced_with_cutoff_and_placeholder_rejection`, `test_v5_staged_followup_allowed_after_branch_shipped_and_historical_blocked`, `test_v6_citations_skip_tests_and_reviews_while_enforcing_docs_and_src`, `test_v5_detached_head_pr_merge_ref_allows_branch_shipped_and_denies_main`, `test_require_plan_for_code_enforces_protected_paths_for_modify_delete_and_rename`, `test_require_plan_for_code_enforces_plan_file_boundary_active_shipped_and_empty`, `test_crlf_front_matter_is_parsed`, `test_malformed_front_matter_reports`, `test_approval_stamp_required_when_enabled`, `test_approval_stamp_validation_rules`, `test_plan_approval_not_before_spec`, `test_draft_with_stamp_fails`, `test_approval_stamp_since_grandfathering_and_absent_key`, `test_invalid_approval_stamp_since_config`, `test_restorative_plan_parent_none_passes`.
     Add Red tests for `allow_inherited_root_stamps` (valid hex SHA on `--max-parents=0` single root commit with clean `git status --porcelain` exempts plan; subsequent commit or dirty edit or bad hex fails exit `1`; `--is-shallow-repository` exits cleanly), `feature_map_rule_from` (skips undated or pre-cutoff plans, enforces on/after cutoff), undated `spec_mermaid_since` consistency, and invalid `YYYY-MM-DD` dates failing exit `1`.
   - [x] **B2**: In `tests/unit/test_check_agents_md.py`, preserve **all 8 existing `(char)` tests**:
     - `test_clean_repo_passes_with_complex_requires_python_specifier`, `test_broken_backticked_path_fails`, `test_tool_pin_disagreement_fails`, `test_python_version_mismatch_in_readme_fails`, `test_word_ceiling_breach_fails`, `test_adapter_directive_must_reference_agents_md`, `test_pins_checked_without_tomllib`, `test_gitignored_eval_last_results_path_allowed_when_missing`.
     Add Red tests for `repo.iterdir()` exact-case check (`"AGENTS.md missing with exact case (found 'agents.md')"`), symlinked adapter directives pointing to `AGENTS.md`, `agents_md_word_ceiling` read from guard config, CLI `--word-ceiling` overriding config, and invalid ceiling (`0`, `bool`, string) failing exit `1`.
   - [x] **B3**: In `tests/unit/test_generate_docs_index.py`, preserve **all 5 existing `(char)` tests**:
     - `test_generate_and_check_roundtrip_without_global_totals_line`, `test_review_reports_are_indexed`, `test_header_names_tidy_script_path_and_omits_absent_legacy_line`, `test_legacy_line_kept_when_numbered_plans_exist`, `test_crlf_and_quoted_front_matter_indexed`.
     Add Red tests for `docs_index_unspeced` rendering `## Shipped without any artifact` (`| Initiative | Entry point |`), unchanged output when empty/omitted, and invalid schema exiting `1`.
   - [x] **B4**: In `tests/unit/test_sdlc_doctor.py`, preserve **all 14 existing `(char)` tests**:
     - `test_healthy_repo_json_text_and_read_only_guarantee`, `test_discovers_repo_root_from_docs_subdirectory_without_repo_flag`, `test_git_hooks_warn_when_hooks_path_unset_and_strict_fails`, `test_guard_config_fails_on_corrupt_or_invalid_schema`, `test_boundaries_detects_sdlc_and_root_configs_and_violations`, `test_explicit_repo_and_root_propagation_for_checks_6_to_9`, `test_starter_doctor_propagates_failures_from_target_repo_outside_cwd`, `test_companion_plugins_always_info_only_even_under_strict`, `test_python_version_warns_when_requires_python_exceeds_interpreter`, `test_toolchain_warns_only_when_language_manifest_exists`, `test_invalid_repo_or_cli_flag_exits_two`, `test_bootstrap_parity_fails_when_embeds_present_and_drifted`, `test_doctor_runs_cleanly_under_python39_runtime`, `test_sdlc_doctor_py39_compat_and_security_clean`.
     Add Red tests for `"polyglot"` in `SUPPORTED_STACKS`, multi-manifest `detect_stack`, multi-toolchain checks under `polyglot`, `"allow_inherited_root_stamps"` in `KNOWN_GUARD_BOOL_FLAGS`, and `docs_index_unspeced` validation.

2. **Green — Harden Gates & CI Templates**:
   - [x] **B5**: Update `scripts/check_docs_chain.py` per Spec §3.4.6 (`allow_inherited_root_stamps`, `feature_map_rule_from`, undated `spec_mermaid_since`, date format validation, shallow-repo skip) while keeping `_front_matter_value`, `_split_front_matter`, and `_approval_stamp_problems` byte-identical.
   - [x] **B6**: Update `scripts/check_agents_md.py` (`repo.iterdir()` exact-case check before reading `PRIMARY_DIRECTIVES`, symlink adapter resolution, `agents_md_word_ceiling` config resolution + validation) without exceeding `mypy-baseline.json` error counts (`<= 2` in `check_agents_md.py`).
   - [x] **B7**: Update `scripts/generate_docs_index.py` per Spec §3.4.6 (`docs_index_unspeced` validation + `## Shipped without any artifact` table) while keeping `_front_matter_value` and `_split_front_matter` byte-identical.
   - [x] **B8**: Update `scripts/sdlc_doctor.py` per Spec §3.4.8 (`"polyglot"` stack/toolchains, `"allow_inherited_root_stamps"`, `docs_index_unspeced` schema check, Python 3.9 & AST clean).
   - [x] **B9**: Update `scripts/bootstrap/templates/sdlc-ci.{python,typescript,go,rust,generic}.yml` with the NUL-safe `mapfile -d '' docs_files` PR/push-diff `docs/` home-path gate (`GITHUB_BASE_REF`, `GITHUB_EVENT_BEFORE`, initializing `docs_files=()` immediately before the `pull_request` / `push` `mapfile -d ''` branches so `set -euo pipefail` never fails with `unbound variable`, plus empty-array guard) and `fetch-depth: 0` if missing.

3. **Track B Scoped Verify**:
   - [x] **B10**: Run:
     - `uv run pytest tests/unit/test_check_docs_chain.py tests/unit/test_check_agents_md.py tests/unit/test_generate_docs_index.py tests/unit/test_sdlc_doctor.py tests/unit/test_front_matter_parity.py tests/unit/test_sdlc_layout_resolution.py`
     - `uv run ruff check scripts/check_docs_chain.py scripts/check_agents_md.py scripts/generate_docs_index.py scripts/sdlc_doctor.py tests/unit/test_check_*.py tests/unit/test_generate_docs_index.py tests/unit/test_sdlc_doctor.py`
     - `MYPY_RC=0; MYPY_OUT="$(uv run mypy scripts/check_docs_chain.py scripts/check_agents_md.py scripts/generate_docs_index.py scripts/sdlc_doctor.py 2>&1)" || MYPY_RC=$?; if [ "$MYPY_RC" -ge 2 ]; then printf '%s\n' "$MYPY_OUT"; exit "$MYPY_RC"; fi; printf '%s\n' "$MYPY_OUT" | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json`
     - `python3 scripts/check_docs_chain.py && python3 scripts/check_agents_md.py && python3 scripts/sdlc_doctor.py`.

---

### Execution Group 3 (Parallel Track C): `polyglot-scaffolds-and-adopt-skill`

**Owned paths (disjoint)**: `scripts/bootstrap/templates/{Makefile.polyglot,verify.polyglot.sh,sdlc-ci.polyglot.yml}`, `.agents/skills/adopt-sdlc/SKILL.md`, `scripts/agent_surfaces.py`, `AGENTS.md`, `scripts/bootstrap/templates/AGENTS.md`, `scripts/update-sdlc.sh`, `tests/unit/test_{multi_tool_directives,update_sdlc}.py`.

1. **Red — Author Skill, Matrix & Wrapper Tests**:
   - [x] **C1**: In `tests/unit/test_multi_tool_directives.py`, preserve **all 27 existing `(char)` tests**:
     - `test_agent_surfaces_check_passes`, `test_directive_files_and_retired_surfaces`, `test_core_sdlc_rules_live_in_agents_md`, `test_trigger_and_tool_matrices`, `test_skill_catalog`, `test_former_commands_absorbed_into_skills`, `test_subagent_catalog_and_claude_symlinks`, `test_generated_adapters_present`, `test_guard_wired_for_hook_capable_harnesses`, `test_dsh_directives`, `test_uv_cache_isolation_in_scripts_and_makefile`, `test_verify_runs_agent_surfaces_check`, `test_tier1_verifier_tdd_skill_lessons_and_gitignore`, `test_spec_template_and_authoring_guides_require_mermaid_diagrams`, `test_egm_native_primitives_and_repo_enablement`, `test_v2_bounded_convergence_and_clean_native_reviewer_references`, `test_companion_plugin_registry`, `test_rule2_human_instructed_approval_text`, `test_engineer_never_stamps_shipped`, `test_plan_template_has_ship_group_and_stamp_comments`, `test_spec_template_sign_off_mirrors_front_matter`, `test_pr_review_stamps_shipped_with_ship_box`, `test_every_skill_has_guardrail_sections`, `test_secure_api_checklist_ids_and_owasp_coverage`, `test_bug_fix_skill_contract`, `test_tdd_description_no_longer_claims_bug_entry`, `test_layout_token_sources_present`.
     Update `SKILLS` tuple to 11 skills (adding `"adopt-sdlc"`), and assert `adopt-sdlc` word limit (`<= 600`), description limit (`<= 1024`), required guardrail sections, tokenized anchors (`scripts/` and `` `sdlc-guard.json` ``), and `6. Maintain` wiring.
   - [x] **C2**: In `tests/unit/test_update_sdlc.py`, preserve **all 9 existing `(char)` tests**:
     - `test_rejects_non_https_sources`, `test_verified_download_runs_bootstrap`, `test_mismatch_missing_entry_duplicate_entry_or_missing_file_fail_closed`, `test_sha256_pin_and_malformed_pin`, `test_allow_unverified_warns`, `test_tag_resolution_and_validation`, `test_checksum_url_validation`, `test_temp_dir_removed_on_success_failure_and_sigterm`, `test_local_source_forwards_no_ci_and_with_eval_integrity`.
     Add Red tests verifying `scripts/update-sdlc.sh --help` documents `--adopt`, `--audit`, `--json`, `--components=*`, `--activate-hooks`, `--no-hooks`, and `--stack=polyglot`, and forwards them (`--adopt` passes `--adopt` instead of `--update`) to `bootstrap.sh`.

2. **Green — Create Polyglot Scaffolds, `adopt-sdlc` Skill, and Wrapper Updates**:
   - [x] **C3**: Create the three polyglot templates:
     - `scripts/bootstrap/templates/Makefile.polyglot`: match sibling `Makefile.{python,typescript,go,rust}` variable and `.PHONY` conventions verbatim (`export UV_CACHE_DIR ?= $(CURDIR)/.uv_cache` per `Makefile.python` and `.gitignore`'s `.uv_cache/`, `SDLC_SCRIPTS ?= @SDLC_SCRIPTS_REL@`, `BOUNDARIES_CFG ?= @BOUNDARIES_CFG_REL@`, `SURFACE_CFG ?= @SURFACE_CFG_REL@`, and `.PHONY: all help init install-hooks verify verify-fast test lint format eval new-intent audit check-bands doctor update-sdlc clean`). Keep `all: verify`, `help`, `init: install-hooks`, `install-hooks`, `verify` (`@bash ./$(SDLC_SCRIPTS)/verify.sh`), `verify-fast` (`@bash ./$(SDLC_SCRIPTS)/verify.sh --fast`), `eval`, `check-bands`, `doctor`, `new-intent`, `audit`, `update-sdlc` identical to sibling Makefiles, and delegate multi-manifest targets across root manifests `[ -f pyproject.toml ]`, `[ -f package.json ]`, `[ -f go.mod ]`, `[ -f Cargo.toml ]`:
       - `test`: Python (`[ -f pyproject.toml ] && [ -d tests ]` -> `uv run --no-sync pytest` / `pytest` / `python3 -m unittest discover -s tests -v`, avoiding rootless monorepo `pytest` collisions); Node/TS (`[ -f package.json ]` -> resolve `PM` as `pnpm` if `pnpm-lock.yaml` + `pnpm` else `npm`, run `test:run`, else `test:ci`, else non-watch `test` only when `CI=true` or `--watch=false`/`--watchAll=false`/`run` is present so interactive `vitest`/`jest` watch mode never runs, else `./node_modules/.bin/vitest run` if executable); Go (`[ -f go.mod ]` -> `go test ./...`, exit `1` if `go` missing); Rust (`[ -f Cargo.toml ]` -> `cargo test`, exit `1` if `cargo` missing); fallback when none of the 4 manifests exist -> `python3 -m unittest discover -s tests -v` if `tests/` exists, else `[skip]`.
       - `lint`: run `@bash ./$(SDLC_SCRIPTS)/check-artifacts.sh` and `@python3 ./$(SDLC_SCRIPTS)/check_agents_md.py` first; then Python (`pyproject.toml`/`ruff.toml`/`.ruff.toml`) -> Ruff check + `mypy-baseline.json` ratchet (`MYPY_RC=0; MYPY_OUT="$$($$MYPY_CMD ... 2>&1)" || MYPY_RC=$$?; if [ "$$MYPY_RC" -ge 2 ]; then printf '%s\n' "$$MYPY_OUT"; exit "$$MYPY_RC"; fi; printf '%s\n' "$$MYPY_OUT" | python3 ./$(SDLC_SCRIPTS)/mypy_ratchet.py --baseline mypy-baseline.json`); TypeScript (`tsconfig.json`/`package.json`) -> `tsc --noEmit` + `"$$PM" run lint` only if `scripts.lint` exists (else `./node_modules/.bin/eslint .`); Go (`go.mod`) -> `gofmt -l .` non-empty failure + `go vet ./...` (+ `golangci-lint run` if present); Rust (`Cargo.toml`) -> `cargo fmt --check` + `cargo clippy --all-targets -- -D warnings`.
       - `format`: per detected root manifest, run `ruff format`, `"$$PM" run format` / `prettier --write .`, `gofmt -w .`, and `cargo fmt`.
       - `clean`: preserve `.venv`, `node_modules`, and `.git` (`-path './.venv' -prune -o -path './node_modules' -prune -o -path './.git' -prune`), removing Python caches (`.pytest_cache .mypy_cache .ruff_cache .uv_cache .coverage htmlcov .eggs *.egg-info __pycache__ *.pyc *.pyo *.pyd`), TS outputs (`dist build .next .turbo coverage .eslintcache *.tsbuildinfo`), Go caches (`go clean -cache -testcache` if `go.mod` + `go`, `bin coverage.out coverage.html`), and Rust outputs (`cargo clean` if `Cargo.toml` + `cargo`, `coverage`).
     - `scripts/bootstrap/templates/verify.polyglot.sh`: exact 4-stage contract in Spec §3.4.8 (`export UV_CACHE_DIR="${ROOT_DIR}/.uv_cache"`, `[ -d "tests" ]` guard on `pytest`, `SDLC_VERIFY_CMD`, `test:run`/`test:ci`/`test` non-watch handling, `gofmt`/`go vet`, `cargo fmt`/`check`, `mypy_ratchet.py` `MYPY_RC` guard).
     - `scripts/bootstrap/templates/sdlc-ci.polyglot.yml`: same `docs` (`Docs & SDLC Gates (zero-dependency)`) and `verify` (`Verify Review Policies & Harness`) two-job layout as sibling `sdlc-ci.*.yml` templates with `actions/checkout@v7` (`fetch-depth: 0`), `docs_files=()` initialized immediately before the `pull_request` / `push` `mapfile -d ''` branches (`GITHUB_BASE_REF`, `GITHUB_EVENT_BEFORE`, empty-array guard) in the `docs` home-path step, and conditional toolchain setup steps in `verify` matching sibling `sdlc-ci.{python,typescript,go,rust}.yml` action versions verbatim:
       - Unconditional `actions/setup-python@v7` (`python-version: '3.14'`) for SDLC gate scripts and `evals/run_evals.py`.
       - Python (`if: hashFiles('pyproject.toml', 'requirements*.txt', 'uv.lock') != ''`): `astral-sh/setup-uv@v7` (`version: "latest"`) + `uv sync --locked --dev` / `uv sync --dev` / `uv pip install --system -r requirements.txt` (per `sdlc-ci.python.yml`).
       - Node/TS (`if: hashFiles('package.json') != ''`): `actions/setup-node@v7` (`node-version: '22'`), `pnpm/action-setup@v6` (`if: hashFiles('pnpm-lock.yaml') != ''`), and `pnpm install --frozen-lockfile` / `npm ci` / `npm install` (per `sdlc-ci.typescript.yml`).
       - Go (`if: hashFiles('go.mod') != ''`): `actions/setup-go@v7` (`go-version-file: go.mod`, per `sdlc-ci.go.yml`).
       - Rust (`if: hashFiles('Cargo.toml') != ''`): `dtolnay/rust-toolchain@stable` (`components: clippy, rustfmt`, per `sdlc-ci.rust.yml`).
       - Execute `make verify` and `make eval`.
   - [x] **C4**: Create `.agents/skills/adopt-sdlc/SKILL.md` (`<= 600` words, `<= 1024`-char description, `## Do NOT use when` + `- ` bullets, `## Output checklist` + `- ` bullets, zero `LEGACY_TOKENS`, zero retired tokens, containing both `scripts/` — never `.sdlc/scripts/` — and `` `sdlc-guard.json` ``).
   - [x] **C5**: Add `"adopt-sdlc"` to `CATALOG_SKILLS` in `scripts/agent_surfaces.py`, and add `` `adopt-sdlc` `` to **`6. Maintain`** in `## SDLC Trigger Matrix` in `AGENTS.md` and `scripts/bootstrap/templates/AGENTS.md` (keeping `< 2500` words and zero nonexistent backticked paths).
   - [x] **C6**: Update `scripts/update-sdlc.sh` to document and forward `--adopt`, `--audit`, `--json`, `--components=*`, `--activate-hooks`, `--no-hooks`, `--stack=polyglot` (switching target action from `--update` to `--adopt` when `--adopt` is given).

3. **Track C Scoped Verify (do NOT run `test_bootstrap_embed_parity.py` until Track D)**:
   - [x] **C7**: Run:
     - `python3 scripts/agent_surfaces.py check`
     - `python3 scripts/check_agents_md.py`
     - `uv run pytest tests/unit/test_multi_tool_directives.py tests/unit/test_update_sdlc.py tests/unit/test_docs_alignment.py`
     - `uv run ruff check scripts/agent_surfaces.py tests/unit/test_multi_tool_directives.py tests/unit/test_update_sdlc.py`
     - `bash -n scripts/update-sdlc.sh scripts/bootstrap/templates/verify.polyglot.sh`.

---

### Execution Group 4 (Sequential Track D — After Tracks A, B, C Merge): `engine-cli-update-adopt-and-shim`

**Precondition**: Tracks A, B, and C merged cleanly.
**Owned paths**: `scripts/bootstrap/engine/{__main__,cli,update,adopt}.py`, `scripts/bootstrap/template.sh`, `scripts/bootstrap/embeds.json`, `bootstrap.sh`, `tests/unit/test_bootstrap_adopt_and_update.py`, `tests/unit/test_{build_bootstrap,bootstrap_embed_parity,py39_compat,release_script,bootstrap_cli}.py`.

1. **Red — Author CLI, Adopt, Update & Parity Tests**:
   - [x] **D1**: Create `tests/unit/test_bootstrap_adopt_and_update.py` (zero raw `LEGACY_TOKENS` literals) testing:
     - CLI exit `0`/`1`/`2` contract (§3.4.2): `--adopt --update` (exit `2`), `--audit` without `--adopt` or with `--interactive`/`--force` (exit `2`), `--json` without `--audit` (exit `2`), `--components` validation (exit `2`), `--activate-hooks --no-hooks` (exit `2`), `--update` on `foreign-sdlc`/`brownfield`/`greenfield` blocked with `--force` (exit `2`), starter-repo self-overwrite protection.
     - `adopt.py`: `--audit --json` matching all 19 `sdlc-adopt-audit/v1` fields (`unbaselined_docs_chain_errors`, `post_baseline_docs_chain_errors`), zero-write `--dry-run`, `auto_baseline_guard` defaults (`tomorrow` cutoffs, allowlisted `code_prefixes` incl. `agents.md`, headroom `agents_md_word_ceiling`, `UNSPECED` extraction), `surfaces`-without-`gates` hook handling (`../.claude/hooks/guard.py` + upstream snapshot or `[ADVISORY]`), `--components=baseline,surfaces` non-overlap.
     - `update.py`: `manifest["components"]` filtering, `ensure_agents_unignored`, `_pristine()` preservation of customized `MANAGED_LEGACY_AGENTS`, `_exact_regular_file` + APFS/symlink collision skip (`WARN+SKIP`), `if moved_sdlc_scripts:` guard, conditional `core.hooksPath`, syntax-broken custom script rollback.
   - [x] **D2**: Update existing unit suites preserving every `(char)` test by exact name:
     - `tests/unit/test_build_bootstrap.py` (**preserve all 7 `(char)` tests**: `test_template_passes_bash_syntax_check`, `test_build_is_idempotent_and_sets_mode`, `test_check_detects_drift_and_never_writes`, `test_validation_errors_exit_2`, `test_corpus_literal_preserved_when_semantically_equal`, `test_wrapper_bytes_and_mode`, `test_refresh_corpus_is_deterministic_union_only_and_refuses_shallow`) updated for `# @@SDLC_PYZ_B64@@`, semantic zipapp `--check`, asserting all 12 expected `engine/*.py` modules + `__main__.py` in live `bootstrap.sh`, and dual-format `refresh-corpus`.
     - `tests/unit/test_bootstrap_embed_parity.py` (**preserve all 5 `(char)` tests**: `test_parity_set_counts`, `test_every_surface_file_is_embedded_identically`, `test_build_bootstrap_check_passes`, `test_no_legacy_surface_heredocs_remain`, `test_embedded_rule_files_carry_matrix_and_import`): decode `SDLC_PYZ_B64` zipapp and verify `38` verbatim + `14` tokenized = `52` parity entries (`payload/embeds.json` + `payload/files/<id>`).
     - `tests/unit/test_py39_compat.py` (**preserve all 3 `(char)` tests**: `test_shipped_scripts_are_py39_compatible`, `test_bootstrap_sources_are_py39_compatible`, `test_rules_detect_negative_fixtures`): scan `scripts/bootstrap/engine/*.py` and every `.py` member in decoded `SDLC_PYZ_B64`.
     - `tests/unit/test_release_script.py` (**preserve all 11 `(char)` tests**: `test_release_script_exists_and_executable`, `test_release_script_rejects_invalid_version`, `test_release_script_validates_version_regex`, `test_release_script_contains_no_git_commit`, `test_release_script_supports_push_flag_in_help`, `test_sync_version_updates_all_four_targets_without_commit`, `test_live_release_rejects_untracked_files`, `test_release_fails_on_ssot_drift_or_missing_v_prefix`, `test_dry_run_flag_order_warns_dirty_tree_and_never_writes_dist`, `test_skip_verify_controls_verify_sh_execution`, `test_live_release_generates_basename_sha256sums_and_annotated_tag`): keep asserting `release.sh --sync-version 1.2.0` updates the 4 static targets (`pyproject.toml`, `src/ai_sdlc/__init__.py`, `template.sh` `SDLC_VERSION="1.2.0"`, rebuilt `bootstrap.sh` `SDLC_VERSION="1.2.0"`, without assuming static rewrite of `engine/constants.py`), decode `SDLC_PYZ_B64` to assert `'"bootstrap_version": version'` and `resolve_bootstrap_version` inside `engine/manifest.py` plus `SDLC_BOOTSTRAP_VERSION` resolution in `engine/constants.py`, and verify manifest stamping reflects `"1.2.0"` dynamically.
     - `tests/unit/test_bootstrap_cli.py` (**preserve all 11 `(char)` tests**: `test_bootstrap_without_args_shows_help`, `test_bootstrap_with_help_flag_shows_help`, `test_bootstrap_help_lists_ci_flags_and_rejects_combining_them`, `test_refuses_python_older_than_3_9`, `test_refuses_missing_python3`, `test_bootstrap_rejects_unknown_tools_token`, `test_bootstrap_rejects_unsupported_and_empty_stack_before_mkdir`, `test_bootstrap_safety_guard_prevents_starter_repo_overwrite`, `test_update_sdlc_wrapper_exists_executable_and_shows_help`, `test_update_sdlc_wrapper_forwards_tier3_stack_and_name_flags`, `test_makefile_without_args_shows_help`): add `--stack=polyglot`, `--adopt`, `--audit`, `--components`, `--activate-hooks`/`--no-hooks` CLI checks.

2. **Green — Implement CLI/Update/Adopt Modules, Slim Shim, 90 Embeds & Build**:
   - [x] **D3**: Create `scripts/bootstrap/engine/{__main__,cli,update,adopt}.py` per Spec §3.3–§3.4 contracts (`cli.py` resolves `resolve_bootstrap_version()` from `SDLC_BOOTSTRAP_VERSION` > `SDLC_VERSION` and `resolve_bootstrap_prog()` from `SDLC_BOOTSTRAP_PROG` > `"bootstrap.sh"`, passing them into `manifest.write_manifest`, `wizard`, `update`, and `adopt`).
   - [x] **D4**: Refactor `scripts/bootstrap/template.sh` into the slim Bash 3.2 shim (`SDLC_VERSION="1.1.0"`, minimal-`PATH` `--help`/0-arg fast path, `python3 >= 3.9` check, `PROG_NAME` normalization, `TMP_DIR` cleanup traps, `SDLC_PYZ_B64` decode via `python3 -c`, invoking `SDLC_BOOTSTRAP_VERSION="$SDLC_VERSION" SDLC_BOOTSTRAP_PROG="$PROG_NAME" python3 "${TMP_DIR}/sdlc.pyz" "$@"`).
   - [x] **D5**: Update `scripts/bootstrap/embeds.json` to `90` total entries (`38` verbatim, `14` tokenized incl. `skill-adopt-sdlc`, `38` template incl. `Makefile.polyglot`, `verify.polyglot.sh`, `sdlc-ci.polyglot.yml`).
   - [x] **D6**: Build `bootstrap.sh` via `make build-bootstrap` and confirm `python3 scripts/build_bootstrap.py --check` exits `0` with all 12 expected `engine/*.py` modules, `__main__.py`, and 90 embeds packed.

3. **Track D Verify**:
   - [x] **D7**: Run:
     - `uv run pytest tests/unit/test_bootstrap_adopt_and_update.py tests/unit/test_build_bootstrap.py tests/unit/test_bootstrap_embed_parity.py tests/unit/test_py39_compat.py tests/unit/test_release_script.py tests/unit/test_bootstrap_cli.py tests/unit/test_bootstrap_engine.py tests/unit/test_tools.py`
     - `uv run ruff check scripts/bootstrap/engine scripts/build_bootstrap.py tests/unit/test_*.py`
     - `MYPY_RC=0; MYPY_OUT="$(uv run mypy scripts/bootstrap/engine scripts/build_bootstrap.py src/ai_sdlc/tools/secret_scanner.py 2>&1)" || MYPY_RC=$?; if [ "$MYPY_RC" -ge 2 ]; then printf '%s\n' "$MYPY_OUT"; exit "$MYPY_RC"; fi; printf '%s\n' "$MYPY_OUT" | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json`
     - `bash -n scripts/bootstrap/template.sh bootstrap.sh && bash bootstrap.sh --help && cat bootstrap.sh | bash -s -- --help`.

---

### Execution Group 5 (Sequential Track E): `e2e-docs-corpus-and-full-gates`

**Precondition**: Track D green and merged.

1. **Restore Guard, Update Docs & Workflow/E2E Suites**:
   - [x] **E1**: Restore `"enable_stop_gate": true` in `sdlc-guard.json`.
   - [x] **E2**: Update `docs/FEATURE-MAP.md` for `--adopt`, `--audit`, `polyglot`, `adopt-sdlc`, zipapp engine, ratcheted `guard.json` knobs, and CI home-path gate (keep existing `Verified against` stamp unchanged until Ship).
   - [x] **E3**: Verify `tests/unit/test_workflows.py` preserving **all 11 existing `(char)` tests**:
     - `test_exactly_two_workflows_remain`, `test_ci_triggers_and_concurrency`, `test_ci_job_names_and_conditions`, `test_ci_permissions_are_least_privilege`, `test_ci_uses_only_pinned_allowlisted_actions`, `test_make_verify_and_make_eval_run_exactly_once_in_verify_job`, `test_docs_job_runs_zero_dependency_gates`, `test_compat_py39_job`, `test_ai_review_keeps_review_publish_and_verdict_steps`, `test_nightly_evals_runs_continuous_evals`, `test_release_publishes_checksums`.
   - [x] **E4**: Update `tests/integration/test_bootstrap_e2e.py` preserving **all 49 existing `(char)` tests**:
     - `test_bootstrap_is_packed_and_wrapper_forwards`, `test_phase1_hardening_is_packed`, `test_default_scaffold_emits_only_sdlc_ci`, `test_no_ci_persists_across_update_and_with_ci_restores`, `test_update_retires_pristine_legacy_workflows`, `test_update_keeps_customized_legacy_workflow_until_force`, `test_update_no_ci_prunes_only_pristine_sdlc_ci`, `test_default_python_scaffold_installs_tidy_layout_and_passes_verify_and_eval`, `test_selective_tools_flag_emits_requested_directives`, `test_default_typescript_scaffold_passes_verify_and_eval`, `test_opt_in_tier3_flags_install_and_pass_live_receipt_and_eval_integrity`, `test_safe_update_dry_run_default_force_interactive_and_make_wrapper`, `test_safe_update_preserves_pre_manifest_legacy_root_layout`, `test_update_migrates_pristine_legacy_agent_layout`, `test_update_keeps_customized_legacy_content_until_force`, `test_install_plugins_rejects_unknown_value_before_writing`, `test_companion_plugins_listed_and_not_installed_by_default`, `test_install_plugins_runs_only_clis_on_path_and_never_fails_bootstrap`, `test_wizard_enter_accepts_defaults_and_prints_equivalent_command`, `test_wizard_number_changes_one_row_and_rejects_invalid_numbers`, `test_wizard_change_all_walks_rows_and_reprompts_invalid_answers`, `test_wizard_flags_fix_rows_and_noninteractive_paths_skip_prompts`, `test_wizard_abort_writes_nothing`, `test_wizard_update_shows_detected_state_and_migration_summary`, `test_update_prunes_surfaces_of_deselected_tools`, `test_update_cleans_repo_from_pre_manifest_root_layout_release`, `test_update_keep_layout_and_edited_legacy_file_stays_manual`, `test_update_from_previous_tidy_release_is_clean`, `test_update_survives_non_utf8_living_doc_and_no_tty_skips_wizard`, `test_update_pre_manifest_prunes_unused_tools_without_tools_flag`, `test_update_preserves_custom_pre_manifest_and_manifest_dsh`, `test_update_92c63bc_reads_gemini_headers_and_removes_pristine_gemini_md`, `test_wizard_tools_refreshes_migration_summary_before_proceeding`, `test_update_migrates_customized_scripts_with_depth_and_real_test_execution`, `test_update_self_heals_already_migrated_broken_tidy_repo`, `test_update_fails_safe_on_syntax_broken_custom_scripts`, `test_update_clean_10e955f_with_tier3_addons_passes_all_gates`, `test_update_eval_manifest_custom_config_and_run2_idempotency`, `test_update_creates_missing_docs_reviews_and_auto_sets_legacy_max_number`, `test_update_normalizes_customized_gitignore_idempotently`, `test_update_migrates_customized_hooks_ci_evals_makefile_directives_and_respects_keep_layout`, `test_update_dry_run_parity_hooks_path_preservation_staging_free_summary_and_idempotency`, `test_layout_tokens_in_shipped_skills`, `test_secure_api_checklist_and_bug_fix_ship`, `test_bootstrapped_guard_config_keys`, `test_update_created_guard_config_sets_approval_stamp_since`, `test_stack_native_scaffolds_empty_verify_clean_doctor_and_ci`, `test_editorconfig_user_owned_preserved_on_update`, `test_update_from_legacy_release_migrates_stack_templates`.
     Add E2E tests covering Scenarios 1.1–4.4: CodaHive-shaped polyglot (`pyproject.toml` multi-line deps + `package.json` + subprojects) `--adopt`, `foreign-sdlc` `--update` exit `2` + `--adopt` component isolation (`baseline,surfaces`), gitignored `.agents/` + `.claude/*` `.gitignore` rewrite & external-ignore abort, customized `.claude/agents/verifier.md` preservation, APFS case/symlink directives (`agents.md`, `CLAUDE.md -> agents.md`), inherited root-commit stamps + `feature_map_rule_from` + `docs_index_unspeced`, `curl | bash` stdin streaming (`cat bootstrap.sh | bash -s -- ...`), `sdlc-ci.*.yml` NUL-safe PR-diff `docs/` check, and `sdlc_doctor.py --json` polyglot verification.

2. **Full Repository Verification, Corpus Refresh & Re-Verify**:
   - [x] **E5**: Run `python3 scripts/generate_docs_index.py`, `make verify`, `make eval`, `make doctor`, `python3 scripts/check_docs_chain.py --require-plan-for-code --base main`, `python3 scripts/build_bootstrap.py --check`, and `/usr/bin/python3` checks (`py_compile` on `scripts/bootstrap/engine/*.py` + `bootstrap.sh --help` when `/usr/bin/python3` is 3.9+).
   - [x] **E6**: Stage explicit paths (`git add -- <explicit paths>`) and commit implementation commit `<impl_sha>` on `feat/brownfield-adopt-and-updater-safety`.
   - [x] **E7**: Run `python3 scripts/build_bootstrap.py refresh-corpus && python3 scripts/build_bootstrap.py build`, then re-run `make verify`, `make eval`, `python3 scripts/check_docs_chain.py --require-plan-for-code --base main`, and `python3 scripts/build_bootstrap.py --check`. Tick build & proof checkboxes (leaving `- [ ] **Ship**` unticked), commit `corpus.json` / `bootstrap.sh` / plan updates with explicit `git add -- <paths>`.

---

### Execution Group 6: Ship (Stage 5 — `pr-review` only)

<!-- Do NOT tick this box during Stage 3 Build or Stage 4 Test.
     Only `pr-review` (Stage 5) ticks `- [x] **Ship**`, stamps `status: shipped`
     and `shipped: <impl_sha>` in front matter on the branch (`<impl_sha>` MUST
     equal a real git commit hash containing the implementation on the branch),
     updates `docs/plans/00-ROADMAP.md` and `docs/FEATURE-MAP.md` `Verified against`,
     regenerates `docs/INDEX.md`, and opens/merges the PR via `gh pr merge --merge`. -->

- [x] **Ship**: Run Stage 5 `pr-review` (`make review-pr` + adversarial diff pass + fresh `verifier`), tick this Ship box, stamp `status: shipped` and `shipped: <sha>` in front matter, update `docs/plans/00-ROADMAP.md` and `docs/FEATURE-MAP.md` `Verified against` stamp, regenerate `docs/INDEX.md`, commit on branch, open PR, and merge via `gh pr merge --merge`.

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| `test_front_matter_parity.py` fails on helper edits in Track B | High | Keep `_front_matter_value`, `_split_front_matter`, and `_approval_stamp_problems` byte-identical across all 4 scripts; enforce `test_front_matter_parity.py` in Track B |
| Parallel workers collide on `bootstrap.sh`, `embeds.json`, or `sdlc-guard.json` | High | Group 0 sets transient `enable_stop_gate: false`; Tracks A/B/C are 100% file-disjoint and defer global parity checks to sequential Tracks D/E |
| `curl \| bash` stdin EOF breaks `/dev/tty` prompts, `$0`, or GNU/BSD `base64` | High | Embed `SDLC_PYZ_B64` heredoc directly, decode via `python3 -c`, read `SDLC_PROMPT_INPUT` or `/dev/tty`, normalize `bash`/`sh` `$0` to `bootstrap.sh`, clean `TMP_DIR` on `EXIT INT TERM` |
| External/global gitignore still ignores `.agents/` after repo `.gitignore` edit | High | `ensure_agents_unignored` normalizes `.claude/*` and `.agents/*`, re-runs `git check-ignore -q`, and aborts tracked moves into `.agents/` with `[MANUAL MIGRATION]` if still ignored |
| APFS case-insensitivity silently overwrites lowercase `agents.md` or symlinks | High | Apply `_exact_regular_file`, symlink checks, and `os.listdir` case-collision checks across Phases A/B/C and `repo.iterdir()` exact-case check in `check_agents_md.py` |
| `refresh-corpus` or `secret_scanner.py` breaks across zipapp transition | Medium | `.gitattributes` `bootstrap.sh -diff`, skip `SDLC_PYZ_B64` blocks in `secret_scanner.py`, dual-format `refresh-corpus` (heredoc + zipapp `payload/`) |
| `adopt-sdlc` skill triggers `LEGACY_TOKENS` or fails tokenized roundtrip | Medium | Include exact `scripts/` (never `.sdlc/scripts/`) and `` `sdlc-guard.json` `` tokens; synthesize legacy test strings in new `tests/unit/` files |

---

## 5. Proof of Correctness & Harness

- [x] **P1**: `python3 scripts/generate_docs_index.py && python3 scripts/check_docs_chain.py --require-plan-for-code --base main` exits `0` after final corpus commit.
- [x] **P2**: `python3 scripts/build_bootstrap.py --check` and `python3 scripts/agent_surfaces.py check` exit `0`.
- [x] **P3**: `make verify` (`ruff`, `mypy_ratchet.py`, diff `TODO`/`FIXME` gate, docs/index/boundary/feature-map checks, and full unit + integration pytest suites including all `153` preserved `(char)` unit tests across modified test files, `49` `(char)` E2E tests, and all new Story 1–4 tests) exits `0`.
- [x] **P4**: `make eval` and `make doctor` exit `0`.
- [x] **P5**: `cat bootstrap.sh | bash -s -- --help` and `python3` 3.9 compatibility checks exit `0`, and CodaHive-shaped polyglot brownfield E2E tests pass cleanly.
