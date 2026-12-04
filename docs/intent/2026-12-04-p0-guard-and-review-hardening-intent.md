---
slug: p0-guard-and-review-hardening
kind: intent
status: accepted
---

# Intent: Phase 1 P0 Guard & Review Security Hardening

**Author**: Maintainer (kickoff authorization) / Architect Agent (formalized)  
**Date**: 2026-12-04  
**Target Milestone**: Phase 1 of 6-Phase SDLC Hardening Roadmap

---

## 1. Problem Statement

- **Current State**: Security and correctness audits of the repository's SDLC enforcement hooks (`scripts/agent_guard.py`, `.githooks/pre-push`, `scripts/check_docs_chain.py`) and autonomous PR review toolchain (`src/tools/ast_checker.py`, `src/tools/diff_parser.py`, `src/tools/github_publisher.py`, `src/agent/gemini_reviewer.py`, `src/tools/secret_scanner.py`) exposed P0 bypasses, crashes, false positives, and credential-leakage flaws:
  1. **Antigravity relative-path guard bypass**: Antigravity invokes `agent_guard.py` from `.agents/`, yet relative paths in tool inputs are resolved against the process working directory instead of the repository root, allowing edits to source code, protected paths, and spec/plan artifacts to evade checks.
  2. **Autonomous Hard-Confirm self-promotion bypass**: The guard checks `status: draft` only on brand-new specs and plans, allowing an agent to create a `draft` artifact and immediately self-promote it to `approved` (or `in-progress`) in a follow-up edit without human confirmation.
  3. **Shell guard false positives and write/branch bypasses**: Regex-based shell splitting trips on quoted text and heredoc bodies (blocking harmless read-only commands on `main`), while failing to detect file mutations or deletions via common shell utilities and inline interpreters, failing to enforce `protected_paths` in shell commands, missing `master` and `refs/heads/{main,master}` push targets, and missing chained branch switches (`checkout`/`switch` to `main`/`master` followed by `commit` or `push`).
  4. **Missing pre-push protected-branch gate**: `.githooks/pre-push` runs AI evals without inspecting pushed refspecs, allowing direct pushes to `refs/heads/main` or `refs/heads/master`.
  5. **Hook/CI parity gap**: `check_docs_chain.py --require-plan-for-code` does not enforce `enforce_plan_file_boundary` or `protected_paths`, allowing commits and PRs that bypass `agent_guard.py` (or originate from agents without edit-time hooks) to pass git hooks and CI.
  6. **False-blocker AST failures on non-Python files**: The Python AST checker invokes Python parsing on TypeScript, JavaScript, Go, and other non-Python files whenever file content contains `"import "` or starts with `"def "`, blocking valid polyglot PRs with spurious syntax errors.
  7. **Inline PR review crashes, mis-anchored comments, and uncapped nits**: File-level findings without a line number crash diff partitioning (`None > 0`); deleted files in unified diffs leak hunks onto the preceding file; loose suffix matching falsely anchors unrelated paths; and inline review comment payloads ignore the configured nit cap.
  8. **Credential and secret leakage in review tooling**: The Gemini reviewer passes its API key as a URL query parameter and prints raw exceptions containing that URL to CI logs; the secret scanner echoes raw matched secret text inside finding messages and allows any line containing the bare substring `nosec` to suppress secret detection.
- **User Pain / Friction**: Maintainers cannot rely on Hard Confirm gates, protected paths, or main-branch protections against autonomous or shell-level bypasses; polyglot PRs suffer false blockers; CI crashes on file-level review findings; and API keys or detected secrets can leak directly into CI logs and PR review comments.
- **Impact & Urgency**: P0 (Critical). Security leakage, silent SDLC gate bypasses, and CI crashes undermine trust in both local enforcement and automated PR review.

---

## 2. Proposed Outcome

- Relative tool paths are always evaluated against the repository root regardless of the hook runner's working directory.
- Autonomous agents cannot self-promote `status: draft` specs or plans out of `draft` via file-edit tools or shell commands, while human edits outside the agent tool loop and post-approval lifecycle transitions remain unobstructed.
- Shell command enforcement eliminates false positives from quoted prose and read-only heredocs while blocking shell-based writes/deletes to `code_prefixes` and `protected_paths`, pushes to `main`/`master` (including full refspecs), and chained `checkout`/`switch` into `main`/`master` combined with `commit` or `push`.
- `.githooks/pre-push` rejects direct pushes targeting `refs/heads/main` or `refs/heads/master` before running evals.
- `check_docs_chain.py --require-plan-for-code` enforces both `protected_paths` and opt-in `enforce_plan_file_boundary`, matching `agent_guard.py` across pre-commit hooks and CI.
- Python AST inspection runs exclusively on `.py` files (or anonymous Python snippets) and never emits spurious syntax blockers on `.ts`, `.js`, `.go`, or other non-Python extensions.
- Diff parsing and GitHub review payload generation handle `None` line numbers without crashing, ignore deleted-file hunks cleanly, match paths without loose suffix collisions, and honor `nit_cap` on published inline comments.
- Gemini review requests transmit credentials only via request headers and redact secrets and URLs from error logs; secret scanner findings redact matched secrets and honor suppression only on explicit `# pragma: allowlist secret` or `# nosec` comment tokens.

---

## 3. Affected Users & Systems

- **Target Personas / Users**: Repository maintainers, human code reviewers, CI operators, and coding agents (Antigravity, Claude Code, Codex, Cursor, Copilot, DSH) working in repositories protected by this SDLC harness.
- **Affected Systems / Services**:
  - Agent PreToolUse safety guard (`scripts/agent_guard.py`, `.agents/hooks.json`)
  - Git hooks (`.githooks/pre-push`, `.githooks/pre-commit`)
  - Docs-chain & CI traceability gate (`scripts/check_docs_chain.py`)
  - Autonomous PR review engine (`src/tools/ast_checker.py`, `src/tools/diff_parser.py`, `src/tools/github_publisher.py`, `src/agent/gemini_reviewer.py`, `src/tools/secret_scanner.py`, `src/cli.py`)
  - Unit and integration verification suites (`tests/unit/`, `tests/integration/`)
- **Third-Party Dependencies**: None new; external integrations remain Google Gemini Generative Language API (header auth) and GitHub Pull Request Review API payload format.

---

## 4. Constraints & Boundaries

- **Security & Privacy**: Zero API keys, bearer tokens, or matched secret values may appear in request URLs, exception logs, CLI reports, or GitHub PR review payloads. Secret suppression must require explicit comment directives and never trigger on arbitrary substrings inside code or string literals.
- **Performance & Runtime**: Guard scripts (`scripts/agent_guard.py`, `scripts/check_docs_chain.py`) must remain pure Python 3.14 standard library with zero third-party package dependencies and remain self-contained so standalone copies work under both legacy (`scripts/`) and tidy (`.sdlc/scripts/`) layouts. `.githooks/pre-push` must remain compatible with macOS Bash 3.2+.
- **Backward Compatibility**: All existing unit and integration tests (including dual-harness Antigravity JSON and Claude Code exit-2 contracts, fail-open behavior on malformed hook JSON, `DEFAULT_GEMINI_MODEL`, and post-approval `approved -> in-progress -> shipped` plan transitions) must continue passing. Default guard settings (`enforce_plan_file_boundary: false`, `protected_paths: []`) preserve existing opt-in behavior.
- **Out of Scope**:
  - Synchronizing embedded script/hook copies inside `bootstrap.sh` and `scripts/bootstrap.sh` (scheduled for a later roadmap phase).
  - Adding AST analyzers for non-Python languages (TypeScript, JavaScript, Go).
  - Changing the default Gemini model string or refactoring `ClaudeReviewer` / `OpenAIReviewer` beyond Phase 1 scope.
  - Modifying `AGENTS.md` workflow structure, `sdlc-guard.json` default toggles for `enforce_plan_file_boundary` or `protected_paths`, or Phases 2 through 6 of the 6-phase SDLC roadmap.

---

## 5. Open Questions & Assumptions

1. **Assumption**: Maintainer kickoff on 2026-12-04 authorizes Phase 1 (`p0-guard-and-review-hardening`) intent acceptance so Stage 2a design specification can proceed directly to human Hard Confirm.
2. **Assumption**: Human promotion of `status: draft -> approved` happens outside the agent `PreToolUse` hook boundary (via editor, IDE, or human terminal), while an opt-out guard configuration flag may be exposed in Stage 2a if sandbox repos need to disable self-promotion blocking.
3. **Assumption**: `docs/FEATURE-MAP.md` will be updated during Stage 3 implementation to reflect the hardened guard, hook, and review surface changes required by `scripts/check_feature_map.py`.

---

## 6. Approval & Handover

- **Product Owner Review**: [x] Approved by maintainer on 2026-12-04 (Phase 1 kickoff authorization for the 6-phase SDLC roadmap)
- **Ready for Stage 2a (Spec)**: `docs/specs/2026-12-04-p0-guard-and-review-hardening-design.md`
