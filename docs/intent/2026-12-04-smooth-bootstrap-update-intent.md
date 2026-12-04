---
slug: smooth-bootstrap-update
kind: intent
status: accepted
---

# Intent: Hardened Legacy-to-Tidy & Customized-Repo `bootstrap.sh --update` Migration

**Author**: Maintainer (request) / Product Owner Agent (draft)  
**Date**: 2026-12-04  
**Status**: Accepted  
**Target Milestone**: v2.2.2  

---

## 1. Problem Statement

- **Current State**: Running `bootstrap.sh --update` (v2.0.0) on existing repositories migrates legacy root files (`scripts/`, `sdlc-*.json`, `boundaries.json`, `bands.yaml`, `live-suites.json`, `REVIEW.md`) into `.sdlc/` and `docs/REVIEW.md`, and replaces `.gemini/` and `.claude/commands/` with `.agents/`. A production incident and a subsequent full audit across 9 past releases and `dinosaur-game` verified 15 migration gaps:
  1. Moving locally customized or template-cloned scripts from `scripts/` to `.sdlc/scripts/` while leaving them `WARN+SKIP (modified)` breaks single-parent root resolution (`ROOT_DIR=..`, `Path(__file__).resolve().parent.parent`), breaks old config/directory checks (`.gemini/skills`, `.gemini/agents`, `bands.yaml`, `sdlc-surface.json`), and causes a silent false-green bug in customized `verify.sh` where `cd .sdlc` skips `tests/` and `src/`.
  2. Clean, unmodified pre-manifest repos with `--with-eval-integrity` or `--with-live-gate` break immediately after `--update`: `evals/manifest.json` stays `WARN+SKIP` with `.gemini/` in `scan_dirs` (failing `agent_surfaces.py` Rule 8), `.sdlc/live-suites.json` keeps `scripts/check_docs_chain.py` and `scripts/*.py` (breaking `--mint`), and `.sdlc/surface.json` keeps `"scripts/"` and `"sdlc-guard.json"`.
  3. Any repository with a customized `.gitignore` fails `make verify` with 4 `agent_surfaces.py` violations (Rules 2 and 8 on `.claude/skills`, `.claude/agents`, and `.claude/commands`) and leaves `.sdlc/.backup/` untracked.
  4. Pre-manifest repositories (created before `--tools` existed) unconditionally contain `DSH.md`, `CODEX.md`, `.cursorrules`, and `.github/copilot-instructions.md`; `--update` without `--tools` detects all 6 tools, keeps untouched `DSH.md`, and creates 8 unused adapter files under `.codex/agents/` and `.github/agents/`.
  5. Customized `.githooks/pre-commit`, `.github/workflows/{artifact-integrity,ai-evals,ai-pr-review}.yml`, `evals/{run_evals.py,eval-config.json,README.md}`, `AGENTS.md`, `CLAUDE.md`, `README.md`, and `Makefile` are omitted from layout and retired-surface path migration.
  6. Older releases missing `docs/reviews/` fail `check-artifacts.sh`; pre-YAML numbered repos fail `check_docs_chain.py` when a new `.sdlc/guard.json` or `sdlc-guard.json` defaults to `legacy_max_number: -1`; untouched `.claude/settings.json` and `.agents/hooks.json` never auto-upgrade when upstream hook configs evolve; `update-sdlc.sh` rejects `--with-eval-integrity`, `--with-live-gate`, `--stack=*`, and `--name=*`; non-empty custom `core.hooksPath` (such as `.husky`) is silently overwritten; wizard tool changes leave migration preview counts stale; `RELEASE_CORPUS_B64` is missing hashes; and repos already broken by v2.0.0 `--update` do not self-heal on re-run.
- **User Pain / Friction**: Teams upgrading existing repositories via `bootstrap.sh --update` or `make update-sdlc` face immediate `make verify`, `make audit`, `make eval`, CI, and git hook failures requiring manual repair across scripts, configs, hooks, workflows, and directives.
- **Impact & Urgency**: High. Every pre-v2.0.0 repository and any repo with local edits to `.gitignore`, scripts, hooks, CI, or evals hits broken state on update.

---

## 2. Proposed Outcome

- Running `bootstrap.sh --update` (or `make update-sdlc`) from any past release — clean or customized, pre-manifest or tidy, with or without `--with-eval-integrity` / `--with-live-gate` — completes without breaking `make verify`, `make audit`, `make eval`, `make check-bands`, or `verify_live_receipt.py --mint`.
- Customized scripts moved to `.sdlc/scripts/` preserve user edits while safely migrating root resolution, config lookups, and `.agents/` directory checks (syntax-verified before write).
- Untouched pre-manifest optional tool files (`DSH.md`, `CODEX.md`, `.cursorrules`, `.github/copilot-instructions.md`) are pruned by default rather than auto-enabling unused harnesses; explicitly selected or customized tools are preserved.
- Re-running `bootstrap.sh --update` is strictly idempotent (zero changes on clean second run) and self-heals repos already migrated by an earlier v2.0.0 `--update`.

---

## 3. Affected Users & Systems

- **Target Personas / Users**: Repository maintainers upgrading existing SDLC-managed or template-cloned repos; developers running `make update-sdlc`, `make verify`, `make eval`, and CI gates.
- **Affected Systems / Services**: `bootstrap.sh`, `scripts/bootstrap.sh`, `scripts/update-sdlc.sh`, `tests/integration/test_bootstrap_e2e.py`, `tests/unit/test_bootstrap_cli.py`, `docs/FEATURE-MAP.md`.
- **Third-Party Dependencies**: None (pure Bash 3.2+ and Python 3.14 stdlib).

---

## 4. Constraints & Boundaries

- **Security & Privacy**: Zero external network calls during update logic (except `update-sdlc.sh` default fetch when no `--from` is provided); zero workstation paths or secrets; all modified or removed files backed up under `.sdlc/.backup/<UTC-timestamp>/` before any mutation.
- **Backward Compatibility**: Never overwrite user-authored customizations silently; preserve `--keep-layout`, `--dry-run` (strictly zero disk writes), `--interactive`, and `--force` (`managed` files only) contracts; keep `bootstrap.sh` and `scripts/bootstrap.sh` byte-identical; remain compatible with macOS Bash 3.2.
- **Out of Scope**: Auto-rewriting arbitrary non-SDLC application scripts in `scripts/`; automatically merging arbitrary prose conflicts in customized `CLAUDE.md`/`AGENTS.md`/`README.md` beyond deterministic path/surface rewrites; migrating `project-start` itself into `.sdlc/`.

---

## 5. Open Questions & Assumptions

1. **Assumption**: All 15 audited findings are in scope for this single release branched off `main`.
2. **Assumption**: For customized files whose deterministic syntax check (`bash -n`, `ast.parse`, `json.loads`) fails after a planned rewrite, the updater keeps the pre-rewrite file untouched and emits a `[MANUAL MIGRATION]` item rather than writing invalid syntax.

---

## 6. Approval & Handover

- **Product Owner Review**: [x] Approved by maintainer on 2026-12-04 ("based on main branch, start to fix")
- **Ready for Stage 2a (Spec)**: `docs/specs/2026-12-04-smooth-bootstrap-update-design.md`
