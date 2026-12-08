---
slug: adopt-foreign-sdlc-polish
kind: plan
status: shipped
approved_by: Maintainer
approved_on: 2026-12-07
shipped: c80225c
parent: docs/specs/2026-12-07-adopt-foreign-sdlc-polish-design.md
---

# Plan: Foreign-SDLC Adoption Polish and Surface Consolidation

**Linked Spec**: [`2026-12-07-adopt-foreign-sdlc-polish-design.md`](../specs/2026-12-07-adopt-foreign-sdlc-polish-design.md)  
**Linked Intent**: [`2026-12-07-adopt-foreign-sdlc-polish-intent.md`](../intent/2026-12-07-adopt-foreign-sdlc-polish-intent.md)  
**Author**: Architect Agent  
**Date**: 2026-12-07  

---

## 1. Scope & Strategy

### 1.1 Objectives & Spec Traceability

This plan delivers all 4 user stories, Scenarios 1.1-4.3, and §3.1-§3.4 contracts from [`2026-12-07-adopt-foreign-sdlc-polish-design.md`](../specs/2026-12-07-adopt-foreign-sdlc-polish-design.md), building on [`2026-12-06-brownfield-adopt-and-updater-safety-design.md`](../specs/2026-12-06-brownfield-adopt-and-updater-safety-design.md):

1. **Story 1: `00-ROADMAP.md` Skip & Bare Citation Hygiene (Scenarios 1.1-1.4, §3.4.1)**:
   - Add read-only `custom_docs_chain_exempts_roadmap(repo)` in `scripts/bootstrap/engine/inspect_repo.py`; when `gates` is excluded, `not force`, and custom `scripts/check_docs_chain.py` does not exempt `00-ROADMAP.md`, skip writing `docs/plans/00-ROADMAP.md` at the repo root in both `adopt.py` and `update.py`, save `.sdlc/.backup/<UTC>/upstream/docs/plans/00-ROADMAP.md`, emit `[ADVISORY]`, and emit `roadmap-incompatible-docs-chain` (`warning`) in audit `conflicts`.
   - Update `.agents/agents/product-owner.md` (lines 3, 14, 21) and regenerate `.codex/agents/product-owner.toml` + `.github/agents/product-owner.agent.md`, plus update `scripts/bootstrap/templates/AGENTS.md` (line 100) and `scripts/bootstrap/templates/README.md` (lines 3 and 38) to use bare `00-ROADMAP.md` / `docs/plans/README.md` so all 40 `baseline`+`surfaces` embeds emit zero `_CITATION` or `check_agents_md.py` failures when `00-ROADMAP.md` is skipped.
2. **Story 2: Hook Deduplication & Cwd-Safe `PreToolUse`-Only Command (Scenarios 2.1-2.3, §3.4.2)**:
   - Update `_render_hooks_for_claude_guard` and `_handle_surfaces_without_gates_hooks` in `scripts/bootstrap/engine/update.py` (shared by `adopt.py`): skip `.agents/hooks.json` when `_agents/hooks.json` exists (`existing-antigravity-hooks` `info`, upstream snapshot + `[ADVISORY]`); otherwise render deterministic 2-space JSON (`PreToolUse` only, dropping `"Stop"`, setting every hook command to `CLAUDE_GUARD_HOOK_CMD`) and emit `rewritten` silently when `.agents/hooks.json` already exists on disk (`not force`) so repeat `--adopt` stays `UNCHANGED`, pristine older `guard.py` configs upgrade cleanly on `--update`, customized `.agents/hooks.json` is preserved, and unrewritten `agent_guard.py` bytes are never passed through.
3. **Story 3: Unified `.claude/` -> `.agents/` Consolidation, Replacement/Retention & Pointer Pruning (Scenarios 3.1-3.6, §3.3.2, §3.4.3)**:
   - Add `RETIRED_SDLC_AGENTS` (23 stems, disjoint from `CATALOG_AGENTS`), `SDLC_AGENT_HINT_KEYWORDS` (17 substrings), and `CLAUDE_GUARD_HOOK_CMD` in `scripts/bootstrap/engine/constants.py`.
   - In `adopt.py` (when `"surfaces" in active_set` and `not abort_agents`, before `staged_files` and `staged_symlinks`), consolidate physical `.claude/skills/` and `.claude/agents/` into `.agents/` + symlinks `../.agents/skills` and `../.agents/agents`: back up + replace `CATALOG_SKILLS`/`CATALOG_AGENTS`, back up + remove `RETIRED_SDLC_AGENTS`, move bespoke items intact (with `check_write_safety`, `.DS_Store` ignore/safe cleanup, symlink-to-dir safety, `if not dry_run:` on differing backups, `mutated = True` on live writes, `_agents/rules/*` untouched, `SDLC_AGENT_HINT_KEYWORDS` `[ADVISORY]`), then back up + prune/retire redundant `_agents/{skills,agents}.json` pointers. Update `.agents/skills/adopt-sdlc/SKILL.md` within budgets/tokens/Rule 10 constraints, and preserve `--update` `MANAGED_LEGACY_AGENTS` `_pristine()` semantics.
4. **Story 4: AST-Inherited, Non-Dormant `.sdlc/guard.json` (Scenarios 4.1-4.3, §3.3.3, §3.4.4)**:
   - Add `ClaudeGuardInspection` and read-only `ast.parse` `inspect_claude_guard(repo, *, git_tracked=...)` in `inspect_repo.py` (zero code execution, zero `AST-004` silent swallow), plus 4 default-safe trailing `RepoInspection` fields (`roadmap_exempted`, `has_antigravity_hooks`, `has_claude_guard`, `claude_guard`).
   - Inherit `protected_paths`, `forbid_em_dash`, `forbid_coauthored_by`, `enable_live_receipt_gate`, and `live_receipt_path` into the 26-key `build_auto_baseline_guard` (`--with-live-gate` overrides `enable_live_receipt_gate` to `True`); defer dormant `.sdlc/guard.json` when `gates` is excluded and `.claude/hooks/guard.py` is active (`dormant-guard-config-deferred`, upstream snapshot, adjusted `Next steps` item 1), and skip creating `.sdlc/guard.json` / `sdlc-guard.json` in `update.py` Phase B when `gates` is absent from `manifest["components"]`.
5. **Packer, Corpus & Test Coverage (Scenarios 1.3 & §3.4.5)**:
   - Rebuild `bootstrap.sh` via `make build-bootstrap` preserving `scripts/bootstrap/embeds.json` at `38` verbatim / `14` tokenized / `38` template (`90` total), refresh `scripts/bootstrap/corpus.json` after the implementation commit, and preserve all `62` `(char)` unit tests and `57` `(char)` E2E tests verbatim while adding Story 1-4 tests.

### 1.2 Pre-Resolved Decisions, Blast Radius & Parallel Track Invariants (Zero-Decision Contract)

- **Codebase Blast Radius (Verified Callers & Interfaces)**:
  - `scripts/bootstrap/engine/constants.py`: Imported by `inspect_repo.py`, `emit.py`, `update.py`, `adopt.py`, `cli.py`, `manifest.py`, `wizard.py`, `tests/unit/test_bootstrap_engine.py`, `tests/unit/test_multi_tool_directives.py`. Adding `RETIRED_SDLC_AGENTS`, `SDLC_AGENT_HINT_KEYWORDS`, and `CLAUDE_GUARD_HOOK_CMD` is strictly additive.
  - `scripts/bootstrap/engine/inspect_repo.py`: `inspect_repo` is called by `adopt.py` (`build_audit_report`, `run_adopt`), `update.py` (`_execute_update`), `cli.py`, and `tests/unit/test_bootstrap_engine.py`. Appending the 4 default-valued fields at the end of `RepoInspection` keeps direct `RepoInspection(...)` callers backward-compatible. `_detect_custom_skills` and `_detect_custom_agents` remain unchanged so existing `RepoInspection.custom_skills` / `custom_agents` consumers stay intact.
  - `.agents/agents/product-owner.md`: Compiled by `scripts/agent_surfaces.py` into `.codex/agents/product-owner.toml` and `.github/agents/product-owner.agent.md`, and embedded verbatim as `agent-product-owner` in `scripts/bootstrap/embeds.json`. Track B regenerates both adapters via `python3 scripts/agent_surfaces.py sync --tools codex,copilot` and verifies `test_layout_token_sources_present` (no forbidden layout tokens).
  - `scripts/bootstrap/templates/AGENTS.md` and `scripts/bootstrap/templates/README.md`: Template embeds (`agents-md`, `readme`) in `embeds.json`; bare `00-ROADMAP.md` avoids `_CITATION` hits in custom `check_docs_chain.py` and avoids `_PATH` slash-path matches in `check_agents_md.py`.
  - `.agents/skills/adopt-sdlc/SKILL.md`: Tokenized embed `skill-adopt-sdlc` (`scripts/` -> `@SDLC_SCRIPTS_REL@/`, `` `sdlc-guard.json` `` -> `` `@GUARD_CFG_REL@` ``). Must stay `<= 600` words, `description <= 1024` chars, retain literal `scripts/` and `` `sdlc-guard.json` ``, contain zero `LEGACY_TOKENS`, zero `.sdlc/scripts/` / `.sdlc/guard.json` / `@SDLC_SCRIPTS_REL@` / `@GUARD_CFG_REL@`, and zero Rule 10 unknown `` `<name>` subagent `` / `` `<name>` skill `` phrases (cite `.agents/agents/<stem>.md` paths instead).
  - `scripts/bootstrap/engine/update.py` & `adopt.py`: `adopt.py` imports `_handle_surfaces_without_gates_hooks` from `update.py`. `build_audit_report` passes `rec_components` into `_collect_conflicts(inspection, rec_components)` while `_collect_conflicts(inspection: RepoInspection, recommended_components: Sequence[str] | None = None)` preserves single-arg callers.
- **Board `#62` Nit Resolution (`adopt.py` Repeat `--adopt` Symlink Manifest Parity)**:
  - On repeat `--adopt --yes` without `gates`, physical `.claude/skills` and `.claude/agents` have already been converted to symlinks, so `is_physical_dir(...)` is `False`, while `emit.py` skips `agent_surfaces.py sync` leaving `staged_symlinks` empty. Mirror `update.py:1981-1984` directly after the `staged_symlinks` loop in `adopt.py` when `not dry_run` and `not abort_agents` and `"surfaces" in active_set`:
    ```python
    if not dry_run and not abort_agents and "surfaces" in active_set:
        for rel in (".claude/skills", ".claude/agents"):
            p = resolved / rel
            if p.is_symlink():
                files_map[rel] = {"ownership": "managed", "symlink_target": os.readlink(p)}
    ```
    This ensures pre-existing `.claude/{skills,agents}` symlinks stay recorded in `.sdlc/manifest.json` `"files"` across repeat `--adopt` without `gates` while respecting `abort_agents` and `--dry-run`.
- **Parallel Coordination & File-Disjoint Tracks (`Group 0` + Parallel `Tracks A/B` -> `Track C` -> `Ship`)**:
  - **Group 0 (Sequential Pre-Flight)**: Set `"enable_stop_gate": false` in `sdlc-guard.json` before launching parallel `share` workers; Track C restores `"enable_stop_gate": true`.
  - **Tracks A & B are 100% file-disjoint**: Zero overlapping paths. Track A isolates tool caches in `/tmp/pytest-polish-a`, `/tmp/ruff-polish-a`, `/tmp/mypy-polish-a` and runs `.venv/bin/pytest`, `.venv/bin/ruff check`, `.venv/bin/mypy` (0 errors), plus `/usr/bin/python3` checks (`py_compile` + `unittest` on `test_bootstrap_engine.py`). Track B isolates tool caches in `/tmp/pytest-polish-b`, `/tmp/ruff-polish-b` and runs `python3 scripts/agent_surfaces.py check`, `.venv/bin/pytest` on directive/docs-alignment/readme tests, and `.venv/bin/ruff check`. Neither parallel track runs `make verify`, `build_bootstrap.py --check`, or `test_bootstrap_embed_parity.py`.
  - **Track C runs sequentially after Tracks A & B merge**: First verifies the join (`check_agents_md.py`, `agent_surfaces.py check`, `check_docs_chain.py`) and removes `/tmp/*-polish-{a,b}`. Runs full pre-commit verification (`make verify`, `CI=true make verify`, `make eval`, `make doctor`, `make drift`, `make review-pr`, `build_bootstrap.py --check`, `check_docs_chain.py --require-plan-for-code --base main`, `/usr/bin/python3` checks), commits the implementation commit (`<impl_sha>`) with explicit `git add -- <paths>`, runs `python3 scripts/build_bootstrap.py refresh-corpus && python3 scripts/build_bootstrap.py build`, re-runs all verification gates, ticks Group 0 + Tracks A-C + Section 5 checkboxes (`status: in-progress`, leaving `- [ ] **Ship**` unticked), regenerates `docs/INDEX.md`, and commits `corpus.json` / `bootstrap.sh` / `docs/INDEX.md` / plan updates.
- **Python 3.9+, AST & Token Hygiene**:
  - Every `scripts/bootstrap/engine/*.py` edit includes `from __future__ import annotations`, avoids Python 3.10+ runtime syntax (`isinstance(..., X | Y)` or `datetime.UTC`), and triggers zero `AST-001`..`AST-008` findings (especially zero `AST-004` silent exception swallows in `inspect_claude_guard` and `custom_docs_chain_exempts_roadmap`).
  - Modified `tests/unit/` files keep zero raw `LEGACY_TOKENS` literals (construct any legacy harness strings dynamically), zero workstation home paths, and zero `check_todos.py` violations.

---

## 2. File Change Map

*Target Scope & File Boundary (`Create | Modify | Delete`) & Zero-Decision Rule: Every path, symbol contract, and choice is settled here before implementation begins. When `enforce_plan_file_boundary: true` is enabled in `sdlc-guard.json` (`.sdlc/guard.json`), writes to `code_prefixes` paths outside this table are denied automatically.*

| Path | Change Type | Track | Purpose / Description |
| :--- | :--- | :--- | :--- |
| `sdlc-guard.json` | Modify | Group 0 | Temporarily set `"enable_stop_gate": false` for parallel `share` worker turns; restored in Track C |
| `scripts/bootstrap/engine/constants.py` | Modify | Track A | Add `RETIRED_SDLC_AGENTS` (23 stems, disjoint from `CATALOG_AGENTS`), `SDLC_AGENT_HINT_KEYWORDS` (17 substrings), and `CLAUDE_GUARD_HOOK_CMD` |
| `scripts/bootstrap/engine/inspect_repo.py` | Modify | Track A | Add `ClaudeGuardInspection`, `custom_docs_chain_exempts_roadmap(repo)`, AST-only zero-`AST-004` `inspect_claude_guard(repo, *, git_tracked=...)`, and 4 default-safe trailing `RepoInspection` fields |
| `tests/unit/test_bootstrap_engine.py` | Modify | Track A | Preserve all 12 existing `(char)` tests verbatim; add Track A Red->Green unit tests for new constants, roadmap exemption, `RepoInspection` defaults, and `inspect_claude_guard` |
| `.agents/agents/product-owner.md` | Modify | Track B | Update lines 3, 14, and 21 to cite bare `00-ROADMAP.md (when present)` instead of `docs/plans/00-ROADMAP.md` |
| `.codex/agents/product-owner.toml` | Modify | Track B | Regenerated via `python3 scripts/agent_surfaces.py sync --tools codex,copilot` |
| `.github/agents/product-owner.agent.md` | Modify | Track B | Regenerated via `python3 scripts/agent_surfaces.py sync --tools codex,copilot` |
| `scripts/bootstrap/templates/AGENTS.md` | Modify | Track B | Update line 100 to cite bare `` `00-ROADMAP.md` (when present) `` instead of `` `docs/plans/00-ROADMAP.md` `` |
| `scripts/bootstrap/templates/README.md` | Modify | Track B | Update line 3 badge target to `(docs/plans/README.md)` and line 38 to cite `` (`00-ROADMAP.md` when present) `` |
| `.agents/skills/adopt-sdlc/SKILL.md` | Modify | Track B | Document automatic `.claude/` consolidation, retired vs bespoke triage, `_agents/*.json` pruning, `00-ROADMAP.md` skip, hook dedup, and deferred `` `sdlc-guard.json` `` (`<= 600` words, zero `LEGACY_TOKENS`, zero Rule 10 unknown phrases, keeping `scripts/` and `` `sdlc-guard.json` ``) |
| `tests/unit/test_multi_tool_directives.py` | Modify | Track B | Preserve all 29 existing `(char)` tests verbatim; extend `test_adopt_sdlc_skill_contract` and add bare `00-ROADMAP.md` checks on `product-owner.*` and `templates/{AGENTS,README}.md` |
| `scripts/bootstrap/engine/update.py` | Modify | Track C | Update `_render_hooks_for_claude_guard` (2-space JSON `PreToolUse`-only `CLAUDE_GUARD_HOOK_CMD`), `_handle_surfaces_without_gates_hooks` (`_agents/hooks.json` dedup + idempotent `rewritten` emission never passing unrewritten `agent_guard.py` bytes through), and Phase B `gates`-excluded skip guards for `00-ROADMAP.md` and `.sdlc/guard.json` / `sdlc-guard.json` |
| `scripts/bootstrap/engine/adopt.py` | Modify | Track C | Implement Spec §3.3-§3.4 contracts (`recommend_components`, AST-inherited 26-key `build_auto_baseline_guard`, mutually exclusive `_collect_conflicts(inspection, recommended_components=None)`, `00-ROADMAP.md` skip, `.claude/` consolidation + `.DS_Store` + `_agents/*.json` pruning, `abort_agents` `.agents/hooks.json` guard, `#62` Nit repeat `--adopt` symlink recording in `files_map`, deferred `.sdlc/guard.json`, adjusted `Next steps` item 1) |
| `tests/unit/test_bootstrap_adopt_and_update.py` | Modify | Track C | Preserve all 16 existing `(char)` tests verbatim; add/update Spec §3.4.5 unit tests across `TestAdoptEngine` and `TestUpdateEngineSafety` (incl. `#62` Nit) |
| `tests/unit/test_bootstrap_embed_parity.py` | Modify | Track C | Preserve all 5 existing `(char)` tests verbatim (keeping `38/14/38 = 90` counts); verify zero `_CITATION` hits across all 40 `baseline`+`surfaces` embeds |
| `tests/integration/test_bootstrap_e2e.py` | Modify | Track C | Preserve all 57 existing `(char)` E2E tests verbatim; extend `test_adopt_codahive_shaped_polyglot_foreign_sdlc_audit_and_apply` and add Spec §3.4.5 foreign-SDLC polish E2E assertions |
| `sdlc-guard.json` | Modify | Track C | Restore `"enable_stop_gate": true` after Tracks A & B merge |
| `docs/FEATURE-MAP.md` | Modify | Track C | Document foreign-SDLC polish capabilities in Section 3 while keeping `Verified against` stamp `07aa686` until Ship |
| `bootstrap.sh` | Modify | Track C | Rebuild zipapp via `make build-bootstrap` (`python3 scripts/build_bootstrap.py build`) |
| `docs/INDEX.md` | Modify | Track C | Regenerate via `python3 scripts/generate_docs_index.py` |
| `scripts/bootstrap/corpus.json` | Modify | Track C | Refresh post-impl commit via `python3 scripts/build_bootstrap.py refresh-corpus && python3 scripts/build_bootstrap.py build` |
| `docs/plans/2026-12-07-adopt-foreign-sdlc-polish-plan.md` | Modify | Track C | Tick Group 0 and Tracks A-C build & proof checkboxes and set `status: in-progress`; leave `- [ ] **Ship**` unticked |
| `docs/plans/00-ROADMAP.md` | Modify | Ship | Stage 5 `pr-review` marks `adopt-foreign-sdlc-polish` milestone shipped |
| `docs/FEATURE-MAP.md` | Modify | Ship | Stage 5 `pr-review` updates `Verified against` stamp |
| `docs/INDEX.md` | Modify | Ship | Stage 5 `pr-review` regenerates index after `shipped` stamp |
| `docs/plans/2026-12-07-adopt-foreign-sdlc-polish-plan.md` | Modify | Ship | Stage 5 `pr-review` ticks `- [x] **Ship**` and sets `status: shipped` + `shipped: <impl_sha>` |

---

## 3. Micro-Stepped Execution Groups

### Execution Group 0: Pre-Flight Coordination (Sequential)

- [x] **0.1**: Verify branch `feat/adopt-foreign-sdlc-polish`, approved spec `docs/specs/2026-12-07-adopt-foreign-sdlc-polish-design.md` (`status: approved`, `approved_by: Maintainer`, `approved_on: 2026-12-07`), and promoted/active plan `docs/plans/2026-12-07-adopt-foreign-sdlc-polish-plan.md` (`status: approved` -> `status: in-progress`).
- [x] **0.2**: Edit `sdlc-guard.json` to set `"enable_stop_gate": false` transiently before spawning parallel `share`-workspace workers (restored in Track C).

---

### Execution Group 1 (Parallel Track A): `engine-constants-and-inspect`

**Owned paths (100% disjoint)**: `scripts/bootstrap/engine/constants.py`, `scripts/bootstrap/engine/inspect_repo.py`, `tests/unit/test_bootstrap_engine.py`.

1. **Red: Author Track A Unit Tests**:
   - [x] **A1**: In `tests/unit/test_bootstrap_engine.py`, preserve **all 12 existing `(char)` tests verbatim**:
     - `TestConstants`: `test_constants_and_resolvers`
     - `TestCorpus`: `test_load_corpus_from_file_and_pyz_and_known_upstream`
     - `TestInspectRepo`: `test_provenance_classification_priority_with_foreign_before_review_only`, `test_detect_stacks_polyglot_order_and_toml_multiline_parser`, `test_inherited_root_stamps_gitignore_case_symlinks_and_unspeced`
     - `TestEmit`: `test_ensure_agents_unignored_and_external_ignore_abort`, `test_symlink_and_case_collision_guards_and_layout_tokens`, `test_emit_sdlc_tree_component_filtering_and_polyglot`
     - `TestManifestPluginsWizard`: `test_manifest_roundtrip_version_resolution_and_literal`, `test_plugins_reject_unknown_and_run_only_cli_on_path`, `test_wizard_prompt_input_polyglot_choice_fallback_and_abort`
     - `TestBuildBootstrapZipapp`: `test_deterministic_build_semantic_check_and_dual_format_refresh`
     Add Red tests covering:
     - `RETIRED_SDLC_AGENTS` (exact 23 stems, `CATALOG_AGENTS.isdisjoint(RETIRED_SDLC_AGENTS)`), `SDLC_AGENT_HINT_KEYWORDS` (17 lowercase substrings), and `CLAUDE_GUARD_HOOK_CMD`.
     - `custom_docs_chain_exempts_roadmap(repo)` returning `True` when `scripts/check_docs_chain.py` is absent or symlink or contains `"00-ROADMAP.md"`, and `False` when regular file omits `"00-ROADMAP.md"` or fails to read (`OSError`).
     - Direct `RepoInspection(...)` constructor compatibility with all 4 new default-safe fields (`roadmap_exempted=True`, `has_antigravity_hooks=False`, `has_claude_guard=False`, `claude_guard=ClaudeGuardInspection()`), and `inspect_repo(repo)` population.
     - `inspect_claude_guard(repo)` read-only `ast.parse` extraction (confirming zero import/execution via top-level side-effect marker in fixture) for `PROTECTED` / `PROTECTED_PATHS` (including `frozenset`/`set`/`tuple`/`list` wrappers, deduplicated preserving order), `EM_DASH`, `_COAUTHOR` / `COAUTHOR` (`str` and `re.compile(...)`), `LIVE_RECEIPT_REL`, and `def check_live_receipt*` (`FunctionDef` / `AsyncFunctionDef`), plus non-literal dynamic fallback (`dynamic_flags`) and `SyntaxError` / `UnicodeDecodeError` (`parse_error`, zero silent swallows).

2. **Green: Implement Constants & Static Inspection Helpers**:
   - [x] **A2**: Update `scripts/bootstrap/engine/constants.py` to define `RETIRED_SDLC_AGENTS` (exact 23 stems per Spec §3.4.3), `SDLC_AGENT_HINT_KEYWORDS` (exact 17 substrings per Spec §3.4.3), and `CLAUDE_GUARD_HOOK_CMD` (exact cwd-safe shell command per Spec §3.4.2).
   - [x] **A3**: Update `scripts/bootstrap/engine/inspect_repo.py` to define `ClaudeGuardInspection` (frozen dataclass per Spec §3.3.3), `custom_docs_chain_exempts_roadmap(repo)` (Spec §3.4.1), `inspect_claude_guard(repo, *, git_tracked=None)` (Spec §3.4.4, `ast.parse` only, explicit `except (OSError, UnicodeDecodeError, SyntaxError) as exc:` with zero `AST-004` silent swallow), and append `roadmap_exempted`, `has_antigravity_hooks`, `has_claude_guard`, and `claude_guard` with backward-compatible defaults to `RepoInspection` populated in `inspect_repo()`. Keep `_detect_custom_skills` and `_detect_custom_agents` untouched.

3. **Refactor & Track A Scoped Verify (do NOT run `make verify` or `build_bootstrap.py --check`)**:
   - [x] **A4**: Clean up types/docstrings for Python 3.9+ compatibility and run scoped checks with isolated `/tmp/*-polish-a` directories:
     - `mkdir -p /tmp/pytest-polish-a /tmp/ruff-polish-a /tmp/mypy-polish-a`
     - `TMPDIR=/tmp/pytest-polish-a .venv/bin/pytest -o cache_dir=/tmp/pytest-polish-a/cache --basetemp=/tmp/pytest-polish-a/tmp tests/unit/test_bootstrap_engine.py`
     - `.venv/bin/ruff check --cache-dir /tmp/ruff-polish-a scripts/bootstrap/engine/constants.py scripts/bootstrap/engine/inspect_repo.py tests/unit/test_bootstrap_engine.py`
     - `.venv/bin/mypy --cache-dir /tmp/mypy-polish-a scripts/bootstrap/engine/constants.py scripts/bootstrap/engine/inspect_repo.py` (0 errors)
     - `/usr/bin/python3 -m py_compile scripts/bootstrap/engine/constants.py scripts/bootstrap/engine/inspect_repo.py tests/unit/test_bootstrap_engine.py && /usr/bin/python3 -m unittest tests/unit/test_bootstrap_engine.py`

---

### Execution Group 2 (Parallel Track B): `surfaces-and-templates`

**Owned paths (100% disjoint)**: `.agents/agents/product-owner.md`, `.codex/agents/product-owner.toml`, `.github/agents/product-owner.agent.md`, `scripts/bootstrap/templates/AGENTS.md`, `scripts/bootstrap/templates/README.md`, `.agents/skills/adopt-sdlc/SKILL.md`, `tests/unit/test_multi_tool_directives.py`.

1. **Red: Author Surface, Template & Skill Contract Tests**:
   - [x] **B1**: In `tests/unit/test_multi_tool_directives.py`, preserve **all 29 existing `(char)` tests verbatim**:
     - `test_agent_surfaces_check_passes`, `test_directive_files_and_retired_surfaces`, `test_core_sdlc_rules_live_in_agents_md`, `test_trigger_and_tool_matrices`, `test_skill_catalog`, `test_former_commands_absorbed_into_skills`, `test_subagent_catalog_and_claude_symlinks`, `test_generated_adapters_present`, `test_guard_wired_for_hook_capable_harnesses`, `test_dsh_directives`, `test_uv_cache_isolation_in_scripts_and_makefile`, `test_verify_runs_agent_surfaces_check`, `test_tier1_verifier_tdd_skill_lessons_and_gitignore`, `test_spec_template_and_authoring_guides_require_mermaid_diagrams`, `test_egm_native_primitives_and_repo_enablement`, `test_v2_bounded_convergence_and_clean_native_reviewer_references`, `test_companion_plugin_registry`, `test_rule2_human_instructed_approval_text`, `test_engineer_never_stamps_shipped`, `test_plan_template_has_ship_group_and_stamp_comments`, `test_spec_template_sign_off_mirrors_front_matter`, `test_pr_review_stamps_shipped_with_ship_box`, `test_every_skill_has_guardrail_sections`, `test_secure_api_checklist_ids_and_owasp_coverage`, `test_bug_fix_skill_contract`, `test_tdd_description_no_longer_claims_bug_entry`, `test_layout_token_sources_present`, `test_adopt_sdlc_skill_contract`, `test_polyglot_scaffold_templates`.
     Extend `test_adopt_sdlc_skill_contract` (preserving `<= 600` words, `description <= 1024`, `## Do NOT use when` + `## Output checklist` bullets, zero `LEGACY_TOKENS`, zero Rule 10 unknown phrases, literal `scripts/` and `` `sdlc-guard.json` ``, zero forbidden `.sdlc/scripts/` / `.sdlc/guard.json` / `@SDLC_SCRIPTS_REL@` / `@GUARD_CFG_REL@` literals) to assert `.claude/` consolidation, retired vs bespoke triage (`custom-agent-sdlc-check`), `_agents/*.json` pruning, `00-ROADMAP.md` skip, hook deduplication, and deferred `` `sdlc-guard.json` `` instructions; add assertions confirming bare `00-ROADMAP.md` citations (zero `docs/plans/00-ROADMAP.md`) across `.agents/agents/product-owner.md`, `.codex/agents/product-owner.toml`, `.github/agents/product-owner.agent.md`, `scripts/bootstrap/templates/AGENTS.md`, and `scripts/bootstrap/templates/README.md` (with line 3 badge target `(docs/plans/README.md)`).

2. **Green: Update Surfaces, Templates & `adopt-sdlc` Skill**:
   - [x] **B2**: Update `.agents/agents/product-owner.md` lines 3, 14, and 21 to cite `00-ROADMAP.md (when present)` per Spec §3.4.1, and regenerate `.codex/agents/product-owner.toml` and `.github/agents/product-owner.agent.md` via `python3 scripts/agent_surfaces.py sync --tools codex,copilot`.
   - [x] **B3**: Update `scripts/bootstrap/templates/AGENTS.md` line 100 (`; milestones in \`00-ROADMAP.md\` (when present).`) and `scripts/bootstrap/templates/README.md` line 3 (`(docs/plans/README.md)`) and line 38 (`` (`00-ROADMAP.md` when present). ``).
   - [x] **B4**: Update `.agents/skills/adopt-sdlc/SKILL.md` steps 2-4 and checklist per Spec §3.4.3 (`<= 600` words, zero `LEGACY_TOKENS`, zero Rule 10 unknown `` `<name>` subagent `` / `` `<name>` skill `` phrases, retaining `scripts/` and `` `sdlc-guard.json` ``, zero forbidden `.sdlc/*` / `@..._REL@` strings).

3. **Refactor & Track B Scoped Verify (do NOT run `make verify`, `build_bootstrap.py --check`, or `test_bootstrap_embed_parity.py`)**:
   - [x] **B5**: Run scoped Track B verification with isolated `/tmp/*-polish-b` caches:
     - `mkdir -p /tmp/pytest-polish-b /tmp/ruff-polish-b`
     - `python3 scripts/agent_surfaces.py check`
     - `TMPDIR=/tmp/pytest-polish-b .venv/bin/pytest -o cache_dir=/tmp/pytest-polish-b/cache --basetemp=/tmp/pytest-polish-b/tmp tests/unit/test_multi_tool_directives.py tests/unit/test_docs_alignment.py tests/unit/test_readme_cleanliness.py`
     - `.venv/bin/ruff check --cache-dir /tmp/ruff-polish-b tests/unit/test_multi_tool_directives.py`

---

### Execution Group 3 (Sequential Track C, After Tracks A & B Merge): `update-adopt-pack-e2e-and-corpus`

**Precondition**: Tracks A and B merged cleanly.

1. **Join Check & Cleanup**:
   - [x] **C1**: Run join verification `python3 scripts/check_agents_md.py && python3 scripts/agent_surfaces.py check && python3 scripts/check_docs_chain.py`, and remove `/tmp/pytest-polish-a /tmp/ruff-polish-a /tmp/mypy-polish-a /tmp/pytest-polish-b /tmp/ruff-polish-b`.

2. **Red: Author Adopt, Update, Parity & E2E Tests**:
   - [x] **C2**: Update unit, parity, and E2E suites while preserving all existing `(char)` tests verbatim:
     - `tests/unit/test_bootstrap_adopt_and_update.py` (**preserve all 16 `(char)` tests**: `TestCliExitContract` 4, `TestAdoptEngine` 9, `TestUpdateEngineSafety` 3): add/extend Story 1-4 tests per Spec §3.4.5 covering:
       - `00-ROADMAP.md` skipped (`not force`) + upstream backup + `roadmap-incompatible-docs-chain` conflict vs emitted when exempted/`gates`/`--force`;
       - `_agents/hooks.json` deduplication (`existing-antigravity-hooks` `info` + `abort_agents` `.agents/hooks.json` suppression);
       - `_render_hooks_for_claude_guard` deterministic 2-space JSON (`PreToolUse`-only, no `"Stop"`, `CLAUDE_GUARD_HOOK_CMD` tested via `sh -c` from both repo root and `.agents/`), repeat `--adopt --yes` `UNCHANGED` idempotency, `--update --yes` upgrade of pristine older `guard.py` hook, and customized `.agents/hooks.json` preservation (never emitting unrewritten `agent_guard.py`);
       - Mutually exclusive `conflicts[]` (`catalog-skill-replace`, `catalog-agent-replace` on `.claude/agents/verifier.md`, `retired-sdlc-agent` `warning`, `custom-agent-sdlc-check` `warning`, `custom-agent` `info`, `redundant-agents-pointer` `info`, `invalid-agents-pointer` `warning`, `dormant-guard-config-deferred` `info`, `guard-ast-dynamic` `info`);
       - `.claude/{skills,agents}` consolidation (`CATALOG_SKILLS`/`CATALOG_AGENTS` backup+replace, `RETIRED_SDLC_AGENTS` backup+remove, bespoke moves + `check_write_safety` on `.agents/agents/`, `.DS_Store` ignore/safe cleanup, symlink-to-dir safety, `--dry-run` differing-collision zero-write/zero-backup, `_agents/{skills,agents}.json` backup+prune/retire + invalid JSON `[ADVISORY]`, `_agents/rules/*` preservation, `abort_agents=True` fail-safe, and `#62` Nit repeat `--adopt` without `gates` retaining `.claude/{skills,agents}` symlinks in `manifest["files"]`);
       - AST-inherited 26-key `auto_baseline_guard` + `--with-live-gate` override + deferred `.sdlc/guard.json` -> `upstream/.sdlc/guard.json` + adjusted `Next steps` item 1 + `--update` skip when `gates` absent from `manifest["components"]` (while `TestUpdateEngineSafety` `MANAGED_LEGACY_AGENTS` `_pristine()` preservation remains unchanged).
     - `tests/unit/test_bootstrap_embed_parity.py` (**preserve all 5 `(char)` tests** keeping `38` verbatim / `14` tokenized / `38` template = `90` embeds): add assertion verifying zero `_CITATION` hits across all 40 `baseline`+`surfaces` embeds (excluding skipped `00-ROADMAP.md`).
     - `tests/integration/test_bootstrap_e2e.py` (**preserve all 57 `(char)` E2E tests**): update/extend `test_adopt_codahive_shaped_polyglot_foreign_sdlc_audit_and_apply` (reflecting `.claude/agents/verifier.md` catalog replacement while retaining bespoke non-catalog `.claude/agents/<bespoke>.md` moves and `../.claude/hooks/guard.py` assertion) and add Spec §3.4.5 E2E assertions covering skipped `00-ROADMAP.md`, zero `_CITATION`/`check_agents_md` `00-ROADMAP.md` errors on emitted `AGENTS.md`/`README.md`, deferred `.sdlc/guard.json`, `PreToolUse`-only cwd-safe `.agents/hooks.json` tested from both repo root and `.agents/` plus repeat `--adopt` & `--update` non-corruption, `_agents/hooks.json` deduplication, `.claude/{skills,agents}` symlink consolidation + `RETIRED_SDLC_AGENTS` removal + `.DS_Store` safety + `_agents/{skills,agents}.json` pruning, `_agents/rules/*` preservation, and `abort_agents=True` protection.

3. **Green: Implement Hook, Update, Adopt, Guard Restore & Packer Updates**:
   - [x] **C3**: Update `scripts/bootstrap/engine/update.py`:
     - `_render_hooks_for_claude_guard`: parse JSON via `json.loads` (returning `(None, upstream)` if parse fails or top-level is not `dict`), remove `"Stop"`, set `"command"` on every hook entry under `PreToolUse` to `CLAUDE_GUARD_HOOK_CMD`, and serialize as 2-space indented JSON ending with `"\n"`.
     - `_handle_surfaces_without_gates_hooks`: when `exact_regular_file(target, "_agents/hooks.json")` and `not force`, skip `.agents/hooks.json`, queue upstream snapshot + emit `[ADVISORY]`; else when `has_claude_guard`, always render `rewritten` (never pass unrewritten `agent_guard.py` `src_path` through), write `rewritten` + upstream snapshot + `[ADVISORY]` when `not exists_on_disk or force`, or silently emit `(rel, rewritten_file)` when `exists_on_disk and not force` so repeat `--adopt` (`UNCHANGED`), pristine older `guard.py` `--update` (`UPDATE`), and customized `.agents/hooks.json` (`WARN+SKIP`/`SKIP (user-owned)`) all work cleanly; retain `.claude/settings.json` deferral behavior.
     - `_execute_update` Phase B: skip writing `docs/plans/00-ROADMAP.md` when `"gates" not in active_set`, `not force`, `not custom_docs_chain_exempts_roadmap(target)`, and `dst_bytes is None` (queue upstream snapshot + `[ADVISORY]`); skip creating `.sdlc/guard.json` / `sdlc-guard.json` when `"gates" not in active_set`, `exact_regular_file(target, ".claude/hooks/guard.py", git_tracked=tracked)`, `not force`, and `dst_bytes is None` (queue upstream snapshot + `[ADVISORY]`). Keep `MANAGED_LEGACY_AGENTS` `_pristine()` preservation intact.
   - [x] **C4**: Update `scripts/bootstrap/engine/adopt.py`:
     - `recommend_components(inspection)`: use `inspection.has_claude_guard or exact_regular_file(inspection.target, ".claude/hooks/guard.py")` when deciding `"gates"`.
     - `build_auto_baseline_guard(inspection, *, with_live_gate=False)`: inherit `protected_paths`, `forbid_em_dash`, `forbid_coauthored_by`, `enable_live_receipt_gate` (`bool(with_live_gate or inspection.claude_guard.enable_live_receipt_gate)`), and `live_receipt_path` (defaulting to `".playwright-mcp/live-verification-receipt.json"`), keeping exact 26 keys.
     - `_collect_conflicts(inspection: RepoInspection, recommended_components: Sequence[str] | None = None)` + `build_audit_report` passing `rec_components`: enforce mutually exclusive skill/agent conflict codes, emit `roadmap-incompatible-docs-chain` / `existing-antigravity-hooks` / `dormant-guard-config-deferred` only when `"gates" not in rec_set`, plus `guard-ast-dynamic`, `redundant-agents-pointer`, and `invalid-agents-pointer`.
     - `run_adopt`: guard `abort_agents` `.agents/hooks.json` `[MANUAL MIGRATION]` check with `and not exact_regular_file(resolved, "_agents/hooks.json")`; run `.claude/{skills,agents}` consolidation before `staged_files` and `staged_symlinks` when `"surfaces" in active_set` and `not abort_agents` (`CATALOG_*` backup+replace, `RETIRED_SDLC_AGENTS` backup+remove, bespoke move with `check_write_safety` + `SDLC_AGENT_HINT_KEYWORDS` `[ADVISORY]`, `.DS_Store` ignore/safe cleanup, symlink-to-dir safe skip, `if not dry_run:` on differing backups, `mutated = True` on live mutations, `_agents/rules/*` untouched, `../.agents/{skills,agents}` symlink creation + `files_map` entry, `_agents/{skills,agents}.json` backup+prune/retire strictly after symlink consolidation succeeds or would succeed under `--dry-run`); skip unexempted `docs/plans/00-ROADMAP.md` and dormant `.sdlc/guard.json` when `"gates" not in active_set` and `not force`; mirror `update.py:1981-1984` after the `staged_symlinks` loop (`if not dry_run and not abort_agents and "surfaces" in active_set:`) for `#62` Nit repeat `--adopt` symlink manifest retention; adjust `Next steps` item 1 when `.sdlc/guard.json` was deferred.
   - [x] **C5**: Restore `"enable_stop_gate": true` in `sdlc-guard.json`.
   - [x] **C6**: Update `docs/FEATURE-MAP.md` (Section 3 Standalone Project Bootstrapper) to document foreign-SDLC polish behaviors (`00-ROADMAP.md` skip & bare citations, `_agents/hooks.json` dedup & cwd-safe `PreToolUse`-only `.agents/hooks.json`, `.claude/` -> `.agents/` consolidation + `RETIRED_SDLC_AGENTS` + `_agents/*.json` pruning, AST-inherited & deferred `.sdlc/guard.json`), keeping existing `Verified against` stamp (`07aa686`) unchanged until Ship.
   - [x] **C7**: Rebuild `bootstrap.sh` via `make build-bootstrap` (`python3 scripts/build_bootstrap.py build`) and regenerate `docs/INDEX.md` via `python3 scripts/generate_docs_index.py`.

4. **Refactor, Full Verification, Impl Commit, Corpus Refresh & Re-Verify**:
   - [x] **C8**: Run full pre-commit verification suite:
     - `make verify`
     - `CI=true make verify`
     - `make eval`
     - `make doctor`
     - `make drift`
     - `make review-pr`
     - `python3 scripts/build_bootstrap.py --check`
     - `python3 scripts/check_docs_chain.py --require-plan-for-code --base main`
     - `/usr/bin/python3 -m py_compile scripts/bootstrap/engine/*.py && /usr/bin/python3 bootstrap.sh --help`
   - [x] **C9**: Stage explicit paths (`git add -- <explicit paths>`) and commit implementation commit `<impl_sha>` on `feat/adopt-foreign-sdlc-polish` (`docs/FEATURE-MAP.md` updated in this branch). Then run `python3 scripts/build_bootstrap.py refresh-corpus && python3 scripts/build_bootstrap.py build`, re-run `make verify`, `CI=true make verify`, `make eval`, `make doctor`, `python3 scripts/build_bootstrap.py --check`, and `python3 scripts/check_docs_chain.py --require-plan-for-code --base main`, tick Group 0 + Track A-C + Section 5 checkboxes (`status: in-progress`, leaving `- [ ] **Ship**` unticked), regenerate `docs/INDEX.md`, and commit `scripts/bootstrap/corpus.json`, `bootstrap.sh`, `docs/INDEX.md`, and `docs/plans/2026-12-07-adopt-foreign-sdlc-polish-plan.md` with explicit `git add -- <paths>`.

---

### Execution Group 4: Ship (Stage 5, `pr-review` only)

<!-- Do NOT tick this box during Stage 3 Build or Stage 4 Test.
     Only `pr-review` (Stage 5) ticks `- [x] **Ship**`, stamps `status: shipped`
     and `shipped: <impl_sha>` in front matter on the branch (`<impl_sha>` MUST
     equal a real git commit hash containing the implementation on the branch),
     updates `docs/plans/00-ROADMAP.md` and `docs/FEATURE-MAP.md` `Verified against`,
     regenerates `docs/INDEX.md`, and opens/merges the PR via `gh pr merge --merge`. -->

- [x] **Ship**: Run Stage 5 `pr-review` (`make review-pr` + adversarial diff pass + fresh `verifier`), tick this Ship box, stamp `status: shipped` and `shipped: <impl_sha>` in front matter, update `docs/plans/00-ROADMAP.md` and `docs/FEATURE-MAP.md` `Verified against` stamp, regenerate `docs/INDEX.md`, commit on branch, open PR, and merge via `gh pr merge --merge`.

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| Pre-existing `.claude/{skills,agents}` symlinks dropped from `.sdlc/manifest.json` on repeat `--adopt` without `gates` (`#62` Nit) | Medium | Mirror `update.py:1981-1984` right after the `staged_symlinks` loop in `adopt.py` when `not dry_run and not abort_agents and "surfaces" in active_set`, and verify with a repeat `--adopt` test |
| `_render_hooks_for_claude_guard` / `_handle_surfaces_without_gates_hooks` passes unrewritten `agent_guard.py` bytes on repeat `--adopt` or `--update` | High | Always render `rewritten` when `has_claude_guard` is `True`; pass `(rel, rewritten_file)` silently when `exists_on_disk and not force` so `UNCHANGED`, pristine `--update`, and customized preservation never fall back to `agent_guard.py` |
| Accidental deletion of bespoke domain skills/agents, `.claude/agents/` collisions, or `_agents/rules/*` mutation during consolidation | High | Backup all replaced/moved/removed/pruned items before mutation; remove only the 23 `RETIRED_SDLC_AGENTS` stems automatically; call `check_write_safety` on both `.agents/skills/*` and `.agents/agents/*`; guard symlink-to-dir away from `shutil.rmtree`; ignore/clean `.DS_Store` safely; keep `abort_agents` abort and `_agents/rules/*` untouched |
| `product-owner.md`, `templates/{AGENTS,README}.md`, or `adopt-sdlc/SKILL.md` edits cause adapter, token, Rule 10, or embed parity drift | High | Run `agent_surfaces.py sync --tools codex,copilot` in Track B; enforce `<= 600` words, `scripts/` + `` `sdlc-guard.json` `` tokens, zero `LEGACY_TOKENS`, and zero Rule 10 unknown phrases; rebuild `bootstrap.sh` (`38/14/38 = 90` embeds) and scan 40 `baseline`+`surfaces` embeds for zero `_CITATION` hits in Track C |
| Dynamic constants or syntax errors in `.claude/hooks/guard.py` trigger `AST-004` silent swallow or Python 3.9 incompatibility | Medium | Use `ast.parse` only with explicit `except (OSError, UnicodeDecodeError, SyntaxError) as exc:` recording `parse_error`, emit `guard-ast-dynamic`, include `from __future__ import annotations`, and verify with `/usr/bin/python3` and `test_py39_compat.py` |
| Parallel Tracks A & B collide on shared caches, `bootstrap.sh`, or `enable_stop_gate` | High | Keep Track A and Track B 100% file-disjoint; use transient `"enable_stop_gate": false` in Group 0; isolate caches in `/tmp/*-polish-{a,b}`; defer `bootstrap.sh` rebuild, `make verify`, and `corpus.json` refresh to sequential Track C |

---

## 5. Proof of Correctness & Harness

- [x] **P1**: `python3 scripts/generate_docs_index.py && python3 scripts/check_docs_chain.py --require-plan-for-code --base main` exits `0` after final corpus commit.
- [x] **P2**: `python3 scripts/build_bootstrap.py --check` and `python3 scripts/agent_surfaces.py check` exit `0`, with `38/14/38 = 90` embeds unchanged and zero `_CITATION` hits across all 40 `baseline`+`surfaces` embeds.
- [x] **P3**: `make verify` and `CI=true make verify` (`ruff`, `mypy_ratchet.py`, diff `check_todos.py` anti-shortcut gate, docs/index/directive/surface/boundary/feature-map checks, and full unit + integration pytest suites including all `62` preserved `(char)` unit tests across modified unit suites, all `57` preserved `(char)` E2E tests in `tests/integration/test_bootstrap_e2e.py`, and all new Story 1-4 tests) exit `0`.
- [x] **P4**: `make eval`, `make doctor`, `make drift`, and `make review-pr` exit `0`.
- [x] **P5**: `/usr/bin/python3 -m py_compile scripts/bootstrap/engine/*.py` and `/usr/bin/python3 bootstrap.sh --help` exit `0` on Python 3.9+.
- [x] **P6**: Zero anti-shortcut violations (`check_todos.py`), zero workstation home paths in tracked docs/configs, and zero nonexistent dated `docs/` citations.
