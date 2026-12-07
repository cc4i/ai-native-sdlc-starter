---
slug: adopt-foreign-sdlc-polish
kind: intent
status: accepted
---

# Intent: Foreign-SDLC Adoption Polish and Surface Consolidation

**Author**: Maintainer (post-audit review) / Product Owner Agent (draft)  
**Date**: 2026-12-07  
**Target Milestone**: v1.2-brownfield-adoption-polish  

---

## 1. Problem Statement

- **Current State**: Following delivery of `docs/intent/2026-12-06-brownfield-adopt-and-updater-safety-intent.md`, post-adoption validation of `bootstrap.sh --adopt` (particularly `--components=baseline,surfaces` without `gates`) against real foreign-SDLC repositories (repositories maintaining custom `scripts/check_docs_chain.py`, `_agents/`, and `.claude/hooks/guard.py`) revealed four remaining compatibility, duplication, and configuration accuracy gaps:
  1. **`00-ROADMAP.md` compatibility and citation breakage**: Adoption emits `docs/plans/00-ROADMAP.md` (which carries no YAML front matter) even when `gates` is excluded and the repository's custom `scripts/check_docs_chain.py` does not exempt `00-ROADMAP.md`. Simultaneously, `.agents/agents/product-owner.md` cites `docs/plans/00-ROADMAP.md` by path, which causes custom `_CITATION` checks to fail whenever `docs/plans/00-ROADMAP.md` is absent or omitted.
  2. **Antigravity/Jetski hook double-firing and cwd-fragile `Stop` hook wiring**: When `gates` is excluded, adoption still generates `.agents/hooks.json` even when `_agents/hooks.json` already exists, causing Antigravity/Jetski to fire hooks twice. When `_agents/hooks.json` is absent and `.claude/hooks/guard.py` exists, generated `.agents/hooks.json` invokes `../.claude/hooks/guard.py` (which fails if the harness runs hooks from the repository root rather than `.agents/`) and triggers both `PreToolUse` and `Stop` against a custom guard designed only for `PreToolUse`.
  3. **Fragmented `.claude/` vs. `.agents/` surfaces and missing replacement/retention classification**: In foreign-SDLC repositories with physical `.claude/skills/` and `.claude/agents/` directories, `_agents/rules/*`, and `_agents/skills.json` / `_agents/agents.json`, adoption leaves physical `.claude/` directories split from `.agents/`, preserves stale catalog-named files instead of replacing them, lacks an explicit policy separating bespoke domain items from catalog and retired SDLC-pipeline items, and leaves redundant `_agents/*.json` pointers that cause double-loading alongside `.agents/`.
  4. **Dormant `.sdlc/guard.json` and missing guard parity**: `inspect_repo.py` does not inspect `.claude/hooks/guard.py` (`PROTECTED`, `EM_DASH`, `_COAUTHOR`, `LIVE_RECEIPT_REL`), so `auto_baseline_guard` defaults `protected_paths`, `forbid_em_dash`, `forbid_coauthored_by`, and `enable_live_receipt_gate` inaccurately (`[]`/`false`). Moreover, adoption writes an active `.sdlc/guard.json` at the repository root even when `gates` is excluded and `.claude/hooks/guard.py` remains the live enforcement guard, creating a dormant configuration file that misleads maintainers.
- **User Pain / Friction**: Teams onboarding foreign-SDLC repositories onto `project-start` surfaces still face broken post-adopt docs-chain runs, duplicate or misfiring agent hooks, split skill/agent visibility across Claude Code and Antigravity/Jetski, manual risk around deleting vs. retaining bespoke domain customizations, and a misleading dormant guard config at repo root.
- **Impact & Urgency**: High. Addressing these four post-audit gaps completes zero-friction `--adopt` onboarding for custom-SDLC repositories without compromising bespoke domain rules, skills, or agents.

---

## 2. Proposed Outcome

- **1. `00-ROADMAP.md` compatibility and citation hygiene**:
  - When `gates` is excluded and a custom `scripts/check_docs_chain.py` does not exempt `00-ROADMAP.md`, `--adopt` skips emitting `docs/plans/00-ROADMAP.md` at the repository path and saves the upstream copy under `.sdlc/.backup/<UTC>/upstream/docs/plans/00-ROADMAP.md` with a clear advisory.
  - `.agents/agents/product-owner.md` references `00-ROADMAP.md` by bare filename (instead of `docs/plans/00-ROADMAP.md`) so custom `_CITATION` checks pass cleanly when `docs/plans/00-ROADMAP.md` is absent.
- **2. Hook deduplication and cwd-safe `.agents/hooks.json` wiring**:
  - When `_agents/hooks.json` already exists, `--adopt` skips emitting `.agents/hooks.json` (saving the upstream copy under `.sdlc/.backup/<UTC>/upstream/` and surfacing an advisory/conflict) to eliminate Antigravity/Jetski double-firing.
  - When `_agents/hooks.json` is absent, `gates` is excluded, and `.claude/hooks/guard.py` exists, `--adopt` emits a cwd-safe command (`if [ -f .claude/hooks/guard.py ]; then python3 .claude/hooks/guard.py; else python3 ../.claude/hooks/guard.py; fi`) on `PreToolUse` only, dropping the `Stop` hook entry.
- **3. Unified `.claude/` -> `.agents/` surface consolidation and replacement/retention policy**:
  - **Same-named catalog skills** (matching `CATALOG_SKILLS`, for example `tdd`): back up existing copies to `.sdlc/.backup/<UTC>/` and replace them directly with upstream `project-start` skills (no manual merge).
  - **Bespoke skills and bespoke rules**: keep non-catalog skills under `.claude/skills/` (for example `admin-authorization`, `digital-person-identity`, `modular-foundation-boundaries`, `voice-pipeline`) intact by moving them into `.agents/skills/`, and keep bespoke rules under `_agents/rules/*` (for example `modular-foundation-boundaries.md`, `no-fake-code-or-eval.md`) untouched.
  - **Same-named catalog agents** (matching `CATALOG_AGENTS`, for example `verifier.md`): back up existing copies to `.sdlc/.backup/<UTC>/` and replace them directly with upstream `project-start` agents.
  - **Different-named agents**: classify non-catalog agents by whether they relate to the SDLC pipeline or are bespoke domain agents. Remove known retired SDLC-pipeline agents (with backup to `.sdlc/.backup/<UTC>/`), keep non-SDLC bespoke domain agents inside `.agents/agents/`, and flag ambiguous non-catalog agents in audit `conflicts` and `/adopt-sdlc` so the adopting agent verifies SDLC pipeline overlap without accidentally deleting bespoke domain agents.
  - **Symlink consolidation and redundant pointer retirement**: once `ensure_agents_unignored` passes `git check-ignore -q`, replace physical `.claude/skills` and `.claude/agents` directories with symlinks `../.agents/skills` and `../.agents/agents`, and back up plus retire redundant `_agents/skills.json` / `_agents/agents.json` entries pointing solely to `.claude/{skills,agents}` so Claude Code sees all 11 catalog skills, all 4 catalog agents, and all bespoke items while Antigravity/Jetski never double-loads.
- **4. Non-dormant, guard-parity `.sdlc/guard.json`**:
  - `inspect_repo.py` AST-inspects `.claude/hooks/guard.py` (`PROTECTED`, `EM_DASH`, `_COAUTHOR`, `LIVE_RECEIPT_REL`) so `auto_baseline_guard` inherits `protected_paths`, `forbid_em_dash`, `forbid_coauthored_by`, and `enable_live_receipt_gate` accurately.
  - When `gates` is excluded and `.claude/hooks/guard.py` is active, `--adopt` omits writing an active dormant `.sdlc/guard.json` at the repository root and saves it solely under `.sdlc/.backup/<UTC>/upstream/.sdlc/guard.json` as reference until `gates` is adopted, while `--adopt --audit --json` continues to emit the complete `auto_baseline_guard`.

---

## 3. Affected Users & Systems

- **Target Personas / Users**: Maintainers adopting `project-start` surfaces into foreign-SDLC repositories; developers running Claude Code and Antigravity/Jetski against consolidated `.agents/` and `.claude/` directories; coding agents executing `/adopt-sdlc` and `--adopt --audit --json`.
- **Affected Systems / Services**: Bootstrap inspection engine (`inspect_repo.py`), brownfield adoption engine (`adopt.py`), surface/hook helpers (`update.py`, `emit.py`), upstream subagent definition (`.agents/agents/product-owner.md`), `adopt-sdlc` skill instructions, packed `bootstrap.sh` payload and corpus, and unit/integration test suites.
- **Third-Party Dependencies**: None (Python 3.9+ standard library, POSIX shell, and Git CLI).

---

## 4. Constraints & Boundaries

- **Security & Privacy**: Zero network calls during audit, AST inspection, or adoption; zero absolute machine-local home paths anywhere in tracked docs, templates, or generated artifacts; AST inspection of `.claude/hooks/guard.py` must be strictly read-only without importing or executing untrusted target repository code; every replaced, moved, removed, or retired file must be backed up under `.sdlc/.backup/<UTC>/` before mutation; `--adopt --audit` and `--dry-run` must perform zero filesystem or git-config writes.
- **Performance**: AST parsing of `.claude/hooks/guard.py`, `git check-ignore -q` checks, and surface consolidation complete locally in milliseconds and preserve fast `--audit` and `--adopt` execution.
- **Backward Compatibility**: Existing `init`, `--update` (clean, customized, legacy-to-tidy, `--keep-layout`, `--dry-run`, `--interactive`, `--force`, idempotency), and existing `--adopt` workflows for greenfield, standard brownfield, and polyglot repositories without foreign-SDLC hooks/rules remain fully preserved; updating `.agents/agents/product-owner.md` to reference `00-ROADMAP.md` by bare filename must keep all `project-start` `make verify`, `agent_surfaces.py check`, and `check_docs_chain.py` gates passing; `--adopt --audit --json` preserves the `sdlc-adopt-audit/v1` contract and always includes `auto_baseline_guard`.
- **Out of Scope**:
  - Deleting or automatically reconciling arbitrary unclassified domain scripts, custom CI workflows, or `_agents/rules/*` rule files without backup or explicit classification.
  - Auto-merging or rewriting Python logic inside `.claude/hooks/guard.py`, or automatically migrating a custom `guard.py` to `agent_guard.py`.
  - Removing `_agents/skills.json` or `_agents/agents.json` entries that reference custom directories outside `.claude/skills` and `.claude/agents`.
  - Replacing physical `.claude/skills` or `.claude/agents` directories with symlinks if `ensure_agents_unignored` fails `git check-ignore -q` verification.
  - Directly mutating external target repositories as part of this `project-start` initiative.

---

## 5. Open Questions & Assumptions

1. **Retired SDLC-pipeline agent identification**: Which specific non-catalog agent names or patterns qualify as known retired SDLC-pipeline agents for automatic backup-and-removal versus flagging as ambiguous non-catalog agents in audit `conflicts` for `/adopt-sdlc` verification?
2. **Mixed `_agents/skills.json` and `_agents/agents.json` entries**: When `_agents/skills.json` or `_agents/agents.json` contains both redundant `.claude/{skills,agents}` entries and distinct non-`.claude/` entries, should adoption back up and prune only the redundant `.claude/*` entries while retaining the rest, or retire the whole file only when no non-`.claude/` entries remain?
3. **AST fallback for dynamic constants in `.claude/hooks/guard.py`**: How should `inspect_repo.py` safely fall back (and whether to emit an audit advisory/conflict) when `PROTECTED`, `EM_DASH`, `_COAUTHOR`, or `LIVE_RECEIPT_REL` are computed dynamically instead of static literals?
4. **Custom `scripts/check_docs_chain.py` exemption detection**: What exact static check on a target repository's `scripts/check_docs_chain.py` determines whether `00-ROADMAP.md` is exempted (for example, checking skip-filename sets or front-matter exemption logic) without executing target scripts?
5. **Manifest and re-run idempotency**: When `.sdlc/guard.json` is omitted at repo root (stored only under `.sdlc/.backup/<UTC>/upstream/.sdlc/guard.json`) and `.claude/{skills,agents}` are consolidated symlinks to `../.agents/{skills,agents}`, what should `.sdlc/manifest.json` record so repeated `--adopt` or `--update` runs stay idempotent and clean?

---

## 6. Approval & Handover

- **Product Owner Review**: [x] Approved by Maintainer on 2026-12-07
- **Ready for Stage 2a (Spec)**: `docs/specs/2026-12-07-adopt-foreign-sdlc-polish-design.md`
