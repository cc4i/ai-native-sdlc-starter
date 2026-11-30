---
slug: sdlc-codahive-graduation
kind: intent
status: accepted
---

# Intent: Graduate Battle-Tested SDLC Controls from CodaHive (Tiers 1-3)

**Author**: @chuancc / Antigravity  
**Date**: 2026-11-30  
**Status**: Accepted  
**Target Milestone**: v1.2-sdlc-hardening  

---

## 1. Problem Statement

Production use of the AI-Native SDLC across 344 commits and 122 plans in CodaHive exposed concrete enforcement gaps that remain open in `project-start`:

- **Current State**:
  - `scripts/agent_guard.py` intercepts only Antigravity `run_command` calls for `git add -A/.` and `git commit -a`. Claude Code has no `.claude/settings.json` hook wiring, file writes are unguarded, agents can self-approve or skip plans, direct commits/pushes to `main` are not blocked at tool time, and `gh pr merge --squash`/`--rebase` is not prevented from orphaning `shipped:` SHAs.
  - `scripts/check-artifacts.sh` emits non-blocking warnings and exits `0` on missing spec/plan linkages or missing `shipped:` hashes. `.githooks/pre-commit` only checks that at least one `NNN-*.md` file exists anywhere in `docs/{intent,specs,plans}`, which becomes a permanent no-op after milestone `000`.
  - Sequential `NNN-` artifact numbering collides across parallel feature branches.
  - `docs/plans/00-ROADMAP.md` is hand-maintained and drifts; `README.md` and multi-agent directives lack automated path, Python/tool version-pin, case-sensitivity, and word-ceiling verification.
  - `GEMINI.md` directs agents to append repeated mistakes inline, causing unbounded context growth.
  - `evals/run_evals.py` checks static template headers and two snippet cases without dataset SHA-256 locks, anti-contamination checks, or planted-fault grader self-tests.
  - No mechanical gates exist for product surface truth (`docs/FEATURE-MAP.md`), monotonic type-error ratcheting (`mypy`), AST-resolved affected tests, layered import boundaries, or opt-in cryptographic live E2E receipts.
- **User Pain / Friction**:
  - Teams bootstrapping new projects from `project-start` inherit advisory prose guardrails that AI coding agents routinely route around under real multi-PR velocity.
- **Impact & Urgency**:
  - Closing these loopholes in the starter template and `bootstrap.sh` immediately protects every new project initialized from `project-start`.

---

## 2. Proposed Outcome

Graduate 14 proven SDLC mechanisms from CodaHive into `project-start` across three phased tiers:

- **Phase 1 (Tier 1 Core Controls)**: Universal, zero-dependency enforcement upgrades active by default:
  1. Dual-harness `PreToolUse` guard (`scripts/agent_guard.py` + `.claude/settings.json` + `.gemini/hooks.json`) with 3-part hard pause before code edits, `main`-branch protection, and no-squash/rebase merge guard.
  2. YAML front matter contract and stdlib `scripts/check_docs_chain.py` enforcing per-kind state machines, slug consistency, Git `shipped:` SHA reachability, dead-citation scanning, and bidirectional plan checkboxes.
  3. Conflict-free `scripts/generate_docs_index.py` producing `docs/INDEX.md` with `--check` CI lockfile verification.
  4. `scripts/check_agents_md.py` validating backticked paths, Python/ruff/mypy version pins, case-exact Git tracking, and word ceilings across directives and `README.md`.
  5. Three-way knowledge routing taxonomy and dedicated `docs/references/lessons.md` post-mortem ledger.
  6. Upgraded read-only `verifier` / `auditor` subagent contract and behavioral `tdd` skill (pre-agreed seams, vertical slices, boundary-only mocking, anti-tautology rules).
  7. `.gitignore` `.claude/*` team-vs-personal split plus CI personal-config and home-path leak check.
- **Phase 2 (Tier 2 Configurable Controls & Operational Recipes)**: Declarative, stack-adaptable engineering gates:
  8. `docs/FEATURE-MAP.md` + config-driven `scripts/check_feature_map.py` (registry/surface triggers, native git-trailer waivers, exit `1` vs `3` split).
  9. Generic monotonic `scripts/mypy_ratchet.py`.
  10. Config-driven AST `scripts/check_affected_tests.py` (Python AST symbols + TypeScript reverse-import graph).
  11. Config-driven AST architectural boundary ratchet (`scripts/check_boundaries.py`).
  12. Operational recipes: spec-amendment-on-removal rule, bidirectional `.env.example` parity test pattern, concurrent test-DB `flock` pattern, and hardened CI workflow practices.
- **Phase 3 (Tier 3 Opt-In Addons & `bootstrap.sh` Packaging)**:
  13. Opt-in cryptographic live verification receipt verifier (`scripts/verify_live_receipt.py`, `schema_version: 2`) and static route/API coverage audit blueprint.
  14. Opt-in eval SHA-256 lock, held-out anti-contamination scanner (`scripts/audit_eval_integrity.py`), and reference-solution / planted-fault mutant grader meta-validation (`scripts/validate_eval_graders.py`).
  15. Synchronized `bootstrap.sh` and `scripts/bootstrap.sh` shipping Tiers 1-2 by default and gating Tier 3 behind `--with-live-gate` and `--with-eval-integrity`.

---

## 3. Affected Users & Systems

- **Target Personas / Users**: Human engineers, tech leads, and autonomous coding agents (Antigravity, Claude Code, DeepSeek Harness, Codex, Cursor, Copilot) working in `project-start` or projects bootstrapped via `bootstrap.sh`.
- **Affected Systems / Services**:
  - `scripts/`, `.githooks/`, `.claude/`, `.gemini/`, `.agents/`, `.github/workflows/`, `docs/`, `evals/`, `tests/`, `Makefile`, `bootstrap.sh`, `.gitignore`.
- **Third-Party Dependencies**: None added to core SDLC scripts (all Tier 1-3 gate scripts use Python 3.14 standard library only so dependency-free CI jobs run before package installation).

---

## 4. Constraints & Boundaries

- **Backward Compatibility**:
  - Existing artifacts `000` through `012` under `docs/{intent,specs,plans,reviews}/` are grandfathered cleanly without retroactive rewrites or fabricated timestamps.
  - New artifacts use `YYYY-MM-DD-<slug>-<kind>.md` naming with YAML front matter (`slug`, `kind`, `status`, plus `parent`/`shipped` for plans).
  - Existing `tests/` and `evals/eval-config.json` assertions must remain green.
- **Multi-Agent Support Preservation**:
  - Retain `project-start`'s distinct multi-agent directives (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `DSH.md`, `CODEX.md`, `.cursorrules`, `.cursor/rules/sdlc.mdc`, `.github/copilot-instructions.md`). Do not replace them with a single symlinked `agents.md`.
- **Fail-Open Hook Safety & Bidirectional Testing**:
  - `PreToolUse` hooks must fail open on malformed payloads or missing optional dependencies while deterministically blocking real violations, backed by bidirectional tests (both block and neighboring allow cases).
- **Security & Privacy**:
  - Zero hardcoded user home paths (`/Users/...`, `/home/...`), secrets, or internal corporate URLs (such as `airlock-proxy.uplink.goog`) anywhere in tracked files.
- **Out of Scope**:
  - CodaHive house style preferences as hard defaults (em-dash bans, `Co-Authored-By` trailer bans) unless configured as opt-in disabled-by-default rules.
  - CodaHive product/domain code (Digital People, Roundtable, Vanguard, `check_pure_plugin_core.py`, 13 Playwright user journeys, Harbor 42-task dataset).

---

## 5. Open Questions & Assumptions

Resolved during requirements alignment on 2026-11-30:
1. **Artifact naming**: `YYYY-MM-DD-<slug>-<kind>.md` for all new initiatives; `000`-`012` grandfathered.
2. **Plan phasing**: One intent + one spec split into 3 phased plans (`phase-1` Tier 1, `phase-2` Tier 2, `phase-3` Tier 3).
3. **Bootstrap packaging**: Tiers 1-2 enabled by default in `bootstrap.sh`; Tier 3 opt-in via `--with-live-gate` and `--with-eval-integrity`.

---

## 6. Approval & Handover

- **Product Owner Review**: [x] Approved by @chuancc on 2026-11-30 (scope: Tiers 1-3, date+slug naming, 3 phased plans, opt-in Tier 3 bootstrap flags)
- **Ready for Stage 2 (Design)**: `docs/specs/2026-11-30-sdlc-codahive-graduation-design.md`
