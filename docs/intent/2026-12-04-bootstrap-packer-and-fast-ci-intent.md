---
slug: bootstrap-packer-and-fast-ci
kind: intent
status: accepted
---

# Intent: Phase 2 Bootstrap Packer, Fast Verification & CI/Supply-Chain Hardening

**Author**: Maintainer (Phase 2 kickoff, Option B: stacked on Phase 1) / Architect Agent (formalized)  
**Date**: 2026-12-04  
**Target Milestone**: Phase 2 of 6-Phase SDLC Hardening Roadmap (stacked on `feat/p0-guard-and-review-hardening` at `d023aca`)

---

## 1. Problem Statement

- **Current State** (measured on `d023aca`):
  1. **Hand-maintained 10,397-line bootstrapper, duplicated twice**: `bootstrap.sh` embeds 72 file bodies as heredocs and is copied byte-for-byte into `scripts/bootstrap.sh` (464 KB each). Of the 72 heredocs, only 42 still match their repository source files. `tests/unit/test_bootstrap_embed_parity.py` checks only `.agents/**`, `.claude/settings.json`, `scripts/agent_surfaces.py`, and `scripts/update-sdlc.sh`, so drift in the rest goes unnoticed.
  2. **Phase 1 hardening never reaches new projects**: the embedded copies of `scripts/agent_guard.py` (2,468 diff lines), `scripts/check_docs_chain.py` (256 diff lines), and `.githooks/pre-push` (53 diff lines) predate Phase 1. Every repository bootstrapped or updated today still gets the relative-path, self-promotion, shell-guard, and protected-branch bypasses that Phase 1 closed. The Phase 1 intent explicitly deferred this sync to a later phase.
  3. **Slow local loop**: `make verify` takes about 155 s (277 tests, serial). The git pre-commit hook runs the full `make verify`, including 36 end-to-end bootstrap tests, on every commit. The non-E2E suite alone takes about 31 s serially.
  4. **Redundant CI**: the repository has 4 workflows. `artifact-integrity.yml` and `ai-pr-review.yml` both run `make verify` on every PR, and `ai-evals.yml` re-runs evals that `artifact-integrity.yml` already runs. Bootstrapped repositories receive 3 workflows (`ai-evals.yml`, `ai-pr-review.yml`, `artifact-integrity.yml`) that overlap the same way, and there is no way to opt out of generated CI.
  5. **Unverified updater downloads**: `scripts/update-sdlc.sh` accepts `http://` URLs, never verifies a checksum, and leaks its downloaded temp file. The temp path is assigned inside a `$(...)` subshell, so the parent never sees it, and the final `exec` replaces the shell, so the `EXIT` trap never runs. `release.yml` publishes no checksums for `bootstrap.sh`.
  6. **Python ≥3.9 claim is false**: run under macOS system Python 3.9.6 (`/usr/bin/python3`), `scripts/check-control-bands.py` crashes with `TypeError: unsupported operand type(s) for |` and `scripts/check_agents_md.py` crashes with `ModuleNotFoundError: No module named 'tomllib'`. `scripts/verify_live_receipt.py` and the inline `PY_MANIFEST` / `PY_UPDATE` blocks in `bootstrap.sh` call `dt.UTC` (3.11+), and `PY_CORPUS_MOD` / `PY_UPDATE` use PEP 604 annotations without `from __future__ import annotations`. In addition, `ruff format` with this repository's `target-version = "py314"` rewrites `except (A, B):` into the 3.14-only `except A, B:` form inside hook scripts that downstream repositories run on older interpreters (raised in Phase 1, board #29).
  7. **Wrong bootstrapped config type, and a crash on malformed allowlists**: the bootstrapped `boundaries.json` sets `"allowlist": []`, while `scripts/check_boundaries.py` documents an object (`{"rel/path.py": {"prefix": count}}`). The shipped empty list degrades safely: `cfg.get("allowlist") or {}` turns `[]` into `{}`. A non-empty list such as `["x"]`, or malformed nested values, raises a Python traceback (`AttributeError: 'list' object has no attribute 'get'`) on the first violation instead of a clean schema error.
- **User Pain / Friction**: Maintainers hand-edit a 10k-line script in two places, and security fixes silently fail to ship to downstream projects. Developers wait about 2.5 minutes per commit. CI spends roughly twice the compute it needs. Downstream updates run unverified code fetched over the network. Teams on stock macOS Python cannot run the generated gates at all.
- **Impact & Urgency**: High (P1). Item 2 is a security gap: Phase 1's P0 fixes stay undeployed until the bootstrapper is synchronized. Items 5 and 6 block safe, portable adoption.

---

## 2. Proposed Outcome

- `bootstrap.sh` becomes a generated artifact built deterministically from repository sources by a single packer, `scripts/build_bootstrap.py`. Its `--check` mode fails `make verify` and CI whenever `bootstrap.sh` drifts from those sources. `scripts/bootstrap.sh` stops being a second 10k-line copy.
- Every repository script and hook that bootstrapped projects receive, including Phase 1's hardened `agent_guard.py`, `check_docs_chain.py`, and `.githooks/pre-push`, is embedded verbatim or with declared layout tokens. Parity is enforced by tests.
- A fast verification path (`make verify-fast`) gives commit-time feedback in under 15 seconds. The full `make verify` runs the whole suite in parallel.
- The repository runs 2 workflows (`ci.yml`, `release.yml`) with no duplicated `make verify` runs. Bootstrapped repositories get 1 workflow (`sdlc-ci.yml`), or none with `--no-ci`.
- Releases publish `SHA256SUMS`. `update-sdlc.sh` downloads only over HTTPS, verifies SHA-256 before executing anything, and always removes its temporary files. The default check against the release's own `SHA256SUMS` guards against corrupted or mismatched downloads. An explicit `--sha256` pin also guards against a compromised release.
- Every script that bootstrapped repositories receive runs under `python3` ≥ 3.9, and the bootstrapper refuses older interpreters with a clear message before writing any file.
- Bootstrapped `boundaries.json` ships the documented object-typed allowlist (`{}`), and `check_boundaries.py` reports any malformed configuration (non-empty list allowlist, wrong nested types, invalid JSON) as a clean schema error.

---

## 3. Affected Users & Systems

- **Target Personas / Users**: Starter-repository maintainers, contributors running local git hooks, CI operators, and downstream teams that bootstrap or update projects with `bootstrap.sh` / `make update-sdlc` (including teams on stock macOS Python 3.9).
- **Affected Systems / Services**:
  - Bootstrapper and packer: `bootstrap.sh`, `scripts/bootstrap.sh`, new `scripts/build_bootstrap.py` and `scripts/bootstrap/` sources
  - Updater: `scripts/update-sdlc.sh`
  - Verification harness: `scripts/verify.sh`, `Makefile`, `pyproject.toml`, `uv.lock`, `.githooks/pre-commit`
  - CI: `.github/workflows/{artifact-integrity,ai-pr-review,ai-evals,release}.yml` → `.github/workflows/{ci,release}.yml`; bootstrapped `.github/workflows/sdlc-ci.yml`
  - Standalone gate scripts: `scripts/check_agents_md.py`, `scripts/check-control-bands.py`, `scripts/verify_live_receipt.py`, `scripts/check_boundaries.py`, `scripts/agent_surfaces.py`
  - Tests and docs: `tests/unit/`, `tests/integration/`, `AGENTS.md`, `README.md`, `ONBOARDING.md`, `docs/FEATURE-MAP.md`, `docs/RELEASES.md`, `.agents/skills/pr-review/SKILL.md`
- **Third-Party Dependencies**: New dev-only dependency `pytest-xdist`. GitHub Releases assets (`bootstrap.sh`, `SHA256SUMS`). No new runtime dependencies for bootstrapped repositories.

---

## 4. Constraints & Boundaries

- **Security & Privacy**: The updater must never execute downloaded code before checksum verification succeeds, must reject non-HTTPS schemes (including on redirects), and must fail closed on a missing or mismatching checksum unless the user explicitly opts out. No secrets are added to workflows; job-level permissions stay least-privilege.
- **Performance**: `make verify-fast` finishes in under 15 s on a developer machine with at least 4 cores. Full `make verify` stays the merge gate and must not drop any test.
- **Portability**: Every script and hook copied into bootstrapped repositories, plus `scripts/build_bootstrap.py`, uses only the standard library and runs on `python3` ≥ 3.9. Shell code stays compatible with macOS Bash 3.2. The starter repository's own `requires-python = ">=3.14"` and ruff `target-version = "py314"` stay unchanged (`tests/unit/test_packaging.py` and `scripts/check_agents_md.py` enforce them).
- **Backward Compatibility**: The public curl one-liner (`https://raw.githubusercontent.com/cc4i/ai-native-sdlc-starter/main/bootstrap.sh`) keeps working. All existing `bootstrap.sh` flags and the `--update` semantics for repositories from every past release keep working. Existing CI job display names stay the same so branch-protection required checks still match. All 277 existing tests keep passing, with only the byte-identical-copy assertion replaced by its packer equivalent.
- **Out of Scope**:
  - Further `agent_guard.py` behavior changes, including the residual gaps reported in Phase 1 (board #31: stdin/heredoc-fed shells, `sudo`/`timeout`/`exec`/`xargs`/`find -exec` wrappers) and the false positive observed while authoring this intent (an inline `python3 - <<'PY'` heredoc that calls `str.replace(` and contains the literal `"."` is denied as a self-promotion write to `.`).
  - Adding `ruff format --check` to `make verify`, or reformatting existing files.
  - New language stacks, new `bootstrap.sh` wizard rows, or changes to companion plugins.
  - Phases 3 through 6 of the roadmap.

---

## 5. Open Questions & Assumptions

1. **Assumption**: The maintainer cuts a tagged release (`make release-push VERSION=vX.Y.Z`) right after Phase 2 merges, so `releases/latest` hosts `bootstrap.sh` and `SHA256SUMS` before downstream repositories use the new default updater URL.
2. **Assumption**: Branch protection on `main` either requires none of the 4 current workflow check names, or the maintainer updates required checks after merge. In particular, the PR-time check `Run AI Instruction Evals` disappears, because evals then run inside the `verify` job. Downstream bootstrapped repositories keep their `Docs & SDLC Gates (zero-dependency)` and `Verify Review Policies & Harness` check names, but lose the retired `Run AI Instruction Evals` check, which `docs/RELEASES.md` documents as a migration note.
3. **Assumption**: The Phase 2 PR opens only after the Phase 1 PR merges into `main`, so its base is `main` and both diffs stay reviewable.
4. **Assumption**: `actions/setup-python` continues to provide Python 3.9 on `ubuntu-latest` for the compatibility job.

---

## 6. Approval & Handover

- **Product Owner Review**: [x] Approved by maintainer on 2026-12-04 (Phase 2 kickoff, Option B: stacked locally on Phase 1 `d023aca`)
- **Ready for Stage 2a (Spec)**: `docs/specs/2026-12-04-bootstrap-packer-and-fast-ci-design.md`
