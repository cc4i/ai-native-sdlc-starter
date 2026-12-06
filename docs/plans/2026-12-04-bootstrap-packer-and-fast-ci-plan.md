---
slug: bootstrap-packer-and-fast-ci
kind: plan
status: shipped
shipped: 748d0d2
parent: docs/specs/2026-12-04-bootstrap-packer-and-fast-ci-design.md
---

# Plan: Phase 2 Bootstrap Packer, Fast Verification & CI/Supply-Chain Hardening

**Linked Spec**: [`2026-12-04-bootstrap-packer-and-fast-ci-design.md`](../specs/2026-12-04-bootstrap-packer-and-fast-ci-design.md)  
**Author**: Architect Agent (`p2-scout`)  
**Date**: 2026-12-04  
**Approval**: Approved by Maintainer on 2026-12-04 (explicit chat instruction)  

---

## 1. Scope & Strategy

- **Objective**: Implement all 7 pillars of the approved spec: packer, fast verification, repository CI, bootstrapped CI, supply chain, Python ≥ 3.9, and the boundaries allowlist. Phase 1's hardened scripts reach bootstrapped projects through a generated `bootstrap.sh`, and every gate stays green.
- **Strategy**: Strict Red → Green → Refactor/Verify TDD in two file-disjoint parallel tracks on the shared working tree, without intermediate commits (as in Phase 1):
  - **Track A** (Groups 1–4) owns the packer and bootstrapped content.
  - **Track B** (Groups 5–8) owns the harness, CI, supply chain, and standalone scripts.
  - **Track A pack-and-prove** (Group 9) starts only after Track B posts done.
  - **Final group** (Group 10) handles docs, full verification, Stage 5 review, and the ship stamp.

  This follows the integration order in spec §3.5.
- **Estimated Execution Groups**: 10 groups for 2 parallel engineers: A1–A4 in parallel with B5–B8, then A9, then Final 10.
- **Callers & Blast Radius** (inspected on disk at `d023aca`):
  - `bootstrap.sh` (10,397 lines). Who consumes it:
    - Users run it directly or via the `curl` one-liner in `README.md:22` and `ONBOARDING.md:68,71,82`.
    - `scripts/update-sdlc.sh` resolves it as `${ROOT_DIR}/bootstrap.sh` or the default URL.
    - `tests/integration/test_bootstrap_e2e.py` (36 tests, `BOOTSTRAP_ROOT`, and `_old_release()` via `git show <sha>:bootstrap.sh`) and `tests/unit/test_bootstrap_cli.py` (7 tests) run it.
    - `tests/unit/test_bootstrap_embed_parity.py` parses it with `_HEREDOC = cat << 'SDLC_EMBED_EOF' > (\S+)`.
    - `sdlc-surface.json` lists it as a registry trigger, and `scripts/agent_surfaces.py` `TOKEN_SCAN_ALLOWLIST` covers it.
    - The packer must keep the exact `cat << 'SDLC_EMBED_EOF' > <target>` heredoc shape so `_HEREDOC` keeps parsing.
  - `scripts/bootstrap.sh`:
    - The starter self-overwrite guard at `bootstrap.sh:350,356` checks that the file exists.
    - `tests/integration/test_bootstrap_e2e.py:136-141` asserts it is byte-identical to `bootstrap.sh`; this test is replaced.
    - `docs/FEATURE-MAP.md:31-33`; `scripts/agent_surfaces.py:69`; `tests/unit/test_agent_surfaces.py:409`.
  - `scripts/verify.sh`:
    - Called by `Makefile` `verify`, `.githooks/pre-commit` (fallback), `release.yml`, and `scripts/release.sh`.
    - `tests/unit/test_sdlc_layout_resolution.py` copies it into temporary repositories, which is why the `build_bootstrap.py --check` step needs an existence guard.
    - `tests/unit/test_multi_tool_directives.py` (`UV_CACHE_DIR`, `agent_surfaces.py`) and `tests/unit/test_growth_detector.py` (codegraph) read it.
  - `.githooks/pre-commit`: verbatim embed; invoked by git; existence and executable bit checked by `tests/integration/test_hooks.py`.
  - `scripts/update-sdlc.sh`:
    - Verbatim embed, and in the current parity set.
    - Tested by `tests/unit/test_bootstrap_cli.py` (help text and exact-argv forwarding) and by `test_bootstrap_e2e.py::test_safe_update_dry_run_default_force_interactive_and_make_wrapper` (`make update-sdlc ARGS=--from=<local>`).
  - `scripts/check_agents_md.py`: verbatim embed; run by `verify.sh`, CI `docs`, `make audit`, `tests/unit/test_check_agents_md.py`, and `tests/unit/test_sdlc_layout_resolution.py`.
  - `scripts/check_boundaries.py`: verbatim embed; run by `verify.sh`, CI `docs`, `tests/unit/test_check_boundaries.py`, and `test_sdlc_layout_resolution.py`.
  - `scripts/verify_live_receipt.py`: verbatim embed; `tests/unit/test_verify_live_receipt.py` and the E2E Tier-3 tests mint receipts with it.
  - `scripts/check-control-bands.py`: starter-only (imports `src.tools.band_detector`); the bootstrapped copy is template row 68.
  - `scripts/agent_surfaces.py`: verbatim embed; run by `verify.sh`, `bootstrap.sh` (`sync`), and `tests/unit/test_agent_surfaces.py` / `test_multi_tool_directives.py`.
  - `.github/workflows/*`:
    - `README.md:3` badge (`ai-evals.yml`), `ONBOARDING.md:138` (`ai-pr-review.yml`), and `AGENTS.md:41-42` reference them.
    - `.agents/skills/pr-review/SKILL.md:16` references them, and is tokenized embed row 18.
    - The `Makefile` `release-remote` target references `release.yml`.
  - `pyproject.toml`: `tests/unit/test_packaging.py` (`>=3.14`) and `scripts/check_agents_md.py` (ruff `target-version` must equal `py314`).
  - `tests/integration/test_pr_review.py` and `tests/integration/test_hooks.py`: the only 2 tests that mutate the live repository (spec §3.3.D).
- **Zero-Decision Settled Contracts**: everything below is taken verbatim from spec §3.3:
  - 69-row embed table and the `embeds.json` schema (§3.3.A).
  - Packer algorithm, exit codes, corpus preservation rule, `refresh-corpus` union algorithm, and wrapper bytes (§3.3.B).
  - Exact `verify.sh`, `Makefile`, and `pre-commit` text (§3.3.D).
  - Full `ci.yml`, `release.yml` delta, and `sdlc-ci.yml` (§3.3.F, §3.3.G).
  - `update-sdlc.sh` constants, regexes, messages, and exit codes (§3.3.H).
  - Python 3.9 fix table, `tomllib` fallback code, interpreter check snippet, and ruff `per-file-target-version` (§3.3.I).
  - `check_boundaries.py` schema messages (§3.3.J).

---

## 2. File Change Map

*Target Scope & File Boundary (`Create | Modify | Delete`) & Zero-Decision Rule: Track A and Track B own disjoint files. Root `bootstrap.sh` is regenerated only by `python3 scripts/build_bootstrap.py build`, never hand-edited. Out of scope: `scripts/agent_guard.py` behavior and `AGENTS.md` Rule 2 wording.*

| Path | Change Type | Track | Purpose / Description |
| :--- | :--- | :--- | :--- |
| `docs/plans/2026-12-04-bootstrap-packer-and-fast-ci-plan.md` | Create | Plan | This plan |
| `sdlc-guard.json` | Modify | Docs commit | `"block_self_promotion": false` (owner instruction, board #48). Lands with the intent/spec/plan docs commit, not in the implementation groups |
| `scripts/build_bootstrap.py` | Create | A | Packer: `build`, `--check`, `refresh-corpus` (§3.3.B) |
| `scripts/bootstrap/template.sh` | Create | A | `bootstrap.sh` skeleton with 69 `# @@EMBED <id>@@` markers, the `# @@RELEASE_CORPUS_B64@@` marker, the inline guard heredoc, and the Phase 2 edits from §3.3.G and §3.3.I |
| `scripts/bootstrap/embeds.json` | Create | A | Ordered 69-entry manifest (§3.3.A.3) |
| `scripts/bootstrap/corpus.json` | Create | A | Canonical decode of the `d023aca` `RELEASE_CORPUS_B64`, plus any `refresh-corpus --until d023aca` union additions |
| `scripts/bootstrap/templates/plans-README.md` | Create | A | Template row 6 (extracted unchanged) |
| `scripts/bootstrap/templates/operational-recipes.md` | Create | A | Template row 8 (extracted unchanged) |
| `scripts/bootstrap/templates/companion-plugins.md` | Create | A | Template row 9 (extracted unchanged) |
| `scripts/bootstrap/templates/intent-README.md` | Create | A | Template row 10 (extracted unchanged) |
| `scripts/bootstrap/templates/specs-README.md` | Create | A | Template row 11 (extracted unchanged) |
| `scripts/bootstrap/templates/00-ROADMAP.md` | Create | A | Template row 12 (extracted unchanged) |
| `scripts/bootstrap/templates/FEATURE-MAP.md` | Create | A | Template row 13 (extracted unchanged) |
| `scripts/bootstrap/templates/AGENTS.md` | Create | A | Template row 31; Stage 4/5 CI references become `.github/workflows/sdlc-ci.yml` (or none with `--no-ci`) |
| `scripts/bootstrap/templates/REVIEW.md` | Create | A | Template row 34 (extracted unchanged) |
| `scripts/bootstrap/templates/surface.json` | Create | A | Template row 47 (extracted unchanged) |
| `scripts/bootstrap/templates/boundaries.json` | Create | A | Template row 48; `"allowlist": {}` |
| `scripts/bootstrap/templates/verify.sh` | Create | A | Template row 49 (extracted unchanged) |
| `scripts/bootstrap/templates/evals-README.md` | Create | A | Template row 54 (extracted unchanged) |
| `scripts/bootstrap/templates/eval-config.json` | Create | A | Template row 55 (extracted unchanged) |
| `scripts/bootstrap/templates/run_evals.py` | Create | A | Template row 56, plus `from __future__ import annotations` |
| `scripts/bootstrap/templates/live-suites.json` | Create | A | Template row 60 (extracted unchanged) |
| `scripts/bootstrap/templates/eval-manifest.json` | Create | A | Template row 63 (extracted unchanged) |
| `scripts/bootstrap/templates/Makefile` | Create | A | Template row 64 (extracted unchanged) |
| `scripts/bootstrap/templates/sdlc-ci.yml` | Create | A | Template row 65; the full YAML from §3.3.G (jobs `Docs & SDLC Gates (zero-dependency)` and `Verify Review Policies & Harness`) |
| `scripts/bootstrap/templates/gitignore.txt` | Create | A | Template row 66 (extracted unchanged) |
| `scripts/bootstrap/templates/bands.yaml` | Create | A | Template row 67 (extracted unchanged) |
| `scripts/bootstrap/templates/check-control-bands.py` | Create | A | Template row 68, plus `from __future__ import annotations` |
| `scripts/bootstrap/templates/README.md` | Create | A | Template row 69; CI wording mentions `sdlc-ci.yml` and `--no-ci` |
| `scripts/bootstrap/templates/tmp-legacy-{agent_guard.py,check_docs_chain.py,install-hooks.sh,pre-push}` | Create, then Delete (temporary) | A | Step 1.3 round-trip sources for rows 35/36/51/53; deleted in Step 1.4; never committed |
| `scripts/bootstrap/templates/tmp-legacy-{ai-evals,ai-pr-review,artifact-integrity}.yml` | Create, then Delete (temporary) | A | Step 1.3 round-trip sources for the 3 legacy workflow heredocs; deleted in Step 3.2; never committed |
| `bootstrap.sh` | Modify | A (rebuilt in Final) | Generated by `build`: line 2 generated-file header, 69 embeds, Phase 1 sync (rows 35/36/51/53), `sdlc-ci.yml` replacing 3 workflows, `--no-ci`/`--with-ci`, `with_ci`, interpreter check, 3.9 fixes |
| `scripts/bootstrap.sh` | Modify | A | Replaced by the exact 4-line `exec` wrapper (§3.3.B), mode 0755 |
| `scripts/agent_surfaces.py` | Modify | A | Rule 8: add `scripts/build_bootstrap.py` to `TOKEN_SCAN_ALLOWLIST`; new `TOKEN_SCAN_ALLOWLIST_PREFIXES = ("scripts/bootstrap/",)` |
| `tests/unit/test_agent_surfaces.py` | Modify | A | Extend `test_historical_records_are_allowlisted` with `scripts/build_bootstrap.py` and `scripts/bootstrap/template.sh` |
| `tests/unit/test_build_bootstrap.py` | Create | A | Packer tests (spec §3.3.C) |
| `tests/unit/test_bootstrap_embed_parity.py` | Modify | A | Parity set derived from `embeds.json` (35 verbatim + 11 tokenized); `--check` exits 0 |
| `tests/unit/test_bootstrap_cli.py` | Modify | A | Help lists `--no-ci`/`--with-ci`; `--no-ci --with-ci` rejected; interpreter check (fake `python3` 3.8; no `python3`) |
| `tests/integration/test_bootstrap_e2e.py` | Modify | A | Replace the byte-identical test with `test_bootstrap_is_packed_and_wrapper_forwards`; add Scenarios 1.3, 4.1, 4.2, 4.4, 4.5, 4.6, 7.1 |
| `scripts/verify.sh` | Modify | B | `--fast` argument, guarded `build_bootstrap.py --check` step, xdist commands, fallback banner (§3.3.D) |
| `Makefile` | Modify | B | `verify-fast`, `build-bootstrap`, xdist `test` (§3.3.D) |
| `pyproject.toml` | Modify | B | `pytest-xdist>=3.6.0` dev dependency; `per-file-target-version = { "scripts/**/*.py" = "py39" }` |
| `uv.lock` | Modify | B | Regenerated with `uv lock` |
| `.githooks/pre-commit` | Modify | B | `make verify-fast` when defined, else `make verify` (§3.3.D) |
| `.github/workflows/ci.yml` | Create | B | Consolidated CI (§3.3.F) |
| `.github/workflows/release.yml` | Modify | B | `SHA256SUMS` step; `bootstrap.sh SHA256SUMS` assets |
| `.github/workflows/artifact-integrity.yml` | Delete | B | Merged into `ci.yml` |
| `.github/workflows/ai-pr-review.yml` | Delete | B | Merged into `ci.yml` (`ai-review`) |
| `.github/workflows/ai-evals.yml` | Delete | B | Merged into `ci.yml` (`verify` + `nightly-evals`) |
| `scripts/update-sdlc.sh` | Modify | B | HTTPS-only, SHA-256 verification, `--tag`/`--sha256`/`--checksum-url`/`--allow-unverified`, `--no-ci`/`--with-ci` forwarding, `mktemp -d` + traps, no `exec` (§3.3.H) |
| `scripts/check_agents_md.py` | Modify | B | `tomllib` → `tomli` → `_parse_toml_subset` fallback (§3.3.I) |
| `scripts/check-control-bands.py` | Modify | B | `from __future__ import annotations` |
| `scripts/verify_live_receipt.py` | Modify | B | `dt.timezone.utc` |
| `scripts/check_boundaries.py` | Modify | B | Config schema guard (§3.3.J) |
| `tests/unit/test_workflows.py` | Create | B | Static workflow assertions (Scenarios 3.1–3.4, 5.1) |
| `tests/unit/test_update_sdlc.py` | Create | B | Fake-`curl` tests (Scenarios 5.2–5.8) |
| `tests/unit/test_py39_compat.py` | Create | B | Static 3.9 gate with exactly 3 methods (§3.3.I) |
| `tests/unit/test_verify_harness.py` | Create | B | `verify.sh` argument rejection (Scenario 2.5) and pre-commit `verify-fast`/`verify` selection with a fake `make` (Scenario 2.3) |
| `tests/unit/test_check_agents_md.py` | Modify | B | `tomllib`-absent fallback (Scenario 6.3) |
| `tests/unit/test_check_boundaries.py` | Modify | B | Scenarios 7.2 (regression guard) and 7.3 (Red) |
| `tests/integration/test_pr_review.py` | Modify | B | Write outputs to `tempfile.TemporaryDirectory()` |
| `tests/integration/test_hooks.py` | Modify | B | Run `install-hooks.sh` in a temporary git repository |
| `AGENTS.md` | Modify | Final | Essential Commands rows (`make verify-fast`, `make build-bootstrap`); Trigger Matrix pre-commit/CI wording only (§3.3.E). Rule 2 wording unchanged |
| `README.md` | Modify | Final | Badge `ci.yml` |
| `ONBOARDING.md` | Modify | Final | Line 138: `ci.yml` (`ai-review` job) |
| `.agents/skills/pr-review/SKILL.md` | Modify | Final | Layout-neutral line 16 (§3.3.E); followed by a rebuild |
| `docs/RELEASES.md` | Modify | Final | `SHA256SUMS`, threat model, `--tag`/`--sha256`, bootstrapped-repo migration note |
| `docs/FEATURE-MAP.md` | Modify | Final | §2 new make targets; §3 packer + wrapper (drop "byte-identical"); §4 `ci.yml`, verified updater, 3.9 compatibility |
| `docs/plans/00-ROADMAP.md` | Modify | Final | Phase 2 shipped row (Step 10.4), same format as the Phase 1 row |
| `docs/INDEX.md` | Modify | Final | Regenerated |

---

## 3. Micro-Stepped Execution Groups

*Parallel Execution Note: Groups 1–4 (Track A) and 5–8 (Track B) run in parallel once this plan is `status: approved`. Track B's done criteria never run `scripts/verify.sh`, `make verify`, or `test_bootstrap_sources_are_py39_compatible`, and Track B's ruff check is scoped to Track B files (reviewer residual Nit, board #44). Group 9 starts only after Track B posts done. Group 10 runs last.*

### Track A — Execution Group 1: Packer Skeleton & Round-Trip Extraction (TDD)
- [x] **Step 1.1 (Red)**: Create `tests/unit/test_build_bootstrap.py` with failing tests, each running against a temporary copy of the packer inputs:
  - `test_build_is_idempotent_and_sets_mode`
  - `test_check_detects_drift_and_never_writes`
  - `test_validation_errors_exit_2`, a subTest per Scenario 1.6 error kind (9 kinds)
  - `test_corpus_literal_preserved_when_semantically_equal`
  - `test_wrapper_bytes_and_mode`
  - `test_refresh_corpus_is_deterministic_union_only_and_refuses_shallow`, using a temporary 2-commit fixture repository with a fake `bootstrap.sh`

  Run `uv run pytest tests/unit/test_build_bootstrap.py -v` and confirm they fail with `ModuleNotFoundError` / missing file.
- [x] **Step 1.2 (Green)**: Create `scripts/build_bootstrap.py` (stdlib, Python ≥ 3.9, `from __future__ import annotations`, no `shell=True`, no bare `except: pass`) implementing §3.3.B exactly.
- [x] **Step 1.3 (Green)**: Extract `scripts/bootstrap/template.sh`, `embeds.json` (69 rows, §3.3.A.3), all 23 `scripts/bootstrap/templates/*` files (bodies copied unchanged from the current heredocs), and `corpus.json` (canonical decode of the current `RELEASE_CORPUS_B64`).
  - Temporary sources: the packer accepts only repo-relative sources, so no step ever uses an out-of-repo path. During Steps 1.3–3.2, `embeds.json` temporarily has 71 entries instead of 69. Spec §3.3.A.5 ("`templates/` holds the 23 templates and nothing else") applies from Step 3.2 onward. For the round trip, these 7 temporary files hold today's embedded bodies verbatim; none is ever committed:
    - `scripts/bootstrap/templates/tmp-legacy-agent_guard.py` (row 35), `tmp-legacy-check_docs_chain.py` (row 36), `tmp-legacy-install-hooks.sh` (row 51), and `tmp-legacy-pre-push` (row 53). Step 1.4 deletes these 4.
    - `scripts/bootstrap/templates/tmp-legacy-ai-evals.yml`, `tmp-legacy-ai-pr-review.yml`, and `tmp-legacy-artifact-integrity.yml`, each a temporary `template` entry (ids `tmp-legacy-ai-evals`, `tmp-legacy-ai-pr-review`, `tmp-legacy-artifact-integrity`). Step 3.2 deletes these 3.
  - Prove the round trip: `python3 scripts/build_bootstrap.py build` reproduces today's `bootstrap.sh` byte-for-byte except line 2. Check with `git diff --stat -- bootstrap.sh`, which must show only line 2 added.
- [x] **Step 1.4 (Green)**: Point rows 35/36/51/53 at `scripts/agent_guard.py`, `scripts/check_docs_chain.py`, `scripts/install-hooks.sh`, and `.githooks/pre-push`, then delete the 4 `tmp-legacy-*` files for those rows. Rebuild, and confirm the `bootstrap.sh` diff is exactly those 4 bodies plus line 2. Replace `scripts/bootstrap.sh` with the wrapper (via `build`).
- [x] **Step 1.5 (Refactor & Verify)**: Run `python3 scripts/build_bootstrap.py build` immediately before these checks (Track B may have edited a verbatim-embedded file since the last build). Then run `uv run pytest tests/unit/test_build_bootstrap.py -v`, `uv run ruff check scripts/build_bootstrap.py tests/unit/test_build_bootstrap.py scripts/bootstrap/templates/`, `bash -n scripts/bootstrap/template.sh`, `bash -n bootstrap.sh`, and `python3 scripts/build_bootstrap.py --check`. All must exit 0.

### Track A — Execution Group 2: Parity, Allowlist & Wrapper Tests (TDD)
- [x] **Step 2.1 (Red)**: In `tests/unit/test_bootstrap_embed_parity.py`, derive `_parity_set()` from `embeds.json` and add `test_build_bootstrap_check_passes`.
  - In `tests/unit/test_agent_surfaces.py`, add `scripts/build_bootstrap.py` and `scripts/bootstrap/template.sh` to `test_historical_records_are_allowlisted`.
  - In `tests/integration/test_bootstrap_e2e.py`, replace `test_bootstrap_copies_are_byte_identical_and_valid_bash` with `test_bootstrap_is_packed_and_wrapper_forwards` (Scenario 1.5) and add `test_phase1_hardening_is_packed` (Scenario 1.3).
  - Confirm the `agent_surfaces` test fails.
- [x] **Step 2.2 (Green)**: Add `"scripts/build_bootstrap.py"` and `TOKEN_SCAN_ALLOWLIST_PREFIXES = ("scripts/bootstrap/",)` to `scripts/agent_surfaces.py`, applied in the Rule 8 scan. Rebuild, because `agent_surfaces.py` is verbatim row 39.
- [x] **Step 2.3 (Verify)**: Run `python3 scripts/build_bootstrap.py build` immediately before. Then run `uv run pytest tests/unit/test_bootstrap_embed_parity.py tests/unit/test_agent_surfaces.py tests/unit/test_multi_tool_directives.py -v` and `uv run pytest tests/integration/test_bootstrap_e2e.py -k "packed or phase1" -v`. Both must exit 0.

### Track A — Execution Group 3: Bootstrapped CI, `--no-ci` / `--with-ci` & Updater Migration (TDD)
- [x] **Step 3.1 (Red)**: Add failing tests:
  - `tests/unit/test_bootstrap_cli.py`: help contains `--no-ci` and `--with-ci`; `--no-ci --with-ci` exits 1 with the message and an uncreated target (Scenario 4.3).
  - `tests/integration/test_bootstrap_e2e.py`:
    - `test_default_scaffold_emits_only_sdlc_ci` (Scenario 4.1, including both job names and `with_ci: true`).
    - `test_no_ci_persists_across_update_and_with_ci_restores` (Scenario 4.2).
    - `test_update_retires_pristine_legacy_workflows`, from releases `9766f28` and `10e955f`, including the `ai-evals.yml` retired-check detail (Scenario 4.4).
    - `test_update_keeps_customized_legacy_workflow_until_force` (Scenario 4.5).
    - `test_update_no_ci_prunes_only_pristine_sdlc_ci` (Scenario 4.6).

  Confirm they fail.
- [x] **Step 3.2 (Green)**: Write `scripts/bootstrap/templates/sdlc-ci.yml` from §3.3.G and replace the 3 workflow embeds with row 65 inside `if [ "$WITH_CI" = true ]`. Update `apply_layout_tokens` targets. Apply §3.3.G items 1–6 in `template.sh`:
  - Flags, conflict check, and usage.
  - `PY_INSPECT` `WITH_CI`.
  - `SDLC_WITH_CI` env for `write_manifest_file`/`run_safe_update`, and `with_ci` in the manifest.
  - Banner and equivalent command.
  - `LEGACY_WORKFLOWS` Phase A steps 8 and 9, and the Phase C tuple adding `sdlc-ci.yml`.

  Update the `templates/AGENTS.md` and `templates/README.md` CI wording. Delete the 3 `tmp-legacy-*.yml` workflow templates and their temporary `embeds.json` entries, so `embeds.json` has exactly 69 entries and `templates/` exactly 23 files. Rebuild.
- [x] **Step 3.3 (Verify)**: Run `python3 scripts/build_bootstrap.py refresh-corpus --until d023aca`, then `build` (immediately before the checks below), then `--check`. Keep any union additions to `corpus.json` in the working tree; no intermediate commit. Run serially, because pytest-xdist arrives only with Track B's Step 5.2: `uv run pytest tests/unit/test_bootstrap_cli.py tests/unit/test_bootstrap_embed_parity.py -v` and `uv run pytest tests/integration/test_bootstrap_e2e.py -k "packed or phase1 or sdlc_ci or no_ci or legacy_workflow or default_python_scaffold" -v` (Track A-scoped). All must exit 0. If a failure traces to one of the 5 Track B verbatim-embedded files mid-edit, record it and re-check in Group 9, which runs the full E2E and parity suites and is the authoritative gate.

### Track A — Execution Group 4: Bootstrapper Python ≥ 3.9 & Boundaries Template (TDD)
- [x] **Step 4.1 (Red)**: Add failing tests:
  - `tests/unit/test_bootstrap_cli.py`: `test_refuses_python_older_than_3_9` (a fake `python3` exits 1 on the version probe and prints `3.8.18`) and `test_refuses_missing_python3` (restricted `PATH`) (Scenario 6.2). Both expect exit 1, the exact message, and an uncreated target. `--help` still exits 0.
  - `tests/integration/test_bootstrap_e2e.py`: assert `.sdlc/boundaries.json == {"rules": [], "allowlist": {}}` in the default scaffold test (Scenario 7.1).

  Confirm they fail.
- [x] **Step 4.2 (Green)**: In `template.sh`:
  - Insert the interpreter check after `parse_plugins "$INSTALL_PLUGINS_ARG"` (§3.3.I).
  - Use `dt.timezone.utc` in `PY_MANIFEST` and `PY_UPDATE` (2 sites).
  - Add `from __future__ import annotations` as the first statement of `PY_CORPUS_MOD` and `PY_UPDATE`.

  Add the future import to `templates/check-control-bands.py` and `templates/run_evals.py`, and set `templates/boundaries.json` to `"allowlist": {}`. Rebuild.
- [x] **Step 4.3 (Verify)**: Run `python3 scripts/build_bootstrap.py build` immediately before. Then run `uv run pytest tests/unit/test_bootstrap_cli.py -v`, `uv run pytest tests/integration/test_bootstrap_e2e.py -k "default_python_scaffold" -v` (serial), `uv run ruff check scripts/bootstrap/templates/ scripts/build_bootstrap.py`, `bash -n scripts/bootstrap/template.sh`, and `python3 scripts/build_bootstrap.py --check`. All must exit 0.

### Track B — Execution Group 5: Fast Verification, xdist & Test Isolation (TDD)
- [x] **Step 5.1 (Red)**: Add failing tests:
  - `tests/integration/test_pr_review.py`: rewrite both output tests to use `tempfile.TemporaryDirectory()`, and assert `git status --porcelain -- docs/reviews` is unchanged.
  - `tests/integration/test_hooks.py`: rewrite `test_install_hooks_script_runs_cleanly` to use a temporary git repository and assert `core.hooksPath == .githooks` there.
  - New `tests/unit/test_verify_harness.py::test_verify_rejects_unknown_arguments` (exit 2 + usage) and `test_pre_commit_prefers_verify_fast_when_defined`. The latter runs `.githooks/pre-commit` in a temporary git repository on a feature branch, with a fake `make` that logs its targets, once with a Makefile defining `verify-fast` and once without (Scenario 2.3).

  Confirm the new verify and pre-commit tests fail.
- [x] **Step 5.2 (Green)**:
  - Apply §3.3.D to `scripts/verify.sh`: argument parsing, the guarded `--check` step, xdist commands, fallback commands, and banners.
  - Update the `Makefile` (`verify-fast`, `build-bootstrap`, xdist `test`) and `.githooks/pre-commit` (exact §3.3.D block).
  - Add `pytest-xdist>=3.6.0` to `pyproject.toml` and run `uv lock`.
- [x] **Step 5.3 (Verify)**: Run `bash -n scripts/verify.sh .githooks/pre-commit`, `uv run pytest tests/integration/test_pr_review.py tests/integration/test_hooks.py tests/unit/test_verify_harness.py tests/unit/test_sdlc_layout_resolution.py tests/unit/test_multi_tool_directives.py tests/unit/test_growth_detector.py -n auto --dist load -v`, and `uv run ruff check tests/integration/test_pr_review.py tests/integration/test_hooks.py tests/unit/test_verify_harness.py`. All must exit 0.

### Track B — Execution Group 6: Repository CI Consolidation & Release Checksums (TDD)
- [x] **Step 6.1 (Red)**: Create `tests/unit/test_workflows.py` (PyYAML; `on` read as `data.get("on", data.get(True))`) asserting:
  - The workflow set is exactly `{ci.yml, release.yml}`.
  - The 5 job names and `if:` conditions.
  - The concurrency expression includes `github.event_name`.
  - Top-level `contents: read`, and `pull-requests: write` only on `ai-review`.
  - The `uses:` allowlist (`actions/checkout@v7`, `actions/setup-python@v7`, `astral-sh/setup-uv@v7`, `actions/github-script@v9`).
  - Exactly one `make verify` step, in `verify`.
  - The `compat-py39` Python `3.9` and its command list.
  - `release.yml` has the `Generate SHA256SUMS` step and `bootstrap.sh SHA256SUMS` in both `gh release create` calls.

  Confirm it fails.
- [x] **Step 6.2 (Green)**: Create `.github/workflows/ci.yml` exactly as in §3.3.F, copying today's `ai-pr-review.yml` lines 37–121 verbatim into `ai-review`. Delete the 3 legacy workflows. Edit `release.yml` per §3.3.F.
- [x] **Step 6.3 (Verify)**: Run `uv run pytest tests/unit/test_workflows.py -v` and `uv run ruff check tests/unit/test_workflows.py`. Both must exit 0.

### Track B — Execution Group 7: Verified Updater (TDD)
- [x] **Step 7.1 (Red)**: Create `tests/unit/test_update_sdlc.py`. A fake `curl` placed first on `PATH` logs its argv to a file and copies fixtures by URL suffix (`*/SHA256SUMS` or `*/bootstrap.sh`), honoring `-o`. Tests:
  - `test_rejects_non_https_sources` (`http://`, `file://`, `ftp://`, for both `--from` and `SDLC_BOOTSTRAP_URL`; curl never called).
  - `test_verified_download_runs_bootstrap` (argv includes `--proto =https --proto-redir =https --tlsv1.2 -fsSL`; sibling `SHA256SUMS` URL).
  - `test_mismatch_missing_entry_duplicate_entry_or_missing_file_fail_closed`.
  - `test_sha256_pin_and_malformed_pin`.
  - `test_allow_unverified_warns`.
  - `test_tag_resolution_and_validation` (also `--tag` with `--from`).
  - `test_checksum_url_validation`.
  - `test_temp_dir_removed_on_success_failure_and_sigterm` (exit 0/3/143; the stub runs `kill -TERM "$PPID"; sleep 1`; TMPDIR empty).
  - `test_local_source_forwards_no_ci_and_with_eval_integrity`.

  Confirm they fail.
- [x] **Step 7.2 (Green)**: Rewrite `scripts/update-sdlc.sh` per §3.3.H (Bash 3.2, `set -euo pipefail`, no `exec`, the empty-array branch kept).
- [x] **Step 7.3 (Verify)**: Run `bash -n scripts/update-sdlc.sh`, `uv run pytest tests/unit/test_update_sdlc.py tests/unit/test_bootstrap_cli.py -v`, and `uv run ruff check tests/unit/test_update_sdlc.py`. All must exit 0. `test_bootstrap_cli.py` must stay green without edits from Track B.

### Track B — Execution Group 8: Standalone Scripts on Python ≥ 3.9 & Boundaries Schema (TDD)
- [x] **Step 8.1 (Red)**: Add failing tests:
  - `tests/unit/test_py39_compat.py` with exactly `test_shipped_scripts_are_py39_compatible`, `test_bootstrap_sources_are_py39_compatible`, and `test_rules_detect_negative_fixtures`. The first fails on `check-control-bands.py`, `check_agents_md.py`, and `verify_live_receipt.py`.
  - `tests/unit/test_check_agents_md.py::test_pins_checked_without_tomllib`: a subprocess with `sys.modules["tomllib"] = None; sys.modules["tomli"] = None` runs the script via `runpy` against a pyproject containing comments, arrays, and `[[tool.uv.index]]`. It must produce the same pass and mismatch outcomes (Scenario 6.3).
  - `tests/unit/test_check_boundaries.py`: `test_empty_list_allowlist_is_tolerated` (regression guard, green already) and `test_malformed_configs_exit_1_with_schema_message`. The latter has subTests for `["x"]`, `{"a.py": 1}`, `{"a.py": {"src.cli": -1}}`, `{"a.py": {"src.cli": true}}`, `"rules": {}`, invalid JSON, and a top-level list, each asserting exit 1, a single `check-boundaries: invalid` line, and no `Traceback`.

  Confirm the Red tests fail.
- [x] **Step 8.2 (Green, one step)**: In a single step, apply the `pyproject.toml` `per-file-target-version = { "scripts/**/*.py" = "py39" }` edit and the `scripts/check_agents_md.py` `tomllib` fallback + `_parse_toml_subset`, so ruff I001 never goes red (§3.3.I). Then fix `scripts/check-control-bands.py` (future import) and `scripts/verify_live_receipt.py` (`dt.timezone.utc`), and apply the §3.3.J schema guard in `scripts/check_boundaries.py`.
- [x] **Step 8.3 (Verify)**: Run `uv run pytest tests/unit/test_py39_compat.py -k "not bootstrap_sources" tests/unit/test_check_agents_md.py tests/unit/test_check_boundaries.py tests/unit/test_verify_live_receipt.py tests/unit/test_packaging.py -v`. Then run `uv run ruff check scripts/check_agents_md.py scripts/check-control-bands.py scripts/verify_live_receipt.py scripts/check_boundaries.py tests/unit/test_py39_compat.py tests/unit/test_check_agents_md.py tests/unit/test_check_boundaries.py`. Then run `/usr/bin/python3 scripts/check_agents_md.py` and `/usr/bin/python3 scripts/check-control-bands.py --help`, where available locally (macOS system 3.9). All must exit 0. Track B then posts done.

### Track A — Execution Group 9: Pack-and-Prove (after Track B posts done)
- [x] **Step 9.1**: Run `python3 scripts/build_bootstrap.py build`, which picks up the 5 Track B verbatim embeds (`scripts/update-sdlc.sh`, `.githooks/pre-commit`, `scripts/check_agents_md.py`, `scripts/check_boundaries.py`, `scripts/verify_live_receipt.py`). Then run `python3 scripts/build_bootstrap.py --check`.
- [x] **Step 9.2 (Verify)**: Run `uv run pytest tests/unit/test_build_bootstrap.py tests/unit/test_bootstrap_embed_parity.py tests/unit/test_bootstrap_cli.py tests/unit/test_agent_surfaces.py tests/unit/test_py39_compat.py tests/integration/test_bootstrap_e2e.py -n auto --dist load -v`, which includes `test_bootstrap_sources_are_py39_compatible`, and `uv run ruff check .`. Both must exit 0.

### Final Group — Execution Group 10: Docs, Full Verification, Stage 5 Review & Ship Stamp
- [x] **Step 10.1**: Apply the §3.3.E docs edits to `AGENTS.md` (commands table and Trigger Matrix wording only; no "Python <major>.<minor>" literal other than 3.14), `README.md`, `ONBOARDING.md`, `.agents/skills/pr-review/SKILL.md`, and `docs/RELEASES.md`. Update `docs/FEATURE-MAP.md` §2–§4. In §4, the "Dual-Harness PreToolUse Guard" bullet gains this clause: "this repository sets `block_self_promotion: false` in `sdlc-guard.json`, so agents may promote `draft` artifacts on explicit human instruction; the guard default stays `true`".
- [x] **Step 10.2**: Rebuild (`python3 scripts/build_bootstrap.py build` then `--check`), because `pr-review/SKILL.md` is tokenized row 18. Regenerate `docs/INDEX.md`.
- [x] **Step 10.3**: Record `git status --porcelain > /tmp/p2-status-before.txt`. Run the full gates, then record `git status --porcelain > /tmp/p2-status-after.txt` and `diff /tmp/p2-status-before.txt /tmp/p2-status-after.txt` (must be empty; proof for Scenario 2.4). Full gates: `make verify`, `make eval`, `make verify-fast`, `python3 scripts/check_docs_chain.py --require-plan-for-code --base main`, `python3 scripts/check_feature_map.py`, and `python3 scripts/agent_surfaces.py check`. All must exit 0. Record `/usr/bin/time -p make verify-fast` (< 15 s target) and `/usr/bin/time -p make verify` (vs the 154.5 s baseline).
- [x] **Step 10.4** (local part done: verifier audit #73 pass, commit `748d0d2`, ship stamp; PR open/merge and release cut follow after the Phase 1 PR merges): Run Stage 5 `pr-review`: `make review-pr`, an `adversarial-review` diff pass, and a fresh `verifier`. Resolve findings. Commit with explicit `git add -- <paths>`, tick all boxes, stamp `status: shipped` + `shipped: <sha>` on `feat/bootstrap-packer-and-fast-ci`, add the Phase 2 shipped row to `docs/plans/00-ROADMAP.md` (same format as the Phase 1 row), refresh `docs/INDEX.md` and the FEATURE-MAP stamp, and confirm `make verify && make eval` exit 0. Open the PR only after the Phase 1 PR merges (spec §3.3.K.3); merge with `gh pr merge --merge`. After merge, the maintainer cuts a release so `releases/latest` hosts `bootstrap.sh` + `SHA256SUMS`.

*After the final checkbox, set the front matter to `status: shipped` and add `shipped: <sha>` (the implementation commit) on the feature branch before merging.*

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| Round-trip extraction silently changes a heredoc body (whitespace, trailing newline, indentation) | High | Step 1.3 proves byte-identity with today's `bootstrap.sh` (only line 2 differs) before any content change; Step 1.4 limits the next diff to the 4 declared bodies |
| Track B edits a verbatim-embedded file after Track A's last build | High | Group 9 starts only after Track B posts done; Group 10 rebuilds and runs `--check`; `verify.sh`, the CI `docs` job, and pre-commit all fail on drift |
| Pristine legacy workflow from a past release is missing from the corpus, so E2E Scenario 4.4 sees `MANUAL MIGRATION` | Medium | Step 3.3 runs `refresh-corpus --until d023aca` (union-only) before E2E |
| xdist exposes hidden shared state | Medium | Group 5 fixes the only 2 repository-mutating tests; `--dist load` is fixed; Step 10.3 runs `git status --porcelain` before and after the suite |
| `ruff check` I001 regression from `per-file-target-version` | Low | Step 8.2 lands both edits as one step |
| `compat-py39` job cannot obtain Python 3.9 on `ubuntu-latest` | Medium | Switch only that job to `runs-on: ubuntu-22.04` (spec §5 risk row) |
| Plan-gap window (spec §3.3.K.2): Phase 1's branch-shipped plan authorizes code before this plan is approved | High | This draft plan is committed together with spec approval; `status: draft` blocks code edits until a human approves it |
| Agent status promotion is now allowed on human instruction (`sdlc-guard.json` `"block_self_promotion": false`, owner instruction, board #48), with no in-file approval audit trail | Medium | Deferred to Phase 3 (`skills-agents-and-taxonomy-v2`): reword `AGENTS.md` Rule 2, write an `approved_by:` + date stamp on promotion, and decide whether to flip the `DEFAULT_CONFIG` default in `scripts/agent_guard.py`. Phase 2 does not touch `AGENTS.md` Rule 2 or the guard |
| Downstream required checks reference the retired `Run AI Instruction Evals` | Medium | `[REMOVE]` detail plus a `docs/RELEASES.md` migration note; the other job names are preserved |
| `releases/latest` has no assets right after merge | Medium | Step 10.4 requires cutting a release after merge; error messages point to `--tag`, `--from`, `--sha256`, and `--allow-unverified` |

---

## 5. Proof of Correctness & Harness

- [x] **Full Verification**: `make verify` exits 0 (test count ≥ 277 baseline plus new tests, all parallel under `-n auto --dist load`).
- [x] **Fast Verification**: `make verify-fast` exits 0 in < 15 s wall-clock on ≥ 4 cores (`/usr/bin/time -p` recorded).
- [x] **AI Evals**: `make eval` exits 0.
- [x] **Packer In Sync**: `python3 scripts/build_bootstrap.py --check` exits 0, and `bash -n bootstrap.sh scripts/bootstrap.sh` exits 0.
- [x] **Traceability**: `python3 scripts/check_docs_chain.py --require-plan-for-code --base main`, `python3 scripts/generate_docs_index.py --check`, `python3 scripts/check_feature_map.py`, and `python3 scripts/agent_surfaces.py check` exit 0.
- [x] **Track A Tests**: `tests/unit/test_build_bootstrap.py`, `test_bootstrap_embed_parity.py`, `test_bootstrap_cli.py`, `test_agent_surfaces.py`, and `tests/integration/test_bootstrap_e2e.py` pass.
- [x] **Track B Tests**: `tests/unit/test_workflows.py`, `test_update_sdlc.py`, `test_py39_compat.py`, `test_verify_harness.py`, `test_check_agents_md.py`, `test_check_boundaries.py`, and `tests/integration/test_pr_review.py` / `test_hooks.py` pass.
- [x] **Python 3.9 Runtime**: local `/usr/bin/python3` 3.9.6 replay of the `compat-py39` job green (#73); CI confirmation pending on PR.
- [x] **Zero Anti-Shortcuts**: no `TODO`, `FIXME`, skipped or weakened tests, or placeholder implementations.

---

## 6. Decisions & Notes

- Marker format changed from a comment to a `:` no-op (`: SDLC_EMBED <id>`) so template.sh passes `bash -n` (spec §3.3.A.1), approved by coordinator, #65
- `AGENTS.md` "Enforcement without an agent-side guard" paragraph also updated (`make verify` → `make verify-fast` for the pre-commit hook) to match `.githooks/pre-commit`, beyond the commands-table/Trigger-Matrix scope of Step 10.1; accepted in review #73/#74
