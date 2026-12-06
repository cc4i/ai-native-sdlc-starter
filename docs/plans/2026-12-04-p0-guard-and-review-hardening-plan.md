---
slug: p0-guard-and-review-hardening
kind: plan
status: shipped
shipped: 9ad27d2
parent: docs/specs/2026-12-04-p0-guard-and-review-hardening-design.md
---

# Plan: Phase 1 P0 Guard & Review Security Hardening

**Linked Spec**: [`2026-12-04-p0-guard-and-review-hardening-design.md`](../specs/2026-12-04-p0-guard-and-review-hardening-design.md)  
**Author**: Architect Agent (`p1-architect`)  
**Date**: 2026-12-04  

---

## 1. Scope & Strategy

- **Objective**: Implement all 7 Phase 1 P0 hardening workstreams from [`2026-12-04-p0-guard-and-review-hardening-design.md`](../specs/2026-12-04-p0-guard-and-review-hardening-design.md) across `scripts/agent_guard.py`, `.githooks/pre-push`, `scripts/check_docs_chain.py`, `src/tools/{ast_checker,diff_parser,github_publisher,secret_scanner}.py`, and `src/agent/gemini_reviewer.py`, backed by bidirectional TDD unit and integration tests and updated `docs/FEATURE-MAP.md`.
- **Strategy**: Strict Red -> Green -> Refactor/Verify TDD partitioned into two strictly file-disjoint parallel tracks (**Track A: Guard & Hooks** and **Track B: Review Engine & Security Scanners**) followed by a sequential **Final Group** for surface documentation, full verification, PR review, and branch ship-stamp.
- **Estimated Execution Groups**: 5 execution groups (Track A Groups 1-2 and Track B Groups 3-4 can run concurrently across 2 parallel engineers with zero overlapping files; Group 5 runs sequentially after both tracks finish).
- **Callers & Blast Radius** (inspected directly on disk):
  - `scripts/agent_guard.py`: invoked by `.agents/hooks.json` (Antigravity `PreToolUse`/`Stop`, `cwd=.agents/`), `.claude/settings.json` (Claude Code `PreToolUse`), `tests/unit/test_agent_guard.py` (imports `evaluate_payload`, `evaluate_pre_tool_use`, `evaluate_stop`), `tests/unit/test_verify_live_receipt.py` (tests `in-progress -> shipped` Claude `Edit`), `tests/unit/test_sdlc_layout_resolution.py` (calls `_run_gate_script` and runs from `docs/` under both `.sdlc/scripts/` and `scripts/`), and scanned by `tests/unit/test_tools.py::TestAstSecurityCheckerTool::test_repo_scripts_have_zero_ast_findings` (zero `eval`/`exec`/`shell=True`/`except: pass`).
  - `.githooks/pre-push`: invoked by Git (`core.hooksPath=.githooks`) with `<local_ref> <local_oid> <remote_ref> <remote_oid>` on stdin; tested by `tests/integration/test_hooks.py`; must remain Bash 3.2+ compatible and exit `0` when stdin is empty or non-protected and `make eval` passes.
  - `scripts/check_docs_chain.py`: invoked by `.githooks/pre-commit` (`--require-plan-for-code --staged`), `scripts/agent_guard.py` (`--require-plan-for-code [--staged]`), `.github/workflows/artifact-integrity.yml` (default + `--require-plan-for-code --base`), `scripts/check-artifacts.sh`, `tests/unit/test_check_docs_chain.py`, and `tests/unit/test_sdlc_layout_resolution.py` (copied standalone into `.sdlc/scripts/` without `agent_guard.py` — must remain 100% stdlib self-contained, zero cross-script imports, zero AST findings).
  - `src/tools/ast_checker.py` & `src/tools/secret_scanner.py`: imported by `src/agent/review_agent.py` and `tests/unit/test_tools.py`; layer rule in `boundaries.json` forbids `src/tools` from importing `src.agent` or `src.cli`.
  - `src/tools/diff_parser.py` & `src/tools/github_publisher.py`: imported by `src/cli.py`, `tests/unit/test_diff_parser.py`, `tests/unit/test_github_publisher.py`, and exercised by `tests/integration/test_pr_review.py`; `github_publisher.py` may import `_normalize_diff_path` from `src.tools.diff_parser` (same layer).
  - `src/agent/gemini_reviewer.py`: imported by `src/agent/review_agent.py`, `src/agent/semantic_reviewer.py`, `tests/unit/test_gemini_reviewer.py`, and `tests/unit/test_semantic_reviewer.py`; must preserve `DEFAULT_GEMINI_MODEL = "gemini-3.7-flash"` and `GEMINI_REVIEW_SYSTEM_PROMPT`; layer rule forbids importing `src.cli`.
  - `docs/FEATURE-MAP.md`: triggered by `sdlc-surface.json` whenever `scripts/`, `src/tools/`, or `src/agent/` changes and verified by `scripts/check_feature_map.py` and `scripts/check_docs_chain.py`.
- **Zero-Decision Settled Contracts** (all resolved in spec §3.3; zero open choices):
  - `scripts/agent_guard.py`:
    - Add `"block_self_promotion": True` to `DEFAULT_CONFIG`.
    - New helpers: `_strip_dot_slash(path_text)`, `_resolve_path(path_text, repo_root)`, `_matches_path_rule(rel, rule, *, include_parent_dir_match=False)`, `_draft_promotion_block_reason(...)`, `_strip_heredoc_bodies(command)`, `_ShellSegment(argv, redirects, input_redirects)`, `_tokenize_shell(stripped_command)`, `_parse_shell_segments(stripped_command)`, `_git_subcommand(argv)`, `_shell_write_targets(segments, heredocs, repo_root)`.
    - Updated signatures (backward-compatible defaults): `_read_existing(path_text: str, repo_root: Path | None = None) -> str | None`; `check_write(path_text, content, previous, repo_root, cfg, *, is_partial_edit: bool = False, edits: list[tuple[str, str]] | None = None, replace_all: bool = True)`.
    - `edit_file` handles both `Target`/`Replacement` and `Edits`; `multi_replace_file_content` and `edit_file` (`Edits`) pass all chunks in a single `check_write(..., is_partial_edit=True, edits=...)` call; `forbid_em_dash` evaluates every `(tgt, repl)` pair in `edits`.
    - Space-consuming value flags ONLY: `git push` (`-o`, `--push-option`, `--repo`, `--receive-pack`, `--exec`), `cp` (`-t`, `--target-directory`, `-S`, `--suffix`, `--no-preserve`, `--sparse`), `install` (`-m`, `--mode`, `-o`, `--owner`, `-g`, `--group`, `-S`, `--suffix`, `-t`, `--target-directory`, `-Z`, `--context`); `--flag=val` and optional-`=` flags (`--force-with-lease`, `--signed`, `--backup`, `--preserve`, `--reflink`) never consume the next token.
    - Pure-stdlib `_tokenize_shell()` returns typed `("word" | "op", text)` tokens (word-start `#`, `\n` op, mid-word quotes & `\"`, contiguous refspecs, output redirects including non-fd `>&`, input redirect `<`, recursive `$(...)`/backtick extraction, conservative `ValueError` fallback).
  - `.githooks/pre-push`: `if [ ! -t 0 ]; then while read -r local_ref local_oid remote_ref remote_oid || [ -n "${remote_ref:-}" ]; do ...` rejecting `refs/heads/main` and `refs/heads/master` to stderr with exit `1` before `make eval`.
  - `scripts/check_docs_chain.py`: add `fnmatch` import; `--no-renames --diff-filter=ACMRD` on staged diff; `--no-renames` on branch diff + retain both old and new paths on porcelain `" -> "` renames; self-contained `_strip_dot_slash`, `_matches_path_rule`, `_extract_file_change_map_patterns`, `_path_matches_boundary`; extend `check_code_changes_have_plan(..., protected_paths: tuple[str, ...] = (), enforce_plan_file_boundary: bool = False)` checking `protected_paths` unconditionally over all `changed` files BEFORE `changed_code` early return and `enforce_plan_file_boundary` across `active_plans` / `branch_shipped`.
  - `src/tools/ast_checker.py`: non-empty `file_path` parses iff `Path(file_path.strip()).suffix.lower() == ".py"`; empty `file_path` parses iff `_PYTHON_SNIPPET_RE` (including comma-separated `import a, b`) matches.
  - `src/tools/diff_parser.py` & `src/tools/github_publisher.py`: `_normalize_diff_path` (no dot stripping); `parse()` tracks `in_hunk`, `old_rem`, `new_rem`, resets on `diff --git ` and `+++ /dev/null` (only when `not in_hunk`), supports git-quoted `+++ "b/..."`, treats mid-hunk `+++ ...` as added lines; `resolve_diff_path()` exact-first then unique `/`-boundary match; `partition_findings()` guards `finding.line_number is not None and finding.line_number > 0`; `GitHubReviewPublisher.build_review_payload()` enforces shared `max(0, self.nit_cap)` across `comments` and summary findings and emits diff-resolved paths.
  - `src/agent/gemini_reviewer.py`: clean URL `https://generativelanguage.googleapis.com/v1beta/models/{safe_model}:generateContent` (rejecting `?`/`#`/`&`/whitespace in `safe_model`), auth via `x-goog-api-key` header, and `_redact_error(exc, api_key)` stripping `HTTPError` URL/body, exact `api_key`, query secret params, full URLs (`[REDACTED_URL]`), and auth header tokens (`[REDACTED]`).
  - `src/tools/secret_scanner.py`: quote-aware `_extract_comment(line)` + `_SUPPRESSION_RE` (`(?:^|\s)#\s*(?:pragma:\s*allowlist\s+secret\b|nosec(?=$|\s|:|\[))`, case-insensitive); `_redact_line()` redacting all `self.patterns` matches (with `SEC-003` through end-of-line and `SEC-004` quoted value); 80-char message snippet guaranteed to retain `[REDACTED]` (`f"{redacted.strip()[:65]} ... [REDACTED]"` if truncated off).

---

## 2. File Change Map

*Target Scope & File Boundary (`Create | Modify | Delete`) & Zero-Decision Rule: Track A and Track B operate on strictly disjoint files. Zero files are deleted. Out of Scope per spec §1: `bootstrap.sh`, `scripts/bootstrap.sh`, `sdlc-guard.json` defaults.*

| Path | Change Type | Track | Purpose / Description |
| :--- | :--- | :--- | :--- |
| `docs/plans/2026-12-04-p0-guard-and-review-hardening-plan.md` | Create | Plan | This Phase 1 implementation plan |
| `scripts/agent_guard.py` | Modify | Track A | Repo-root path resolution, `block_self_promotion` draft guard + multi-chunk edit simulation, pure-stdlib POSIX shell tokenizer `_tokenize_shell()`, shell write/delete/interpreter/patch detection, `protected_paths` in `check_bash()`, `main`/`master` refspec + chained `checkout`/`switch` blocking |
| `.githooks/pre-push` | Modify | Track A | Read stdin refspecs (`[ ! -t 0 ]`, EOF-safe) and refuse direct pushes to `refs/heads/main` or `refs/heads/master` before running `make eval` |
| `scripts/check_docs_chain.py` | Modify | Track A | Self-contained `--no-renames` + `ACMRD` + porcelain old/new rename capture, unconditional `protected_paths` check, and opt-in `enforce_plan_file_boundary` check during `--require-plan-for-code` |
| `tests/unit/test_agent_guard.py` | Modify | Track A | Bidirectional MUST-BLOCK / MUST-ALLOW tests for Antigravity `cwd=.agents/`, dotfiles, draft self-promotion (all tools + multi-chunk + shell), quoted/heredoc non-false-positives, shell write/delete/interpreter/patch/`protected_paths`, push refspecs, and chained `checkout`/`switch` |
| `tests/unit/test_check_docs_chain.py` | Modify | Track A | Bidirectional tests for `protected_paths` (outside `code_prefixes`, staged deletions, `git mv` renames) and `enforce_plan_file_boundary` (active + branch-shipped + empty map) under `--staged` and `--base main` |
| `tests/integration/test_hooks.py` | Modify | Track A | Integration tests invoking `.githooks/pre-push` with `refs/heads/main`, `refs/heads/master`, deletion refspec, non-newline EOF, feature branch, and tag stdin |
| `src/tools/ast_checker.py` | Modify | Track B | Restrict `ast.parse()` strictly to `.py` suffix or empty `file_path` matching `_PYTHON_SNIPPET_RE` (with comma-separated `import` support) |
| `src/tools/diff_parser.py` | Modify | Track B | Add `_normalize_diff_path` and `resolve_diff_path`, track `in_hunk`/`old_rem`/`new_rem` + `diff --git `/`+++ /dev/null` reset + git-quoted `+++ "b/..."`, guard `finding.line_number is not None and finding.line_number > 0` |
| `src/tools/github_publisher.py` | Modify | Track B | Enforce shared `max(0, self.nit_cap)` across emitted `comments` and summary findings in `build_review_payload()`, emit diff-resolved paths preserving leading dots |
| `src/agent/gemini_reviewer.py` | Modify | Track B | Move `GEMINI_API_KEY` from `?key=` query param to `x-goog-api-key` header, validate `safe_model`, redact keys/URLs/query params/tokens via `_redact_error()` |
| `src/tools/secret_scanner.py` | Modify | Track B | Redact all matched secret values (including inline PEM tails and secondary secrets) with guaranteed `[REDACTED]` survival in `Finding.message`; require quote-aware `# pragma: allowlist secret` or `# nosec` comment token |
| `tests/unit/test_tools.py` | Modify | Track B | Unit tests for `.ts`/`.tsx`/`.js`/`.go` skipping, anonymous Python snippets (including comma-separated imports) vs JS/Go snippets, secret redaction (OpenAI, AWS, PEM tail, generic, >80-char lines, multi-secret lines), and comment-only suppression tokens |
| `tests/unit/test_diff_parser.py` | Modify | Track B | Unit tests for `line_number=None` / `0`, `+++ /dev/null` reset, mid-hunk `+++ ...` lines, git-quoted `+++ "b/..."`, `.github/` dotfiles, absolute-path segment match, `my_api.py` non-collision, empty path, and ambiguous multi-file refusal |
| `tests/unit/test_github_publisher.py` | Modify | Track B | Unit tests for `nit_cap` enforcement across inline `comments` and summary findings (including `nit_cap=0`, mixed Blockers/Importants/Nits, and `.github/` dotfile path preservation) |
| `tests/unit/test_gemini_reviewer.py` | Modify | Track B | Unit tests verifying clean `:generateContent` URL (zero `?key=`), `x-goog-api-key` request header, invalid model-name rejection, and redacted error logs for `HTTPError`, `URLError`, and secret/URL/Bearer exceptions |
| `docs/FEATURE-MAP.md` | Modify | Final | Update Sections 1 and 4 to document Phase 1 guard, pre-push, docs-chain parity, AST `.py`-only gate, diff anchoring, nit cap, header auth, and secret redaction |
| `docs/INDEX.md` | Modify | Final | Regenerated via `python3 scripts/generate_docs_index.py` |

---

## 3. Micro-Stepped Execution Groups

*Parallel Execution Note: Track A (Groups 1-2) and Track B (Groups 3-4) touch zero shared files and may execute in parallel once this plan is `status: approved`. Group 5 runs sequentially after both tracks complete.*

### Track A — Execution Group 1: `scripts/agent_guard.py` Path Resolution, Self-Promotion Guard & Tokenized `check_bash()` (TDD)
- [x] **Step 1.1 (Red)**: Add failing unit tests in `tests/unit/test_agent_guard.py` covering Spec Stories 1 and 2:
  - Relative paths (`src/app.py`, `./src/app.py`, `docs/../src/app.py`, `.env`) evaluated with process `cwd` inside `<repo>/.agents/` and outside-repo `/tmp/src/scratch.py` allowed.
  - Draft self-promotion denials on existing `docs/specs/*.md` and `docs/plans/*.md` across `write_file`, `Write`, `edit_file` (`Target`/`Replacement` and `Edits`), `replace_file_content`, `multi_replace_file_content` (split across chunks), Claude `Edit`, and shell writes (`sed -i`, `>`, `rm -rf docs/specs`); verify `draft -> draft` prose edits, `approved -> in-progress -> shipped` transitions, and `block_self_promotion: false` remain allowed.
  - Quoted prose and read-only heredocs allowed on `main` (`echo "foo; git commit"`, `echo "a > src/app.py"`, `python3 - << 'EOF'` mentioning `git commit`, `python3 -c "print(open('src/cli.py').read())"`, `cp src/cli.py /tmp/bak.py`); multi-line `echo ok\ngit push origin main`, mid-word `#` (`echo foo#bar > src/app.py`), mid-word quotes (`--author="Dev <dev@example.com>"`, `-am"quick fix"`), and `\"` inside double quotes handled accurately.
  - Shell writes/deletes (`cp`, `mv`, `rm`, `rm -rf tests`, `rm -rf src`, `install`, `patch -p1 < file.patch`, `git apply`, `cat << 'EOF' | git apply`, opaque pipe `cat p.diff | git apply`, `perl -pi -e`, `ruby -i`, `python3 -c` file write + `shutil.rmtree`, `node -e` `writeFileSync` + `rmSync`, piped `cat << 'EOF' | python3` writing code, non-fd `>&`) denied on `protected_paths` (even with active plan) and unapproved `code_prefixes`; `git apply --check` and `patch --dry-run` allowed.
  - `git push` targeting `main`, `master`, `refs/heads/main`, `refs/heads/master`, `feat:main`, `+HEAD:refs/heads/master`, `--force-with-lease origin main`, `--signed origin main`, `--delete origin main`, and chained `git checkout|switch main|master` + `commit`/`push` denied; `git push origin main:feat/backup`, `git checkout main`, and `git checkout -b feat/new main && git commit` allowed.
  - Run `uv run pytest tests/unit/test_agent_guard.py -v` and confirm new tests fail.
- [x] **Step 1.2 (Green)**: Implement all Spec §3.3.A-B changes in `scripts/agent_guard.py` (pure Python 3.14 stdlib, zero `except: pass` or `shell=True` per `test_repo_scripts_have_zero_ast_findings`).
- [x] **Step 1.3 (Refactor & Verify)**: Run `uv run pytest tests/unit/test_agent_guard.py tests/unit/test_verify_live_receipt.py tests/unit/test_sdlc_layout_resolution.py tests/unit/test_tools.py -v` and `uv run ruff check scripts/agent_guard.py tests/unit/test_agent_guard.py` (must exit 0).

### Track A — Execution Group 2: `.githooks/pre-push` Refspec Guard & `scripts/check_docs_chain.py` Parity (TDD)
- [x] **Step 2.1 (Red)**:
  - Add failing integration tests in `tests/integration/test_hooks.py` covering Spec Scenario 3.1: invoke `.githooks/pre-push` with stdin for `refs/heads/main`, `refs/heads/master`, `(delete) ... refs/heads/main`, non-newline-terminated `refs/heads/main` (expect exit 1 + stderr violation without running `make eval`), and feature-branch / tag stdin in an isolated temp repo fixture (expect refspec check pass).
  - Add failing unit tests in `tests/unit/test_check_docs_chain.py` covering Spec Scenario 3.2: `protected_paths` violations outside `code_prefixes` (modify, staged delete `git rm`, and `git mv` rename under both `--staged` and `--base main`), and `enforce_plan_file_boundary: true` (allowed listed/glob/dir targets, denied unlisted targets, denied empty File Change Map, both active and branch-shipped plans).
  - Run `uv run pytest tests/integration/test_hooks.py tests/unit/test_check_docs_chain.py -v` and confirm new tests fail.
- [x] **Step 2.2 (Green)**:
  - Update `.githooks/pre-push` per Spec §3.3.C (Bash 3.2+ compatible, `[ ! -t 0 ]`, EOF-safe `while read -r`, stderr violation + exit 1 on `refs/heads/main` or `refs/heads/master`).
  - Update `scripts/check_docs_chain.py` per Spec §3.3.D (100% self-contained stdlib, `--no-renames --diff-filter=ACMRD`, porcelain old/new rename capture, unconditional `protected_paths`, opt-in `enforce_plan_file_boundary`, zero `except: pass`).
- [x] **Step 2.3 (Refactor & Verify)**: Run `bash -n .githooks/pre-push`, `uv run pytest tests/integration/test_hooks.py tests/unit/test_check_docs_chain.py tests/unit/test_sdlc_layout_resolution.py tests/unit/test_tools.py -v`, and `uv run ruff check scripts/check_docs_chain.py tests/unit/test_check_docs_chain.py tests/integration/test_hooks.py` (must exit 0).

### Track B — Execution Group 3: `src/tools/ast_checker.py`, `src/tools/diff_parser.py` & `src/tools/github_publisher.py` (TDD)
- [x] **Step 3.1 (Red)**:
  - Add failing tests in `tests/unit/test_tools.py` (`TestAstSecurityCheckerTool`) covering Spec Scenario 4.1: `.ts`, `.tsx`, `.js`, `.go` files containing `import` return `[]`; empty `file_path` parses Python snippets (including comma-separated `import os, subprocess` and `def run(x): return eval(x)`) while skipping JS (`import { x } from "y";`) and Go (`import "fmt"`); `.py` syntax errors still return `AST-000`.
  - Add failing tests in `tests/unit/test_diff_parser.py` covering Spec Scenario 4.2: `line_number=None` and `0` in `partition_findings()`, `+++ /dev/null` deleted file after modified file, mid-hunk added `+++ ...` lines, git-quoted `+++ "b/my file.py"`, `.github/workflows/ci.yml` dotfile matching, `/workspace/repo/src/keep.py` segment match, `api.py` vs `src/my_api.py` non-match, empty `file_path=""` non-match, and ambiguous `utils.py` against `a/utils.py` + `b/utils.py` returning `False`.
  - Add failing tests in `tests/unit/test_github_publisher.py` covering Spec Scenario 4.3: `nit_cap` enforcement across inline `comments` and summary findings (e.g., `nit_cap=3` with 1 Blocker, 1 Important, 6 inline Nits, 2 summary Nits -> 5 inline comments, 0 summary Nits; `nit_cap=0` -> 0 Nits; `.github/workflows/ci.yml` path preserved verbatim).
  - Run `uv run pytest tests/unit/test_tools.py tests/unit/test_diff_parser.py tests/unit/test_github_publisher.py -v` and confirm new tests fail.
- [x] **Step 3.2 (Green)**: Implement Spec §3.3.E-F in `src/tools/ast_checker.py`, `src/tools/diff_parser.py`, and `src/tools/github_publisher.py`.
- [x] **Step 3.3 (Refactor & Verify)**: Run `uv run pytest tests/unit/test_tools.py tests/unit/test_diff_parser.py tests/unit/test_github_publisher.py tests/unit/test_cli_pr.py tests/integration/test_pr_review.py -v`, `python3 scripts/check_boundaries.py --check`, and `uv run ruff check src/tools/ tests/unit/` (must exit 0).

### Track B — Execution Group 4: `src/agent/gemini_reviewer.py` & `src/tools/secret_scanner.py` (TDD)
- [x] **Step 4.1 (Red)**:
  - Add failing tests in `tests/unit/test_gemini_reviewer.py` covering Spec Scenario 5.1: assert `urllib.request.Request` receives URL `https://generativelanguage.googleapis.com/v1beta/models/gemini-3.7-flash:generateContent` (no `?key=`), header `x-goog-api-key` equals the configured key, invalid model name containing `?` returns `None` without network call, and printed notice on `HTTPError` / `URLError` / `Exception` redacts `api_key`, `?key=...`, full `https://...` URLs, and `Bearer` / `x-goog-api-key` tokens.
  - Add failing tests in `tests/unit/test_tools.py` (`TestSecretScannerTool`) covering Spec Scenario 5.2: raw secrets never appear in `Finding.message` (OpenAI key, AWS key, inline PEM body `MIIEowIBAAKCAQEA0SECRET`, generic password, multi-secret line), `[REDACTED]` always appears even when preceded by >70 chars, and suppression honors only quote-aware `# pragma: allowlist secret` / `# nosec` comment tokens (never `nosec_token`, `"my_nosec_password_1234"`, `NOTE = "AKIAIOSFODNN7EXAMPLE  # nosec"`, `# nosecurity`, or `# not nosec`).
  - Run `uv run pytest tests/unit/test_gemini_reviewer.py tests/unit/test_tools.py -v` and confirm new tests fail.
- [x] **Step 4.2 (Green)**: Implement Spec §3.3.G-H in `src/agent/gemini_reviewer.py` and `src/tools/secret_scanner.py`.
- [x] **Step 4.3 (Refactor & Verify)**: Run `uv run pytest tests/unit/test_gemini_reviewer.py tests/unit/test_semantic_reviewer.py tests/unit/test_tools.py tests/unit/test_agent.py tests/integration/test_cli.py -v`, `python3 scripts/check_boundaries.py --check`, and `uv run ruff check src/agent/gemini_reviewer.py src/tools/secret_scanner.py tests/unit/` (must exit 0).

### Final Group — Execution Group 5: Feature Map, Full Verification, Stage 5 PR Review & Ship Stamp
- [x] **Step 5.1**: Update `docs/FEATURE-MAP.md` (Sections 1 and 4) to reflect Phase 1 guard, pre-push, docs-chain parity, `.py`-only AST, safe diff anchoring, nit cap, `x-goog-api-key` header auth, and secret redaction/pragma hardening.
- [x] **Step 5.2**: Regenerate `docs/INDEX.md` (`python3 scripts/generate_docs_index.py`) and run full verification gates: `make verify`, `make eval`, and `python3 scripts/check_docs_chain.py --require-plan-for-code --base main` (all exit 0).
- [x] **Step 5.3**: Run Stage 5 `pr-review` (`make review-pr` + `adversarial-review` diff pass + fresh `verifier`), resolve any findings, commit with explicit staged paths (`git add -- <paths>`), tick all plan checkboxes, stamp `status: shipped` + `shipped: <sha>` on branch `feat/p0-guard-and-review-hardening`, refresh `docs/INDEX.md`, and verify `make verify && make eval && python3 scripts/check_docs_chain.py --require-plan-for-code --base main` exit 0 before PR merge (`gh pr merge --merge`).

*After the final checkbox, set the front matter to `status: shipped` and add `shipped: <sha>` (the implementation commit) on the feature branch before merging.*

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| New `scripts/agent_guard.py` or `scripts/check_docs_chain.py` error handling triggers `AST-004` (`except: pass`) in `test_repo_scripts_have_zero_ast_findings` | Medium | Explicitly avoid bare `except: pass` (return fallback values or `continue`) and run `tests/unit/test_tools.py` at the end of Track A Groups 1 and 2. |
| POSIX shell tokenizer edge cases break existing `test_agent_guard.py` commands (`--author="Dev <dev@example.com>"`, `-am"quick fix"`, heredoc comments) | High | Run the full existing `test_agent_guard.py` and `test_verify_live_receipt.py` suites immediately after Step 1.2 alongside new bidirectional tests. |
| `scripts/check_docs_chain.py` inadvertently imports from `scripts/agent_guard.py`, breaking standalone `.sdlc/scripts/` execution | High | Keep `_strip_dot_slash`, `_matches_path_rule`, `_extract_file_change_map_patterns`, and `_path_matches_boundary` self-contained in `scripts/check_docs_chain.py` and verify via `tests/unit/test_sdlc_layout_resolution.py`. |
| `.githooks/pre-push` hangs when invoked interactively or drops last line without trailing newline | Medium | Guard stdin loop with `if [ ! -t 0 ]; then` and `while read -r ... || [ -n "${remote_ref:-}" ]; do`, verified by `tests/integration/test_hooks.py` and `bash -n`. |
| `SecretScannerTool` or `GeminiReviewer` leaks partial secrets or truncates off `[REDACTED]` | High | Assert both `raw_secret not in msg` and `"[REDACTED]" in msg` across all patterns including PEM tails, multi-secret lines, >80-char lines, and `HTTPError` logs. |
| Parallel Track A / Track B edits collide on shared files | Low | Strictly disjoint file ownership enforced by the Section 2 File Change Map; `docs/FEATURE-MAP.md` and `docs/INDEX.md` are deferred to sequential Group 5. |

---

## 5. Proof of Correctness & Harness

- [x] **Full Verification**: `make verify` exits code 0 (`277 passed, 50 subtests passed`; docs chain, index, directives, agent surfaces, boundaries, feature map, ruff lint, full pytest suite, anti-shortcut scan).
- [x] **AI Evals**: `make eval` exits code 0 (`5 Passed, 0 Failed`; graders 3/3 mutants caught).
- [x] **Traceability & Parity**: `python3 scripts/check_docs_chain.py --require-plan-for-code --base main` exits code 0.
- [x] **Track A Tests**: new bidirectional unit and integration tests pass in `tests/unit/test_agent_guard.py`, `tests/unit/test_check_docs_chain.py`, and `tests/integration/test_hooks.py`.
- [x] **Track B Tests**: new unit tests pass in `tests/unit/test_tools.py`, `tests/unit/test_diff_parser.py`, `tests/unit/test_github_publisher.py`, and `tests/unit/test_gemini_reviewer.py`.
- [x] **Feature Map**: `docs/FEATURE-MAP.md` updated and verified by `python3 scripts/check_feature_map.py`.
- [x] **Zero Anti-Shortcuts**: zero `TODO`, `FIXME`, fake mocks, or weakened tests in production or test code.
