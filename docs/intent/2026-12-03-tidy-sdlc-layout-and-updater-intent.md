---
slug: tidy-sdlc-layout-and-updater
kind: intent
status: accepted
---

# Intent: Tidy Bootstrapped SDLC Layout, Safe Repository Updater, and Optional Companion Plugin Convention

**Author**: Product Owner / Architect Agent  
**Date**: 2026-12-03  
**Status**: Accepted  
**Target Milestone**: PR #1 (Foundation before EGM 3-layer hybrid integration in PR #2)

---

## 1. Problem Statement

- **Current State**:
  1. `bootstrap.sh` (`scripts/bootstrap.sh`) drops 12 to 13 visible governance files directly into a target project's root (`sdlc-guard.json`, `sdlc-surface.json`, `boundaries.json`, `bands.yaml`, optional `live-suites.json`, `REVIEW.md`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `DSH.md`, `CODEX.md`, `Makefile`, `README.md`) plus populates `scripts/` with 14 to 18 SDLC automation scripts.
  2. Target repositories receive all 6 tool directive sets unconditionally even when a team uses only Antigravity and Claude Code.
  3. No built-in reminder or canonical registry exists for optional companion plugins such as Elephant-Goldfish Model (EGM) or CodeGraph, so teams miss optional accelerators unless documented piecemeal.
  4. Once a project has been bootstrapped via `bootstrap.sh`, there is no safe incremental updater (`--update` / `make update-sdlc`). Re-running `bootstrap.sh --force` overwrites customized root configs and project files instead of backing up, diffing, or respecting local edits.
- **User Pain / Friction**:
  - Root directory clutter discourages adopting `project-start` in clean application repos and blurs the boundary between project source scripts (`scripts/`) and installed SDLC tooling.
  - Teams on older bootstrapped repos cannot pull upstream SDLC bug fixes, guard improvements, or template updates without manual copy-paste or risking accidental overrides of `sdlc-guard.json`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `Makefile`, or `docs/REVIEW.md`.
  - Without a standardized "Optional Companion Plugins" convention, each external integration risks bespoke one-off reminders or unwanted vendoring.
- **Impact & Urgency**:
  - Must land first as PR #1 so the subsequent EGM integration PR (#2) can rely on `.sdlc/` layout cleanliness, safe updater support for existing adopters, and the standard Optional Companion Plugins registry and post-install banner pattern.

---

## 2. Proposed Outcome

1. **Tidy Bootstrapped Root & Dual-Layout Support**:
   - Consolidate bootstrapped SDLC configs and scripts inside `.sdlc/` (`.sdlc/guard.json`, `.sdlc/surface.json`, `.sdlc/boundaries.json`, `.sdlc/bands.yaml`, optional `.sdlc/live-suites.json`, `.sdlc/scripts/*`, `.sdlc/manifest.json`, gitignored `.sdlc/.backup/`) and place `REVIEW.md` at `docs/REVIEW.md`.
   - Reduce fresh target repository root to 5 visible files (`README.md`, `Makefile`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) while keeping `scripts/` clean and available for application code.
   - Default directives to Antigravity and Claude Code, with opt-in `--tools=<codex,dsh,cursor,copilot|all>` selection.
   - Keep automatic fallback resolution across all repo Python and Bash SDLC gates (`.sdlc/` first, root fallback second) so existing legacy root-layout repositories and `project-start` itself remain 100% compatible without breaking changes.
2. **Safe Repository Updater (`bootstrap.sh --update` + `make update-sdlc`)**:
   - Provide `bootstrap.sh --update` (working identically via remote `curl | bash` or local `bootstrap.sh`) alongside a thin managed wrapper `.sdlc/scripts/update-sdlc.sh` and `make update-sdlc` target.
   - Track installed file baselines in `.sdlc/manifest.json` (SHA-256 hashes, layout type, enabled `--tools`, version), distinguish `managed` SDLC engine files from `user-owned` files, create pre-update backups in `.sdlc/.backup/<UTC-timestamp>/`, warn and skip locally modified `managed` files and all `user-owned` files by default, surface JSON missing-key upgrade hints, preserve legacy root paths during `--update`, and support `--dry-run`, `--interactive` (`[y/N/d]`), and `--force` (`managed` files only).
3. **Reusable Optional Companion Plugins Convention**:
   - Establish a single source of truth at `docs/references/companion-plugins.md` (seeded with EGM `google/elephant-goldfish-model` and CodeGraph `colbymchenry/codegraph`), codify the default reminder standard in `docs/specs/README.md`, and surface optional companion plugin install hints cleanly in `bootstrap.sh` completion output and scaffolded `README.md`.

---

## 3. Affected Users & Systems

- **Target Personas / Users**: Tech leads, repository maintainers, and coding agents bootstrapping new repositories or upgrading existing `project-start`-scaffolded repos.
- **Affected Systems / Services**:
  - `bootstrap.sh` and `scripts/bootstrap.sh` (CLI flags, tidy `.sdlc/` emitter, manifest generator, `--update` engine, companion plugins banner).
  - SDLC enforcement & verification scripts under `scripts/` (`agent_guard.py`, `check_docs_chain.py`, `generate_docs_index.py`, `check_agents_md.py`, `check_feature_map.py`, `check_boundaries.py`, `verify_live_receipt.py`, `check-control-bands.py`, `check_affected_tests.py`, `audit_eval_integrity.py`, `validate_eval_graders.py`, `verify.sh`, `check-artifacts.sh`, `install-hooks.sh`, `new-intent.sh`) plus `evals/run_evals.py`.
  - Git hooks (`.githooks/pre-commit`), CI workflow triggers, `docs/specs/README.md`, `docs/references/companion-plugins.md`, `docs/FEATURE-MAP.md`, and automated unit/integration tests.
- **Third-Party Dependencies**: Pure Python 3.14 stdlib and POSIX/Bash utilities (`shasum`/`sha256sum`, `diff`, `cmp`, `git`, `curl`) already available in standard developer and CI environments; optional external plugins remain strictly decoupled.

---

## 4. Constraints & Boundaries

- **Security & Privacy**:
  - No automatic execution or downloading of third-party plugins during `bootstrap.sh` install or `--update`; companion reminders are informational text only.
  - Pre-update backups under `.sdlc/.backup/` must never corrupt or overwrite unmodified user working files; `--force` must never blindly overwrite `user-owned` configuration or directive files (`README.md`, `Makefile`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.sdlc/guard.json`, `.sdlc/surface.json`, `.sdlc/boundaries.json`, `.sdlc/bands.yaml`, `.sdlc/live-suites.json`).
  - Zero raw workstation home-directory paths or secrets in docs, scripts, or manifests.
- **Performance**: `--update --dry-run` and `make verify` must remain fast and self-contained offline when given a local `bootstrap.sh` or `--from` path.
- **Backward Compatibility**:
  - `project-start` itself retains its root-level `scripts/`, `sdlc-guard.json`, `sdlc-surface.json`, `boundaries.json`, `bands.yaml`, and `REVIEW.md` in PR #1 to avoid noisy churn and protect internal tests.
  - Existing bootstrapped repositories using the legacy root layout must continue passing `make verify`, `make eval`, and `agent_guard.py`, and `--update` on legacy repos must preserve legacy paths unless explicitly migrated in a future feature.
  - `bootstrap.sh` and `scripts/bootstrap.sh` remain byte-identical (`cmp -s`).
- **Out of Scope**:
  - Migrating `project-start`'s own source repository layout into `.sdlc/`.
  - Automatic or interactive `--migrate-layout` conversion from legacy root layout to `.sdlc/`.
  - Vendoring EGM plugin skills/agents or implementing EGM's 3-layer integration features (deferred to PR #2).

---

## 5. Open Questions & Assumptions

All user design decisions (A1 to A5) were finalized during intake interview prior to Stage 2 drafting:
1. **A1 (Layout Scope)**: Consolidate SDLC configs (`guard.json`, `surface.json`, `boundaries.json`, `bands.yaml`, `live-suites.json`), SDLC scripts (`.sdlc/scripts/`), manifest/backup metadata (`.sdlc/manifest.json`, `.sdlc/.backup/`) inside `.sdlc/`, move `REVIEW.md` to `docs/REVIEW.md`, and keep full root fallback compatibility across all SDLC scripts.
2. **A2 (`--tools` Default)**: Fresh `bootstrap.sh` installs generate Antigravity (`AGENTS.md`, `GEMINI.md`, `.gemini/`, `.agents/`) and Claude Code (`CLAUDE.md`, `.claude/`) by default; `--tools=<codex,dsh,cursor,copilot|all>` adds optional directive sets.
3. **A3 (Updater UX)**: Ship `bootstrap.sh --update` (working via `curl | bash` or local script) plus thin `.sdlc/scripts/update-sdlc.sh` / `make update-sdlc` wrapper with `--dry-run`, `--interactive`, `--force` (managed-only), `.sdlc/manifest.json`, and `.sdlc/.backup/<timestamp>/`.
4. **A4 (PR Ordering)**: Ship PR #1 (`feat/tidy-sdlc-layout-and-updater`) first; rebase and complete PR #2 (`feat/egm-sdlc-integration`, with EGM actively enabled in `project-start`) second.
5. **A5 (EGM Default)**: Confirm `enforce_plan_file_boundary: false` default for PR #2.

---

## 6. Approval & Handover

- **Product Owner Review**: [x] Accepted by User (Decisions A1-A5 confirmed on 2026-12-03)
- **Ready for Stage 2 (Design)**: [`docs/specs/2026-12-03-tidy-sdlc-layout-and-updater-design.md`](../specs/2026-12-03-tidy-sdlc-layout-and-updater-design.md)
