---
slug: stack-native-scaffolds-and-dx
kind: intent
status: accepted
date: 2026-12-04
owner: product-owner
---

# Intent: Stack-Native Scaffolds and Developer Experience

## 1. Problem Statement

Teams adopting `project-start` across non-Python stacks and maintainers operating inside the starter repository itself hit six verified developer-experience and quality-gate gaps as of base commit `21238de`:

1. **Python-biased downstream scaffolds and missing `clean` target**: The bootstrap installer already auto-detects `python`, `typescript`, `go`, `rust`, and `generic` projects, yet emits the same generic `Makefile`, `verify.sh`, and `sdlc-ci.yml` for every stack. As a result, TypeScript, Go, and Rust projects receive a Python `unittest` / `py_compile` / `node -c` scaffold instead of native build, lint, test, and format targets. In addition, the bootstrapped `Makefile` lists `clean` in `.PHONY` without defining a `clean:` target, while the root starter `Makefile` defines a shallow `clean:` target that omits nested caches and removes `.venv`.
2. **Hardcoded affected-test discovery**: Change-scoped test selection works only for `src/` layouts and assumes `uv` and `pytest` are installed, leaving multi-directory repositories, root-level script changes, and `uv`-free environments without targeted test runs.
3. **Warning-only shortcut scan limited to `src/`**: The current `TODO` / `FIXME` check in verification only emits warnings across `src/`, letting new stubs enter other tracked code paths silently while risking false positives if upgraded directly without comment-vs-literal separation.
4. **Unwired static type ratchet**: A regression-ratchet helper exists in the repository, yet static type checking is absent from project dev dependencies, local verification, and CI, leaving type regressions untracked.
5. **No single-command workspace health diagnostic**: Contributors and agents lack a read-only diagnostic command that checks repository hooks, toolchain prerequisites, governance consistency, and bootstrap parity in one pass.
6. **Missing standard repository hygiene files**: The starter repository lacks standard open-source and collaborative governance metadata (`LICENSE`, `SECURITY.md`, `CODEOWNERS`, and `.editorconfig`), leaving licensing, vulnerability disclosure, ownership routing, and cross-editor formatting conventions unstated.

## 2. Desired Outcome & Success Criteria

1. Bootstrapping a new or existing project in any supported stack (`python`, `typescript`, `go`, `rust`, or `generic`) produces stack-appropriate build/test/lint/format/clean automation and CI workflows, succeeds cleanly on both freshly initialized skeletons and populated projects, rejects invalid stack names explicitly, and safely preserves or upgrades managed/user-owned files under `--update`.
2. Both the starter `Makefile` and every bootstrapped `Makefile` provide working, non-destructive `clean` targets alongside existing workflow targets.
3. Affected-test discovery resolves configured code paths across supported repository layouts and runs Python tests with a standard-library fallback when third-party test runners are absent.
4. Verification fails cleanly when newly added lines in changed code introduce untracked `TODO` or `FIXME` markers, while avoiding false positives on documentation, test suites, pre-existing lines, string literals/regex definitions, and shallow git checkouts, and supporting explicit documented opt-out.
5. Static type checking runs in root development and CI verification via a baseline regression ratchet so new type errors cannot enter silently while legacy errors are tracked explicitly.
6. Maintainers and downstream repositories can run a single read-only diagnostic command (`make doctor`) with human-readable and machine-readable JSON output to verify workspace readiness without modifying files.
7. The starter repository includes `LICENSE`, `SECURITY.md`, `CODEOWNERS`, and `.editorconfig`, with clear boundaries on which hygiene files remain starter-only versus which ship to downstream repositories.

## 3. Scope

### In Scope

- Stack-native downstream templates (`python`, `typescript`, `go`, `rust`, `generic`) for `Makefile`, `verify.sh`, and `sdlc-ci.yml`, plus `--stack` validation and `--update` migration semantics.
- Working `clean` targets in both root and bootstrapped `Makefile` definitions.
- Generalization of affected-test discovery to configured `code_prefixes` / multi-stack trees with a Python standard-library `unittest` fallback.
- Diff-scoped `TODO` / `FIXME` enforcement in root and bootstrapped verification, including opt-out and shallow-history fallback behavior.
- Adding static type checking to root project dev dependencies, CI verification, and root verification using a generated baseline ratchet file.
- A read-only, single-command repository diagnostic utility (`make doctor`) with optional JSON output, distributed to downstream repositories as well.
- Standard repository hygiene files (`LICENSE`, `SECURITY.md`, `CODEOWNERS`, and `.editorconfig`) with explicit starter vs downstream ownership rules.

### Out of Scope

- Deep semantic refactoring of existing domain code solely to resolve pre-existing type errors (`mypy` baseline ratchet isolates legacy counts).
- Package publishing to PyPI, npm, crates.io, or container registries.
- Automatic installation or mutation of missing local developer tools by `make doctor`.
- Adding language stacks beyond `python`, `typescript`, `go`, `rust`, and `generic`.
- Rewriting control-band metrics, PR review LLM prompts, or Phase 1–3 taxonomy rules.

## 4. Constraints & Assumptions

- **Stacked Base**: Built locally on top of `feat/skills-agents-and-taxonomy-v2` (`21238de`) where Phases 1–3 are shipped locally and unpushed, and `enable_stop_gate` is active.
- **Zero-Dependency SDLC Core & Python 3.9+ Portability**: All governance/diagnostic scripts and downstream helpers must remain Python 3.9+ standard-library compatible so downstream CI (`compat-py39`) runs without third-party dependencies. Core starter application code targets Python 3.14.
- **Dual-Layout Preservation**: Downstream tooling and verification must continue supporting both tidy (`.sdlc/`) and legacy root layouts.
- **Clean Fresh Bootstraps**: Newly bootstrapped repositories without application manifests yet (`package.json`, `go.mod`, `Cargo.toml`, `pyproject.toml`) must still pass verification immediately, and tidy non-hidden root directory cleanliness invariants must hold.
- **Offline Type Baseline Measurement**: Static type checker packages are not installed in the base environment at `21238de`; initial baseline counts are captured during Stage 3 build setup before wiring CI enforcement.

## 5. Acceptance

- **Intent Status**: `accepted` (captured for Phase 4 architecture specification).
- **Next Stage**: Stage 2a draft specification (`docs/specs/2026-12-04-stack-native-scaffolds-and-dx-design.md`) leaving zero architectural or interface decisions unresolved.
