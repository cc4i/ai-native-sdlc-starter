---
slug: installable-review-engine
kind: plan
status: shipped
approved_by: Maintainer
approved_on: 2026-12-05
shipped: baabd3a
date: 2026-12-05
owner: architect
parent: docs/specs/2026-12-05-installable-review-engine-design.md
---

# Plan: Installable Review Engine & Hardened Release/CI Pipeline

**Linked Spec**: [`2026-12-05-installable-review-engine-design.md`](../specs/2026-12-05-installable-review-engine-design.md)  
**Author**: Architect Agent (`p5-architect`)  
**Date**: 2026-12-05  
**Approval**: Approved by Maintainer on 2026-12-05 (explicit chat instruction)

---

## 1. Scope & Strategy

- **Objective**: Implement all five Phase 5 pillars per the approved spec (`2026-12-05-installable-review-engine-design.md`):
  - **a**: Relocate `src/{agent,models,tools,cli.py}` cleanly into `src/ai_sdlc/` (`hatchling` backend, `ai-sdlc = "ai_sdlc.cli:main"`, `mypy_path = ["src", "."]`, `uv.lock`, zero `src/` shims), migrate all repo callers, configs, scripts, evals, and tests so `Track 0` exits green on `make verify && make eval`.
  - **b**: Unify version SSOT to `"1.1.0"` across `pyproject.toml`, `ai_sdlc.__version__`, `scripts/bootstrap/template.sh` (`SDLC_VERSION`), and `bootstrap.sh` (retaining manifest JSON key `"bootstrap_version"`), harden `scripts/release.sh` (two-mode `--sync-version` prep + strict tag-cut without `git commit`, flag-order independence, untracked tree clean check, strictly read-only `--dry-run`, `--skip-verify`, `uv build`, flat basename `dist/SHA256SUMS`, `mktemp -d` + `trap` cleanup), and align `.github/workflows/release.yml` and `docs/RELEASES.md`.
  - **c**: Add `DiffParser.added_lines` (`+`-only lines distinct from `+`/`' '` `file_hunks`) + deleted/binary file tracking, scope `review-pr` diff scanning to added hunk lines across changed non-binary/non-deleted code/config/script/workflow files (excluding `tests/` and `docs/` by default in diff mode, preserving full-file `--files` scans), expand `SecretScannerTool` (`SEC-005..010` case-exact where significant + `SEC-011` gated high-entropy + targeted `_redact_line` masking), and expand `AstSecurityCheckerTool` (`AST-005..008`, preserving `AST-000..004`, `[lineno, end_lineno]` hunk intersection, and quote-aware multi-line `# nosec`).
  - **d**: Break circular imports via `src/ai_sdlc/agent/base_reviewer.py`, make `GeminiReviewer(BaseSemanticReviewer)`, update default models (`gemini-3.8-flash`, `claude-sonnet-5`, `gpt-5`), add optional stdlib `OllamaReviewer` (`qwen2.5-coder:7b`) as 4th fallback in `auto` (`ANTHROPIC -> OPENAI -> GEMINI -> OLLAMA` only when `OLLAMA_HOST`/`OLLAMA_MODEL` set), implement `24_000`-char hunk-safe diff chunking + deduplication + global 5-Nit cap + `Verdict.BLOCKED`, restrict retry backoff strictly to retryable transport/HTTP `429`/`5xx` via mockable `_sleep`, and add `--fail-on-semantic-error` (`exit 2`).
  - **e**: Add diff-wide `SpecComplianceTool.scan_diff(...)` (once per PR) and `discover_branch_spec(...)` (`--spec auto`, skipping `docs/plans/00-ROADMAP.md` and `parent: none`) in `src/ai_sdlc/tools/spec_matcher.py`, preserve `GitHubReviewPublisher` `"event": "COMMENT"` / `# PR Review Audit Report` / `### 🚨 Blocker:` / `### ⚠️ Important:` / `### 💡 Nit:` format with `<!-- ai-sdlc-review -->` prepended, implement `dismiss_stale_reviews` (`>100` pagination, REST `dismissals`, GraphQL `minimizeComment(OUTDATED)` + `PUT` error fallback, graceful HTTP `403` handling), and consolidate `.github/workflows/ci.yml` `ai-review` (removing duplicate `actions/github-script@v9` review publisher step, passing `--provider auto --spec auto --commit-id "${{ github.event.pull_request.head.sha }}" --publish`).
- **Residual Nit Resolutions Folded In (`#162`)**:
  1. Standalone eval invocations use `python3 evals/run_evals.py` or `python3 evals/run_evals.py --skip-integrity` (there is no `--suite` CLI flag in `evals/run_evals.py`).
  2. `GitHubReviewPublisher` preserves existing `"event": "COMMENT"`, `# PR Review Audit Report`, `### 🚨 Blocker:`, `### ⚠️ Important:`, and `### 💡 Nit:` formatting verbatim with `<!-- ai-sdlc-review -->` prepended on line 1.
- **Strategy & Execution Sequence**: Sequential `Track 0` (complete green mechanical cutover) -> `Pre-Flight` (`enable_stop_gate: false`) -> Parallel file-disjoint `Tracks 1–4` (`scoped` verification only) -> Sequential `Track 5` (CLI, publisher, E2E, `docs/FEATURE-MAP.md` update keeping `326761d` stamp, Stop-gate restoration `0` net diff, `uv build`, full `make verify && make eval && make doctor`, impl commit, then post-commit `refresh-corpus` + `build` + corpus commit `<impl_sha>`) -> `Stage 5 Ship`.
- **Callers & Blast Radius** (CodeGraph absent — audited via `git grep` on `b3568f6`):
  - `src/{agent,models,tools,cli.py}`: imported across `evals/run_evals.py`, `scripts/check-control-bands.py`, `Makefile`, `.github/workflows/ci.yml`, `pyproject.toml`, `boundaries.json`, `sdlc-surface.json`, `mypy-baseline.json`, `.agents/skills/pr-review/SKILL.md`, `AGENTS.md`, `ONBOARDING.md`, `SECURITY.md`, `README.md`, `evals/README.md`, `docs/FEATURE-MAP.md`, `docs/architecture/SCALING_AND_CODEGRAPH.md`, and 13 unit/integration test files. Note `scripts/bootstrap/templates/operational-recipes.md` and `docs/references/operational-recipes.md` contain illustrative user-app `from src.config import Settings` examples that MUST NOT be altered.
  - `scripts/check_boundaries.py`: resolves package-relative imports inside `src/ai_sdlc/tools/` to `src.ai_sdlc.<layer>`, requiring both `ai_sdlc.<layer>` and `src.ai_sdlc.<layer>` in `boundaries.json`.
  - `mypy`: `uv run mypy src scripts` crawls upward from `src/ai_sdlc/` to `.` unless `mypy_path = ["src", "."]` is configured in `pyproject.toml`. Also `mypy-baseline.json` maps the `7` `src/agent/` errors to `src/ai_sdlc/agent/` in Track 0 (green ratchet) before Track 5 deletes them once Track 2 fixes inheritance.
  - `scripts/update-sdlc.sh`: requires `SHA256SUMS` asset to contain `^[0-9A-Fa-f]{64}[[:space:]]+\*?bootstrap\.sh$` (hashed from repo root with zero `../` prefix).
  - `tests/integration/test_bootstrap_e2e.py:456`: asserts JSON `"bootstrap_version"` inside `.sdlc/manifest.json` against `pyproject.toml` version (`"1.1.0"`).
  - `sdlc-guard.json`: keeps `"enable_stop_gate": true` in Track 0 and Track 5; only transiently toggles to `false` during Parallel Tracks 1–4 when Tracks 3–4 edit packed bootstrap assets (`template.sh`, `pr-review/SKILL.md`).

---

## 2. File Change Map

*Target Scope & File Boundary (`Create | Modify | Delete | Move`) & Zero-Decision Rule: Every path within parallel Tracks 1–4 belongs strictly to a single track. Track 0 completes all mechanical path/import updates cleanly before Parallel Tracks 1–4 start, and Track 5 completes integration after Parallel Tracks 1–4 land.*

| Path | Change Type | Track | Purpose / Description |
| :--- | :--- | :--- | :--- |
| `pyproject.toml` | Modify | 0 | Add `[build-system]` (`hatchling>=1.25.0`), `[tool.hatch.build.targets.wheel]` (`packages = ["src/ai_sdlc"]`), `ai-sdlc = "ai_sdlc.cli:main"`, `[tool.mypy] mypy_path = ["src", "."]` |
| `uv.lock` | Modify | 0 | Regenerate via `uv lock && uv sync` with `hatchling` and editable `ai-native-sdlc` (`ai-sdlc` binary in `.venv`) |
| `src/__init__.py` | Delete | 0 | Remove flat top-level package initializer under `src/` |
| `src/ai_sdlc/__init__.py` | Create | 0 | Define `__version__ = "1.1.0"` and `__all__ = ["__version__"]` |
| `src/ai_sdlc/cli.py` | Move / Modify | 0 / 5 | Track 0: `git mv src/cli.py src/ai_sdlc/cli.py` + `ai_sdlc.*` imports; Track 5: diff hunk filtering (excl `tests/`, `docs/`), `--spec auto`, `--fail-on-semantic-error` (`exit 2`), `--commit-id`, `--publish` + stale review dismissal |
| `src/ai_sdlc/models/__init__.py` | Move | 0 | `git mv src/models/__init__.py src/ai_sdlc/models/__init__.py` + `ai_sdlc.models.*` import rewrite |
| `src/ai_sdlc/models/review.py` | Move | 0 | `git mv src/models/review.py src/ai_sdlc/models/review.py` |
| `src/ai_sdlc/tools/__init__.py` | Move | 0 | `git mv src/tools/__init__.py src/ai_sdlc/tools/__init__.py` + `ai_sdlc.tools.*` import rewrite |
| `src/ai_sdlc/tools/band_detector.py` | Move | 0 | `git mv src/tools/band_detector.py src/ai_sdlc/tools/band_detector.py` (no behavior changes) |
| `src/ai_sdlc/tools/diff_parser.py` | Move / Modify | 0 / 1 | Track 0: `git mv` + `ai_sdlc.*` imports; Track 1: add `added_lines`, `get_added_lines`, `deleted_files`, `binary_files`, `changed_files` separate from `file_hunks` |
| `src/ai_sdlc/tools/secret_scanner.py` | Move / Modify | 0 / 1 | Track 0: `git mv` + `ai_sdlc.*` imports; Track 1: `added_lines` filter, per-pattern case flags, `SEC-005..010` + gated `SEC-011`, targeted `_redact_line` |
| `src/ai_sdlc/tools/ast_checker.py` | Move / Modify | 0 / 1 | Track 0: `git mv` + `ai_sdlc.*` imports; Track 1: preserve `AST-000..004`, add `AST-005..008`, `[lineno, end_lineno]` hunk intersection, quote-aware `# nosec` span check |
| `src/ai_sdlc/tools/spec_matcher.py` | Move / Modify | 0 / 1 | Track 0: `git mv` + `ai_sdlc.*` imports; Track 1: add `scan_diff(...)` and `discover_branch_spec(...)` (skipping `00-ROADMAP.md` & `parent: none`) |
| `src/ai_sdlc/tools/github_publisher.py` | Move / Modify | 0 / 5 | Track 0: `git mv` + `ai_sdlc.*` imports; Track 5: keep `"event": "COMMENT"` / `# PR Review Audit Report` / severity headers + `<!-- ai-sdlc-review -->`, add paginated `dismiss_stale_reviews` (REST + GraphQL `OUTDATED` + `PUT` fallback, `403` safe) |
| `src/ai_sdlc/agent/__init__.py` | Move | 0 | `git mv src/agent/__init__.py src/ai_sdlc/agent/__init__.py` + `ai_sdlc.agent.*` import rewrite |
| `src/ai_sdlc/agent/review_agent.py` | Move / Modify | 0 / 1 | Track 0: `git mv` + `ai_sdlc.*` imports; Track 1: add `review_diff(...)` with hunk scoping and single `SpecComplianceTool.scan_diff` call only (zero imports from `base_reviewer.py`) |
| `src/ai_sdlc/agent/base_reviewer.py` | Create | 2 | Cycle-free `BaseSemanticReviewer` keeping `review_diff(self, diff_text, review_policy="", spec_content="", max_chunk_chars=24_000) -> Optional[ReviewReport]` as the single chunked entrypoint (`last_error: Optional[str]`, no separate `review_diff_chunked`), `SemanticReviewError`, `SEMANTIC_REVIEW_SYSTEM_PROMPT`, `_extract_json_block`, `_parse_findings_report`, `_redact_error`, `chunk_diff`, `dedupe_findings`, retryable-only `_sleep` backoff |
| `src/ai_sdlc/agent/gemini_reviewer.py` | Move / Modify | 0 / 2 | Track 0: `git mv` + `ai_sdlc.*` imports; Track 2: subclass `BaseSemanticReviewer`, `DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"`, alias `GEMINI_REVIEW_SYSTEM_PROMPT` |
| `src/ai_sdlc/agent/semantic_reviewer.py` | Move / Modify | 0 / 2 | Track 0: `git mv` + `ai_sdlc.*` imports; Track 2: re-export base symbols, `claude-sonnet-5`, `gpt-5`, add `OllamaReviewer`, keep `ANTHROPIC -> OPENAI -> GEMINI` + 4th `OLLAMA` in `get_semantic_reviewer("auto")` |
| `boundaries.json` | Modify | 0 | Update `source_roots` (`src/ai_sdlc/...`) and `forbidden_prefixes` (both `ai_sdlc.<layer>` and `src.ai_sdlc.<layer>`) |
| `sdlc-surface.json` | Modify | 0 | Update tracked paths to `src/ai_sdlc/cli.py`, `src/ai_sdlc/tools/`, `src/ai_sdlc/agent/` |
| `mypy-baseline.json` | Modify | 0 / 5 | Track 0: remap `src/agent/` keys to `src/ai_sdlc/agent/` so ratchet holds; Track 5: drop the 7 resolved `src/ai_sdlc/agent/` error entries |
| `Makefile` | Modify | 0 | Update `review-pr` target to `@PYTHONPATH="$${PYTHONPATH:+$${PYTHONPATH}:}src" python3 -m ai_sdlc.cli review-pr --base origin/main` (matching `Makefile:57, 93, 96`; `$(PYTHON)` is not defined) |
| `evals/run_evals.py` | Modify | 0 | Prepend `REPO_ROOT / "src"` to `sys.path` if needed; import from `ai_sdlc.agent.review_agent` |
| `scripts/check-control-bands.py` | Modify | 0 | Prepend `REPO_ROOT / "src"` to `sys.path` if needed; import from `ai_sdlc.tools.band_detector` |
| `AGENTS.md` | Modify | 0 | Update `make review-pr` cell in Essential Commands (`ai-sdlc review-pr --spec <spec>` / `python3 -m ai_sdlc.cli`) |
| `docs/FEATURE-MAP.md` | Modify | 0 / 5 / Ship | Track 0: mechanical `src/` -> `src/ai_sdlc/` paths; Track 5: add Phase 5 feature summary (keep `326761d` stamp); Stage 5 Ship: update `Verified against` stamp |
| `tests/unit/test_packaging.py` | Modify | 0 / 5 | Track 0: assert `ai-sdlc == "ai_sdlc.cli:main"` and `ai_sdlc.__version__ == pyproject["project"]["version"]` + `(char)` tests; Track 5: add `uv build` wheel/sdist + isolated venv CLI `--version` build check |
| `tests/unit/test_sdlc_layout_resolution.py` | Modify | 0 | Update `:143` copy source to `REPO_ROOT / "src" / "ai_sdlc" / "tools" / "band_detector.py"` (keep temp `repo / "src"` fixture intact) + `(char)` |
| `tests/unit/test_severity_taxonomy.py` | Modify | 0 | Update hardcoded path `"src/cli.py"` -> `"src/ai_sdlc/cli.py"` + `(char)` |
| `tests/unit/test_band_detector.py` | Modify | 0 | Mechanical `ai_sdlc.tools.band_detector` import cutover + `(char)` |
| `tests/unit/test_sdlc_doctor.py` | Modify | 0 | Mechanical `ai_sdlc.tools.*` import cutover + `(char)` |
| `tests/unit/test_diff_parser.py` | Modify | 0 / 1 | Track 0: `ai_sdlc.models.review` import + `(char)`; Track 1: Red/Green tests for `added_lines` vs `file_hunks`, binary/deleted exclusion, `changed_files` |
| `tests/unit/test_tools.py` | Modify | 0 / 1 | Track 0: `ai_sdlc.*` imports + `(char)`; Track 1: Red/Green tests for `added_lines` scoping, `SEC-005..011`, case-exact tokens, DSN/high-entropy redaction, `AST-005..008`, multi-line `# nosec`, `scan_diff`, `discover_branch_spec` |
| `tests/unit/test_agent.py` | Modify | 0 / 1 | Track 0: `ai_sdlc.*` imports + `(char)`; Track 1: Red/Green tests for `review_diff`, hunk-only findings, diff-wide single `scan_diff` call |
| `tests/unit/test_gemini_reviewer.py` | Modify | 0 / 2 | Track 0: `ai_sdlc.*` imports; Track 2: `issubclass(GeminiReviewer, BaseSemanticReviewer)`, `DEFAULT_GEMINI_MODEL == "gemini-3.8-flash"`, mockable retry timing + `(char)` |
| `tests/unit/test_semantic_reviewer.py` | Modify | 0 / 2 | Track 0: `ai_sdlc.*` imports; Track 2: `claude-sonnet-5`, `gpt-5`, `OllamaReviewer`, `auto` 4th fallback + unconfigured `None`, `chunk_diff`, dedupe, 5-Nit cap, `Verdict.BLOCKED`, clean test fixture strings |
| `tests/unit/test_release_script.py` | Modify | 3 | Preserve `(char)` tests, update `:33` to read `pyproject.toml` version; add Red/Green tests for `--sync-version`, untracked dirty rejection, SSOT drift failure, flag ordering, read-only `--dry-run`, `--skip-verify`, no `git commit`, `dist/SHA256SUMS` basenames |
| `scripts/release.sh` | Modify | 3 | Implement two-mode SSOT release script (`--sync-version`, clean tree incl. untracked, `build_bootstrap.py --check`, flag loop, read-only `--dry-run`, `uv build`, `dist/SHA256SUMS`, `mktemp -d` + `trap`, zero `git commit`) |
| `scripts/bootstrap/template.sh` | Modify | 3 | Rename `BOOTSTRAP_VERSION` -> `SDLC_VERSION="1.1.0"`, keep `.sdlc/manifest.json` key `"bootstrap_version"` (do NOT rebuild `bootstrap.sh` in Track 3) |
| `.github/workflows/ci.yml` | Modify | 0 / 3 | Track 0: mechanical `src.cli` -> `ai_sdlc.cli`; Track 3: remove duplicate `actions/github-script@v9` publisher step, run `PYTHONPATH=src python3 -m ai_sdlc.cli review-pr --base "origin/${{ github.event.pull_request.base.ref }}" --provider auto --spec auto --commit-id "${{ github.event.pull_request.head.sha }}" --publish` with optional provider secrets |
| `.github/workflows/release.yml` | Modify | 3 | Verify 4-target SSOT parity + `build_bootstrap.py --check`, run `uv build`, emit flat basename `SHA256SUMS`, upload `bootstrap.sh`, wheel, sdist, and `SHA256SUMS` |
| `docs/RELEASES.md` | Modify | 3 | Update release assets & verification instructions (`SHA256SUMS` + Python wheel/sdist + `bootstrap.sh`) |
| `tests/unit/test_workflows.py` | Modify | 3 | Update `test_ai_review_keeps_review_publish_and_verdict_steps` and `test_release_publishes_checksums` for consolidated CI & `release.yml` + preserve `(char)` |
| `tests/integration/test_bootstrap_e2e.py` | Modify | 3 | Update `:456` `"bootstrap_version"` expectation dynamically from `pyproject.toml` + preserve all `(char)` E2E tests |
| `ONBOARDING.md` | Modify | 4 | Update `src/cli.py`, `src/tools/`, `src/agent/`, `python3 -m src.cli` -> `src/ai_sdlc/...`, `ai-sdlc` (`:136,140,153,179`) |
| `SECURITY.md` | Modify | 4 | Update `:30` paths `src/tools/...` -> `src/ai_sdlc/tools/...` |
| `README.md` | Modify | 4 | Update `:78` (`ai-sdlc` CLI, multi-provider/Ollama semantic review, expanded deterministic scanning) |
| `evals/README.md` | Modify | 4 | Update `:10` `in src/` -> `in src/ai_sdlc/` |
| `docs/architecture/SCALING_AND_CODEGRAPH.md` | Modify | 4 | Update `:13` `src/models/`, `src/cli.py`, `src/agent/` -> `src/ai_sdlc/...` |
| `.agents/skills/pr-review/SKILL.md` | Modify | 4 | Update `python3 -m src.cli review-pr` -> `ai-sdlc review-pr` (`python3 -m ai_sdlc.cli review-pr`) (defer corpus/bootstrap rebuild to Track 5) |
| `tests/unit/test_github_publisher.py` | Modify | 0 / 5 | Track 0: `ai_sdlc.*` imports + `(char)`; Track 5: Red/Green tests for `<!-- ai-sdlc-review -->`, `commit_id`, `>100` pagination, `dismissals` + GraphQL `minimizeComment` + `PUT` fallback, `403` tolerance |
| `tests/unit/test_cli_pr.py` | Modify | 0 / 5 | Track 0: `ai_sdlc.*` imports + literal `"src/ai_sdlc/cli.py"`/`"src/ai_sdlc/models/review.py"` paths + `(char)`; Track 5: Red/Green tests for multi-type hunk filtering, `tests/`/`docs/` skip, `--spec auto`, `--fail-on-semantic-error` (`exit 2`), explicit missing key vs `auto` soft-skip, `--commit-id` wiring |
| `tests/integration/test_cli.py` | Modify | 0 / 5 | Track 0: `ai_sdlc.cli` invocation + `PYTHONPATH=src` fallback + `(char)`; Track 5: installed `ai-sdlc --version` check |
| `tests/integration/test_pr_review.py` | Modify | 0 / 5 | Track 0: `ai_sdlc.cli` + literal `"src/ai_sdlc/cli.py"`/`"src/ai_sdlc/models/review.py"` + `(char)`; Track 5: `--base` hunk-only PR integration test |
| `sdlc-guard.json` | Modify (transient) | Pre / 5 | Pre-Flight sets `"enable_stop_gate": false`; Track 5 restores `"enable_stop_gate": true` prior to commit (`0` net diff) |
| `bootstrap.sh` | Modify | 5 | Rebuilt via `python3 scripts/build_bootstrap.py build` in Track 5 pre-commit AND post-commit corpus refresh |
| `scripts/bootstrap/corpus.json` | Modify | 5 | Refreshed post-impl-commit via `python3 scripts/build_bootstrap.py refresh-corpus` |
| `docs/INDEX.md` | Modify | 5 / Ship | Regenerated via `python3 scripts/generate_docs_index.py` |
| `docs/plans/2026-12-05-installable-review-engine-plan.md` | Modify | Ship | Stage 5 `pr-review` only: tick `Ship` box and stamp `status: shipped` + `shipped: <impl_sha>` |
| `docs/plans/00-ROADMAP.md` | Modify | Ship | Stage 5 `pr-review` only: append Phase 5 row (`COMPLETED`, `<impl_sha>`) |

---

## 3. Micro-Stepped Execution Groups

### Track 0 — Execution Group 1: Mechanical `hatchling` & `src/ai_sdlc/` Cutover (Sequential Prerequisite — Green Boundary)
- [x] **Step 1.1 (Red — Packaging, Layout & Taxonomy)**: Update `tests/unit/test_packaging.py` (preserving `test_pyproject_toml_exists` `(char)`, `test_pyproject_conforms_to_pep621_and_python314` `(char)`, and `test_pyproject_declares_mit_license_and_mypy_configuration` `(char)`) to assert `scripts["ai-sdlc"] == "ai_sdlc.cli:main"`, `[build-system].build-backend == "hatchling.build"`, `mypy_path == ["src", "."]`, and `ai_sdlc.__version__ == project["version"]`. Update `tests/unit/test_sdlc_layout_resolution.py:143` (`REPO_ROOT / "src" / "ai_sdlc" / "tools" / "band_detector.py"`), `tests/unit/test_severity_taxonomy.py:38,88` (`"src/ai_sdlc/cli.py"`), `tests/unit/test_cli_pr.py` & `tests/integration/test_pr_review.py` real path strings (`"src/ai_sdlc/cli.py"`, `"src/ai_sdlc/models/review.py"`), and `tests/integration/test_cli.py` (`ai_sdlc.cli`). Confirm `.venv/bin/pytest tests/unit/test_packaging.py -v` fails Red prior to relocation.
- [x] **Step 1.2 (Green — Move & Config Migration)**:
  1. Update `pyproject.toml` per spec §3.4.a.2 (`hatchling>=1.25.0`, `packages = ["src/ai_sdlc"]`, `ai-sdlc = "ai_sdlc.cli:main"`, `mypy_path = ["src", "."]`).
  2. Run `git mv src/agent src/models src/tools src/cli.py` into `src/ai_sdlc/`, delete `src/__init__.py`, create `src/ai_sdlc/__init__.py` (`__version__ = "1.1.0"`), and rewrite all internal imports across `src/ai_sdlc/` to `ai_sdlc.*`.
  3. Update `boundaries.json` (both `ai_sdlc.<layer>` and `src.ai_sdlc.<layer>`), `sdlc-surface.json`, `mypy-baseline.json` (remap `src/agent/` keys to `src/ai_sdlc/agent/`), `Makefile` (`@PYTHONPATH="$${PYTHONPATH:+$${PYTHONPATH}:}src" python3 -m ai_sdlc.cli review-pr --base origin/main`), `.github/workflows/ci.yml` (`src.cli` -> `ai_sdlc.cli` only), `evals/run_evals.py` (`sys.path` + `ai_sdlc.*`), `scripts/check-control-bands.py` (`sys.path` + `ai_sdlc.*`), `AGENTS.md`, `docs/FEATURE-MAP.md` (mechanical `src/` -> `src/ai_sdlc/` path migration only, keeping `326761d` stamp), and remaining `src.` imports in `tests/unit/{test_agent,test_tools,test_gemini_reviewer,test_semantic_reviewer,test_diff_parser,test_github_publisher,test_band_detector,test_sdlc_doctor}.py` (preserving all `(char)` tests).
  4. Run `uv lock && uv sync`.
- [x] **Step 1.3 (Verify Track 0 Green Gate)**: Run `make verify && make eval` plus `MYPY_RC=0; MYPY_OUT="$(uv run mypy src scripts 2>&1)" || MYPY_RC=$?; [ "$MYPY_RC" -le 1 ] && printf '%s\n' "$MYPY_OUT" | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json` and `python3 evals/run_evals.py`. Confirm all exit `0` cleanly with `ai-sdlc --version` outputting `"ai-sdlc 1.1.0"` and zero `code_prefixes` ambiguity before opening parallel tracks.

### Pre-Flight — Execution Group 2: Coordinator Stop-Gate Coordination
- [x] **Step 2.1**: Apply ONLY after `Step 1.3` exits `0`: set `"enable_stop_gate": false` transiently in `sdlc-guard.json` so parallel Tracks 3–4 edits to `scripts/bootstrap/template.sh` and `.agents/skills/pr-review/SKILL.md` do not trip `build_bootstrap.py --check` Stop-gate loops before Track 5 integration rebuilds bootstrap artifacts.

---

### Track 1 — Execution Group 3: `DiffParser` Hunks, Expanded `SecretScannerTool` & `AstSecurityCheckerTool` (TDD)
- [x] **Step 3.1 (Red — Hunks & Scanners)**:
  - In `tests/unit/test_diff_parser.py`, preserve all 9 existing `(char)` tests (`test_parse_diff_hunks`..`test_ambiguous_suffix_returns_none_and_false`); add Red tests verifying `added_lines` contains strictly `+` lines (excluding `' '` context lines retained in `file_hunks`), `deleted_files` (`+++ /dev/null`), `binary_files` (`GIT binary patch` / `Binary files ... differ`), and `changed_files()` exclusion of deleted/binary/empty-hunk entries.
  - In `tests/unit/test_tools.py`, preserve all 18 existing `(char)` tests (`test_detect_openai_api_key`..`test_spec_matcher_flags_missing_gherkin_scenarios`); add Red tests (constructing secret literals programmatically so test files stay clean) for: `SecretScannerTool.scan(..., added_lines=...)` filtering, `SEC-005..SEC-009` case-exact token detection (confirming lowercase `aiza...`/`GHP_...` do NOT match), `SEC-010` credential-bearing DSN detection + placeholder exemptions (`<...>`, `${...}`, `secretpass`, `changeme`) + password-only `_redact_line` masking, `SEC-011` gated high-entropy `IMPORTANT` finding on assignment context + `[REDACTED_SECRET]` masking + zero FPs on `uv.lock`, `bootstrap.sh`, `corpus.json`, `evals/manifest.json`, and hex SHA-256 digests; `AstSecurityCheckerTool.scan(..., added_lines=...)` with `[lineno, end_lineno]` multi-line intersection, `AST-005..AST-008` (`os.system`, `pickle.load`/`loads`, unsafe `yaml.load` vs safe `Loader=SafeLoader`/`safe_load`, `verify=False`), and multi-line quote-aware `# nosec` comment suppression. Confirm failure.
- [x] **Step 3.2 (Green — Track 1 Tools)**: Implement changes in `src/ai_sdlc/tools/diff_parser.py`, `src/ai_sdlc/tools/secret_scanner.py`, and `src/ai_sdlc/tools/ast_checker.py` per spec §3.4.c.1, §3.4.c.3, and §3.4.c.4 (preserving `AST-000..AST-004` and `SEC-001..SEC-004` contracts). Confirm `test_diff_parser.py` and `test_tools.py` scanner tests pass.

### Track 1 — Execution Group 4: Diff-Wide `SpecComplianceTool`, `discover_branch_spec` & `ReviewAgent.review_diff` (TDD)
- [x] **Step 4.1 (Red — Diff Spec & ReviewAgent)**:
  - In `tests/unit/test_tools.py`, add Red tests for `SpecComplianceTool.scan_diff(files_content, spec_content, diff_text)` resolving multi-file Gherkin requirements in one aggregated pass, and `discover_branch_spec(repo_root, changed_files, branch_name)` precedence (`changed plan parent:` -> `changed spec` -> active branch slug plan -> latest active plan, skipping `docs/plans/00-ROADMAP.md` and `parent: none`, plus `..` traversal rejection).
  - In `tests/unit/test_agent.py`, preserve all 6 existing `(char)` tests (`test_verdict_blocked_on_secret`..`test_render_markdown_tally_uses_blocker_labels`); add Red tests for `ReviewAgent.review_diff(diff_parser, files_content, spec_content=...)` honoring `added_lines`, calling `SpecComplianceTool.scan_diff` ONCE across multi-file input (0 false positives across split auth/404 files), and running AST/Secret scanning selectively. Confirm failure.
- [x] **Step 4.2 (Green & Scoped Verify Track 1 Done)**: Implement `scan_diff` + `discover_branch_spec` in `src/ai_sdlc/tools/spec_matcher.py` and `ReviewAgent.review_diff` (deterministic hunk scan + single `SpecComplianceTool.scan_diff` call only, zero `base_reviewer.py` imports) in `src/ai_sdlc/agent/review_agent.py` per spec §3.4.c.2 and §3.4.e.1. Run:
  - `.venv/bin/pytest tests/unit/test_diff_parser.py tests/unit/test_tools.py tests/unit/test_agent.py -v`
  - `.venv/bin/ruff check src/ai_sdlc/tools/diff_parser.py src/ai_sdlc/tools/secret_scanner.py src/ai_sdlc/tools/ast_checker.py src/ai_sdlc/tools/spec_matcher.py src/ai_sdlc/agent/review_agent.py tests/unit/test_diff_parser.py tests/unit/test_tools.py tests/unit/test_agent.py`
  Post `@coordinator [done] Track 1`.

---

### Track 2 — Execution Group 5: Unified `BaseSemanticReviewer`, Model Defaults, `OllamaReviewer` & Diff Chunking (TDD)
- [x] **Step 5.1 (Red — Hierarchy, Defaults, Ollama, Chunking, Backoff)**:
  - In `tests/unit/test_gemini_reviewer.py`, preserve 8 behavioral `(char)` tests (`test_unconfigured_availability`, `test_parse_json_result_and_nit_cap`, `test_review_diff_network_call_and_fallback`, `test_gemini_prompt_enforces_claim_minimality`, `test_gemini_prompt_ladder`, `test_consider_alias_maps_to_important`, `test_invalid_model_name_returns_none_without_network_call`, `test_error_logging_redacts_api_key_urls_and_tokens`); update both `test_default_model_is_gemini_3_7_flash` (`:15`) and `test_review_diff_sends_api_key_in_header_not_url` (`:179`) to expect `"gemini-3.8-flash"`; add Red assertions for `issubclass(GeminiReviewer, BaseSemanticReviewer)`, `review_diff` chunked behavior (`max_chunk_chars=24_000`), retryable HTTP `429`/`5xx` vs non-sleep generic `Exception`, and `last_error` redacted recording.
  - In `tests/unit/test_semantic_reviewer.py`, preserve `(char)` behavioral tests (`test_claude_reviewer_network_call_and_nit_cap`..`test_model_important_is_not_blocker`), keep synthetic test fixture strings clean (`# pragma: allowlist secret` or non-secret tokens per B4), update `test_claude_reviewer_defaults` (`"claude-sonnet-5"`) and `test_openai_reviewer_defaults` (`"gpt-5"`), preserve `ANTHROPIC -> OPENAI -> GEMINI` priority + unconfigured `None` in `test_factory_auto_detection_priority`; add Red tests for `OllamaReviewer` (`DEFAULT_OLLAMA_MODEL == "qwen2.5-coder:7b"`, HTTP/HTTPS scheme validation rejecting `file://`), `auto` 4th-fallback activation ONLY when `OLLAMA_HOST`/`OLLAMA_MODEL` set, `chunk_diff` file/hunk/line splitting + `24_000` / `240_000` caps, cross-chunk dedup, global 5-Nit cap, and `Verdict.BLOCKED` on Blocker. Confirm failure.
- [x] **Step 5.2 (Green & Scoped Verify Track 2 Done)**:
  - Create `src/ai_sdlc/agent/base_reviewer.py` keeping `BaseSemanticReviewer.review_diff(self, diff_text: str, review_policy: str = "", spec_content: str = "", max_chunk_chars: int = 24_000) -> Optional[ReviewReport]` as the single chunked entrypoint with `last_error: Optional[str]` (no separate `review_diff_chunked` method divergence), and implement `GeminiReviewer(BaseSemanticReviewer)` in `src/ai_sdlc/agent/gemini_reviewer.py` and `ClaudeReviewer`, `OpenAIReviewer`, `OllamaReviewer`, `get_semantic_reviewer` + base re-exports in `src/ai_sdlc/agent/semantic_reviewer.py` per spec §3.4.d.
  - Run scoped checks:
    - `.venv/bin/pytest tests/unit/test_gemini_reviewer.py tests/unit/test_semantic_reviewer.py -v`
    - `.venv/bin/ruff check src/ai_sdlc/agent/base_reviewer.py src/ai_sdlc/agent/gemini_reviewer.py src/ai_sdlc/agent/semantic_reviewer.py tests/unit/test_gemini_reviewer.py tests/unit/test_semantic_reviewer.py`
    - `.venv/bin/mypy src/ai_sdlc/agent/base_reviewer.py src/ai_sdlc/agent/gemini_reviewer.py src/ai_sdlc/agent/semantic_reviewer.py` (`0` errors expected).
  Post `@coordinator [done] Track 2`.

---

### Track 3 — Execution Group 6: Version SSOT, Hardened `scripts/release.sh` & CI/Release Workflows (TDD)
- [x] **Step 6.1 (Red — Release Script, Workflows & Manifest Version)**:
  - In `tests/unit/test_release_script.py`, preserve `test_release_script_exists_and_executable` `(char)`, `test_release_script_rejects_invalid_version` `(char)`, `test_release_script_contains_no_git_commit` `(char)`, `test_release_script_supports_push_flag_in_help` `(char)`; update `test_release_script_validates_version_regex:33` to read expected version from `pyproject.toml`; add Red tests in isolated temp git repos for `--sync-version 1.2.0` (updating all 4 SSOT targets cleanly, zero `git commit`), untracked dirty file hard failure in live mode, SSOT drift failure, `--dry-run v1.1.0` flag ordering & strictly zero writes to `dist/`, `--skip-verify`, and flat basename `dist/SHA256SUMS` matching `bootstrap.sh` (`^[0-9A-Fa-f]{64}[[:space:]]+\*?bootstrap\.sh$`).
  - In `tests/unit/test_workflows.py`, preserve `(char)` structural workflow tests (`test_exactly_two_workflows_remain`..`test_compat_py39_job`, `test_nightly_evals_runs_continuous_evals`); update `test_ai_review_keeps_review_publish_and_verdict_steps` to verify single-step `ai-sdlc review-pr` (`--provider auto`, `--spec auto`, `--commit-id`, `--publish`, optional multi-provider env secrets, absence of `--use-gemini` and duplicate `actions/github-script@v9` publisher) and `test_release_publishes_checksums` for SSOT parity + `uv build` + `SHA256SUMS`.
  - In `tests/integration/test_bootstrap_e2e.py`, update line `456` `"bootstrap_version"` expectation to read dynamically from `pyproject.toml` (`"1.1.0"`) while preserving every existing `(char)` test.
- [x] **Step 6.2 (Green & Scoped Verify Track 3 Done)**:
  - Implement `scripts/release.sh` two-mode contract per spec §3.4.b.2 (with `mktemp -d` + `trap` cleanup, no `git commit`).
  - Update `scripts/bootstrap/template.sh` (`BOOTSTRAP_VERSION` -> `SDLC_VERSION="1.1.0"`, keep `.sdlc/manifest.json` key `"bootstrap_version"`; do NOT rebuild `bootstrap.sh` yet).
  - Upgrade `.github/workflows/ci.yml` (`ai-review` job), `.github/workflows/release.yml`, and `docs/RELEASES.md:81` per spec §3.4.b.3 and §3.4.e.3.
  - Run scoped checks (do NOT run `build_bootstrap.py --check` or full `make verify`):
    - `bash -n scripts/release.sh`
    - `bash -n scripts/bootstrap/template.sh`
    - `.venv/bin/pytest tests/unit/test_release_script.py tests/unit/test_workflows.py -v`
    - `.venv/bin/ruff check tests/unit/test_release_script.py tests/unit/test_workflows.py tests/integration/test_bootstrap_e2e.py`
  Post `@coordinator [done] Track 3`.

---

### Track 4 — Execution Group 7: Documentation & Skill Caller Cutover
- [x] **Step 7.1 (Docs & Skill References)**:
  - Update `ONBOARDING.md` (`:136, 140, 153, 179`), `SECURITY.md` (`:30`), `README.md` (`:78`), `evals/README.md` (`:10`), `docs/architecture/SCALING_AND_CODEGRAPH.md` (`:13`), and `.agents/skills/pr-review/SKILL.md` (`ai-sdlc review-pr --base origin/main` / `python3 -m ai_sdlc.cli review-pr`). Leave illustrative user snippets in `docs/references/operational-recipes.md` and `scripts/bootstrap/templates/operational-recipes.md` untouched. (Do NOT touch `docs/FEATURE-MAP.md` or rebuild `corpus.json`/`bootstrap.sh` in Track 4.)
- [x] **Step 7.2 (Scoped Verify Track 4 Done)**: Run `python3 scripts/check_agents_md.py`, `python3 scripts/check_docs_chain.py`, and `.venv/bin/pytest tests/unit/test_readme_cleanliness.py tests/unit/test_docs_alignment.py tests/unit/test_multi_tool_directives.py tests/unit/test_check_agents_md.py -v`. Post `@coordinator [done] Track 4`.

---

### Track 5 — Execution Group 8: CLI, `GitHubReviewPublisher` Stale Cleanup & Integration Tests (Sequential after Tracks 1–4, TDD)
- [x] **Step 8.1 (Red — Publisher & CLI Integration)**:
  - In `tests/unit/test_github_publisher.py`, preserve all 8 `(char)` tests (`test_calculate_tally_and_format`..`test_inline_badges_use_blocker_important_nit`); add Red tests asserting preserved `"event": "COMMENT"`, `# PR Review Audit Report`, `### 🚨 Blocker:` / `### ⚠️ Important:` / `### 💡 Nit:` headings with `<!-- ai-sdlc-review -->` prepended, `commit_id` inclusion, and `dismiss_stale_reviews` behavior (`>100` review pagination, ignoring human reviews lacking marker, dismissing `CHANGES_REQUESTED`/`APPROVED`, GraphQL `minimizeComment(OUTDATED)` + `PUT` error fallback on `COMMENTED`, and graceful HTTP `403` warning on fork PRs).
  - In `tests/unit/test_cli_pr.py`, preserve all 6 existing `(char)` tests (`test_review_files_clean`..`test_cli_strict_semantic_consider_matches_important_end_to_end`); add Red tests covering hunk-only multi-file `review-pr` scanning (`.yml`/`.sh`/config included, `tests/` and `docs/` excluded in diff mode), `--spec auto` calling `discover_branch_spec`, `--fail-on-semantic-error` exit `2` on provider failure or missing key under explicit `--provider`, `exit 0` soft-skip when `--provider auto` has zero credentials even with `--fail-on-semantic-error`, and `--commit-id` + `--publish` triggering `dismiss_stale_reviews`.
  - In `tests/integration/test_pr_review.py` and `tests/integration/test_cli.py`, preserve `(char)` integration tests and add Red diff-mode `review-pr` integration test verifying hunk-only reporting across a real temp git repo + installed `ai-sdlc --version`.
  - In `tests/unit/test_packaging.py`, add build verification test running `uv build --out-dir <tmpdir> --no-build-isolation` inside `tempfile.TemporaryDirectory()` (parallel-safe under `pytest -n auto`, zero writes to `dist/`), installing the built `.whl` into an isolated `<tmpdir>/venv` via offline `--no-deps` (`uv pip install --offline --no-index --no-deps --python <tmpdir>/venv/bin/python <wheel_path>` with isolated `yaml` only if needed on startup and zero `.venv` `ai_sdlc` visibility), and asserting `<tmpdir>/venv/bin/ai-sdlc --version` prints `"ai-sdlc 1.1.0"`. Confirm failures.
- [x] **Step 8.2 (Green — CLI & Publisher)**:
  - Update `src/ai_sdlc/tools/github_publisher.py` per spec §3.4.e.2 (`AI_REVIEW_MARKER`, preserved headers/event, `dismiss_stale_reviews`).
  - Update `src/ai_sdlc/cli.py` per spec §3.4.c.2, §3.4.d.4, §3.4.e.1–2 (`--spec auto`, `--fail-on-semantic-error` invoking `reviewer.review_diff(...)` and inspecting `getattr(reviewer, "last_error", None)`, `--commit-id`, `--pr-number`, `--repo`, hunk-scoped diff file discovery excluding `tests/` and `docs/`).
  - Confirm `test_github_publisher.py`, `test_cli_pr.py`, `tests/integration/test_cli.py`, `tests/integration/test_pr_review.py`, and `test_packaging.py` pass cleanly.

### Track 5 — Execution Group 9: `FEATURE-MAP.md`, Ratchet Cleanup, Stop-Gate Restoration & Full Verification
- [x] **Step 9.1**: Update `docs/FEATURE-MAP.md` §§2–4 with Phase 5 capabilities (`ai-sdlc` CLI, `src/ai_sdlc/`, hunk scanning, `SEC-005..011`, `AST-005..008`, `OllamaReviewer`, `scan_diff`, `--spec auto`, `--fail-on-semantic-error`, `dismiss_stale_reviews`; **keep `**Verified against \`326761d\` (2026-12-05).**` stamp unchanged** until Stage 5 Ship).
- [x] **Step 9.2**: Remove the 7 resolved `src/ai_sdlc/agent/` entries from `mypy-baseline.json` cleanly via `uv run mypy src scripts | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json --update` (decreasing baseline strictly downward from `15` to `<= 8`), and run `python3 scripts/agent_surfaces.py sync && python3 scripts/generate_docs_index.py`.
- [x] **Step 9.3**: Restore `"enable_stop_gate": true` in `sdlc-guard.json` (`git diff sdlc-guard.json` must be empty `""`), then run initial `python3 scripts/build_bootstrap.py build` so `bootstrap.sh` reflects updated `template.sh` (`SDLC_VERSION="1.1.0"`).
- [x] **Step 9.4 (Full Pre-Commit Proof)**:
  - `make verify && make eval && make doctor`
  - `uv build` (verify `dist/` wheel, sdist, and clean `git status`)
  - `./scripts/release.sh --dry-run v1.1.0`
  - `MYPY_RC=0; MYPY_OUT="$(uv run mypy src scripts 2>&1)" || MYPY_RC=$?; [ "$MYPY_RC" -le 1 ] && printf '%s\n' "$MYPY_OUT" | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json`
  - `python3 scripts/build_bootstrap.py --check && python3 scripts/agent_surfaces.py check && python3 scripts/check_docs_chain.py --require-plan-for-code --base main && python3 scripts/generate_docs_index.py --check && python3 scripts/check_feature_map.py`
  - Plain `grep` checks on newly created `src/ai_sdlc/` files ensuring zero leaked literals or stray `from src.` imports (`grep -rnE '(from src\.|import src\.)' src/ai_sdlc/ scripts/check-control-bands.py evals/run_evals.py`).
- [x] **Step 9.5 (Implementation Commit)**: Stage all modified/moved/created Phase 5 paths explicitly (`git add -- <paths>`, no `-A`, no `--no-verify`) and commit (`feat(p5): installable ai_sdlc package, SSOT release pipeline, hunk review & CI lifecycle`).

### Track 5 — Execution Group 10: Corpus Refresh & Post-Commit Rebuild
- [x] **Step 10.1**: Run `python3 scripts/build_bootstrap.py refresh-corpus` (harvesting committed `bootstrap.sh` and updated `.agents/skills/pr-review/SKILL.md` into `scripts/bootstrap/corpus.json`), then run `python3 scripts/build_bootstrap.py build` and `python3 scripts/build_bootstrap.py --check`.
- [x] **Step 10.2**: Run `make verify && make eval && make doctor && .venv/bin/pytest tests/integration/test_bootstrap_e2e.py -v`, verify clean `SHA256SUMS` compatibility + updated corpus parity, tick all `§5` Proof checkboxes (`- [x]`, keeping `Group 11` `Ship` unticked until Stage 5), stage explicit files (`git add -- scripts/bootstrap/corpus.json bootstrap.sh docs/plans/2026-12-05-installable-review-engine-plan.md`), commit (`chore(bootstrap): refresh release corpus for Phase 5 templates and skills` -> `<impl_sha>`, making this Step 10.2 `HEAD` commit the `<impl_sha>` referenced by Group 11), and confirm clean working tree prior to Stage 4 `verifier` final audit.

---

### Execution Group 11: Ship (Stage 5, `pr-review` only)
- [x] **Ship**: `pr-review` ticks this box and, in the same edit, sets `status: shipped` and `shipped: <sha>` (where `<sha>` is `<impl_sha>`, the final `Step 10.2` HEAD commit SHA on the feature branch) before merge. The engineer never ticks it. *(Stamped `status: shipped` / `shipped: baabd3a` following `@verifier` `#202` `VERDICT: pass`, 0 findings.)*

*The same ship commit also updates the `docs/FEATURE-MAP.md` `Verified against` stamp from `326761d` to `<sha>`, appends the Phase 5 row to `docs/plans/00-ROADMAP.md` (status `COMPLETED`, SHA `<sha>`), and regenerates `docs/INDEX.md`.*

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| **`mypy_path = "."` causes dual-module `ai_sdlc` / `src.ai_sdlc` error** | High | Set `mypy_path = ["src", "."]` in Track 0 `pyproject.toml` and verify via explicit `MYPY_RC` ratchet command at Track 0 and Track 5. |
| **Stop gate (`enable_stop_gate: true`) fails parallel Turns 3–4 on packed drift** | Medium | Pre-Flight sets `enable_stop_gate: false` transiently after Track 0; Track 5 restores `true` (`0` net diff on `sdlc-guard.json`) right before `build_bootstrap.py build` & `make verify`. |
| **GitHub PR `$GITHUB_SHA` points to synthetic merge commit (`422` error)** | High | CI passes `--commit-id "${{ github.event.pull_request.head.sha }}"`; `github_publisher.py` tests cover `commit_id` payload placement explicitly. |
| **Fork PR read-only `GITHUB_TOKEN` (`403`) or non-minimizable GraphQL review** | High | `dismiss_stale_reviews` and `--publish` catch HTTP `403` cleanly with warning; GraphQL `"errors"` triggers REST `PUT` fallback. |
| **`refresh-corpus` reads `HEAD` rather than uncommitted working tree** | Medium | Group 9 commits implementation + initial `bootstrap.sh` first; Group 10 runs `refresh-corpus` + `build` + dedicated corpus commit `<impl_sha>`. |
| **Eval script invocation flag mismatch (`--suite smoke` nonexistent)** | Low | Proof & tests run `python3 evals/run_evals.py` or `--skip-integrity` only. |

---

## 5. Proof of Correctness & Harness

- [x] **Full Verification**: `make verify` (including `check_boundaries.py --check`, `check_feature_map.py`, `ruff`, `mypy_ratchet.py`, `check_todos.py`, full unit & integration test suites) exits `0`.
- [x] **Diagnostics & Package Build**: `make doctor`, `uv build`, and isolated venv `ai-sdlc --version` (`ai-sdlc 1.1.0`) exit `0`.
- [x] **AI Evals**: `make eval` and `python3 evals/run_evals.py` exit `0` with dataset integrity and grader checks passing.
- [x] **Type Ratchet**: `MYPY_RC=0; MYPY_OUT="$(uv run mypy src scripts 2>&1)" || MYPY_RC=$?; [ "$MYPY_RC" -le 1 ] && printf '%s\n' "$MYPY_OUT" | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json` exits `0` with `<= 8` baseline errors (`7` `src/ai_sdlc/agent/` errors eliminated).
- [x] **Release & Bootstrap**: `./scripts/release.sh --dry-run v1.1.0`, `bash -n scripts/release.sh`, `bash -n scripts/bootstrap/template.sh`, `python3 scripts/build_bootstrap.py --check`, `python3 scripts/agent_surfaces.py check`, `python3 scripts/check_docs_chain.py --require-plan-for-code --base main`, and `python3 scripts/generate_docs_index.py --check` all exit `0`.
- [x] **Zero Legacy `src.` Callers**: Plain `grep -rnE '(from src\.|import src\.)' src/ai_sdlc/ scripts/check-control-bands.py evals/run_evals.py` returns zero hits (exit `1`).
