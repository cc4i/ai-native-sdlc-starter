---
slug: brownfield-adopt-and-updater-safety
kind: intent
status: accepted
---

# Intent: Brownfield Adopt and Updater Safety

**Author**: Maintainer (request) / Product Owner Agent (draft)  
**Date**: 2026-12-06  
**Target Milestone**: v1.2-brownfield-adoption  

---

## 1. Problem Statement

- **Current State**: Applying `bootstrap.sh --update` to an existing brownfield, polyglot repository that already maintains custom SDLC tooling (such as CodaHive) triggers five blocking failures, compounded by a sixth maintainability blocker in `bootstrap.sh` itself:
  1. Skills and custom verifier agents are moved into or removed around `.agents/` even when `.agents/` is gitignored, making tracked skills untracked and breaking CI and fresh clones with dangling `.claude/skills` and `.claude/agents` symlinks, while custom `.claude/agents/verifier.md` is deleted without checking whether it was an unmodified upstream copy.
  2. Local git commits fail immediately because git hook configuration is switched to `.githooks` unconditionally before verifying that docs-chain checks pass on historical artifacts (inherited upstream-import commit stamps, pre-feature-map plans, and specs written before Mermaid and Alternatives rules).
  3. Generated CI fails 100% of PRs across docs-chain violations, hardcoded directive word-count and case rules, incompatible docs-index output, and a workstation home-path scan across historical `docs/` artifacts.
  4. On case-insensitive filesystems (macOS APFS), lowercase `agents.md` and symlinks (`CLAUDE.md -> agents.md`, `GEMINI.md -> agents.md`) are rewritten in place with `.sdlc/scripts/` paths that do not match the repository's actual script locations, and required symlinks are flagged for removal.
  5. Polyglot monorepos (for example, repositories containing both Node/TypeScript and Python workspaces) are misclassified as a single stack, generating incomplete build/verification tooling and a duplicate `.sdlc/scripts/` shadow toolchain alongside custom `scripts/`, even when `--keep-layout` is passed (because unmanaged repositories lack an existing guard config and fall through to the tidy layout).
  6. `bootstrap.sh` has grown to 20,577 lines (836 KB), and `scripts/bootstrap/template.sh` (3,407 lines) embeds 1,938 lines of untyped inline Python inside Bash heredocs that bypass linting, static typechecking, and fast unit tests, making `--adopt` and updater hardening risky to maintain.
- **User Pain / Friction**: Teams with existing production repositories or bespoke SDLC conventions cannot safely adopt `project-start` incrementally; running `--update` leaves local commits, PR CI, agent skills, and root directives broken and requires manual rollback. Meanwhile, maintainers face slow, fragile edits inside a 20K-line generated shell file.
- **Impact & Urgency**: High. Real-world adoption beyond greenfield starters requires safe brownfield onboarding, strict protection against corrupting unmanaged or custom-SDLC repositories, and a maintainable modular engine for `bootstrap.sh`.

---

## 2. Proposed Outcome

- All bootstrap, inspect, wizard, emit, update, and adopt logic lives in modular Python 3.9+ standard-library modules covered by linting, typechecking, and fast unit tests, packed into a deterministic compressed self-extracting `bootstrap.sh` shim (thin Bash wrapper plus base64 zipapp, roughly 3x to 5x smaller) that preserves `curl | bash`, `update-sdlc.sh`, `SHA256SUMS`, offline use, and SSOT version parity.
- `--update` refuses repositories with no `project-start` provenance and directs users to brownfield adoption, preventing accidental corruption.
- Updating or adopting never moves tracked files into a gitignored `.agents/` directory, never deletes customized agents or skills without explicit consent, never corrupts lowercase directives or follows symlinks on case-insensitive filesystems, and never rewrites script paths for scripts that were not moved.
- Existing repositories adopt enforcement gates forward-only from a ratcheted baseline (supporting pre-existing historical docs, inherited upstream-import commit stamps, pre-feature-map plans, configurable directive word ceilings, and PR-scoped home-path checks for `docs/`) so Day-1 commits and CI stay green without editing historical artifacts.
- A first-class brownfield `--adopt` mode provides a read-only preflight conflict audit, auto-computed ratcheted baseline configuration, multi-stack / polyglot and bring-your-own-CI support, and non-overlapping adoption options so no split-brain duplicate toolchain is installed.
- Git hooks are activated only when docs-chain verification passes (or when explicitly requested), never trapping a developer with broken local commits.
- An agent-guided `adopt-sdlc` skill pairs with the deterministic audit report to guide teams through semantic convergence of custom scripts, hooks, directives, and CI in a single reviewed PR.
- Automated end-to-end regression tests cover zipapp parity, Python 3.9 compatibility, and brownfield, polyglot, case-insensitive, gitignored-`.agents/`, and foreign-SDLC repository layouts.

---

## 3. Affected Users & Systems

- **Target Personas / Users**: Maintainers onboarding existing brownfield or polyglot repositories onto the AI-Native SDLC; `project-start` maintainers evolving `bootstrap.sh`; developers running local git hooks, `make verify`, and PR CI; coding agents assisting with repository SDLC migration.
- **Affected Systems / Services**: Standalone bootstrap/update CLI, bootstrap packer and release SSOT parity checks, docs-chain and directive validation gates, CI workflow and verification scaffolds, workspace health diagnostics, repository skills catalog, and unit/parity/py39/integration test suites.
- **Third-Party Dependencies**: None (standard POSIX/Bash 3.2+ and Python 3.9+ standard library).

---

## 4. Constraints & Boundaries

- **Security & Privacy**: Zero external network calls during preflight audit, packing, or adoption; zero absolute workstation home paths anywhere in tracked docs or templates; every modified or removed file backed up before mutation; `--dry-run` and audit mode must perform strictly zero filesystem or git-config writes.
- **Performance**: Deterministic zipapp packing completes cleanly in `make verify`, fast unit tests execute directly against engine modules in under one second, and preflight audit runs locally in seconds without installing language toolchains.
- **Backward Compatibility**: Existing greenfield scaffolding and same-origin `--update` workflows (clean, customized, legacy-to-tidy, `--keep-layout`, `--dry-run`, `--interactive`, `--force`, idempotent re-runs), `curl | bash`, `update-sdlc.sh`, `SHA256SUMS`, release SSOT version parity, reproducible zipapp packaging, `.gitattributes` diff hygiene, `refresh-corpus` compatibility across both historical heredoc commits and new zipapp commits, Python 3.9+ standard-library compatibility, macOS Bash 3.2, and APFS case-insensitivity must all remain intact.
- **Out of Scope**: Building a standalone regex auto-merger that automatically merges arbitrary custom guards, custom CI workflows, or forked SDLC scripts; integrating `ai-sdlc init|update|adopt` into the `ai_sdlc` CLI package; replacing tracked `bootstrap.sh` with a network-only stub; directly modifying external repositories (such as CodaHive) as part of this `project-start` initiative; rewriting historical shipped plans or reports in target repositories.

---

## 5. Open Questions & Assumptions

1. **Phased implementation assumption**: Option A (Python bootstrap engine extraction and deterministic base64 zipapp packer) is Phase 1 of this initiative, followed by updater safety / ratcheted gates and `--adopt` / polyglot / `adopt-sdlc` inside the same spec and initiative.
2. **Adoption defaults settled as Author-Decides proposals**: The three adoption behavior questions (polyglot and existing-CI `--no-ci` default, conditional hook activation default when docs-chain checks are not yet green, and selective `--components` adoption for foreign-SDLC repositories) are resolved as Author-Decides defaults in the Stage 2a spec for human review at spec sign-off.

---

## 6. Approval & Handover

- **Product Owner Review**: [x] Accepted by maintainer on 2026-12-06 ("yes go ahead" / "go ahead, include it inside the same initiative")
- **Ready for Stage 2a (Spec)**: `docs/specs/2026-12-06-brownfield-adopt-and-updater-safety-design.md`
