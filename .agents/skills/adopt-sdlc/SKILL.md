---
name: adopt-sdlc
description: "Stage 6 (Maintain). Onboard an existing brownfield, polyglot, or custom-SDLC repository safely using --adopt --audit, auto-baselined forward-only gates, non-overlapping components, and conflict reconciliation. Invoke as /adopt-sdlc."
---

# Brownfield SDLC Adoption Skill

Use this skill when onboarding an existing brownfield, polyglot, or custom-SDLC repository onto AI-Native SDLC without clobbering existing CI pipelines, Makefiles, custom hooks, or historical artifacts. Invoke as `/adopt-sdlc` in Claude Code or Cursor.

## Process

1. **Preflight Audit (Read-Only)**:
   - Run `bootstrap.sh . --adopt --audit --json` (or `bash scripts/update-sdlc.sh --adopt --audit --json` when already installed) before modifying files.
   - Inspect `classification`, `detected_stacks`, `recommended_stack`, `recommended_components`, `gitignored_agents`, `case_mismatches`, `symlinked_directives`, `custom_scripts`, `custom_skills`, `custom_agents`, `existing_ci_workflows`, `historical_stats`, `auto_baseline_guard`, and `conflicts`.

2. **Preview and Apply Non-Overlapping Components**:
   - Dry-run first: `bootstrap.sh . --adopt --dry-run --yes`.
   - Keep `foreign-sdlc` repositories on `--components=baseline,surfaces` unless replacing custom validation scripts and CI; keep `brownfield` repos with existing non-SDLC workflows on `--components=baseline,surfaces,gates` (omit `--with-ci`) and `--stack=polyglot` when multiple stacks exist.
   - Apply once reviewed: `bootstrap.sh . --adopt --yes` (or pass explicit `--components=...`).
   - When `surfaces` is active and `.agents/` is un-ignored, `--adopt` consolidates physical `.claude/skills/` and `.claude/agents/` into `.agents/` with `../.agents/skills` and `../.agents/agents` symlinks: catalog skills and catalog agents are backed up and replaced directly, retired SDLC-pipeline agents (`retired-sdlc-agent`) are backed up and removed, bespoke skills/agents move into `.agents/` (`_agents/rules/*` remains untouched), and redundant `_agents/skills.json` and `_agents/agents.json` pointers are backed up and pruned or retired after symlinks succeed.
   - When `gates` is excluded (`not force`), `--adopt` skips unexempted `00-ROADMAP.md` (`roadmap-incompatible-docs-chain`), skips `.agents/hooks.json` when `_agents/hooks.json` exists (`existing-antigravity-hooks`) or writes a cwd-safe `PreToolUse`-only `.agents/hooks.json` invoking `.claude/hooks/guard.py`, and defers dormant `sdlc-guard.json` (`dormant-guard-config-deferred`), saving upstream references under `.sdlc/.backup/<UTC>/upstream/`.

3. **Reconcile Audit Conflicts**:
   - **Gitignored `.agents/` or trailing-slash `.claude/*`**: Confirm `.gitignore` (and global `core.excludesFile`) keeps `.agents/*`, `!.agents/skills/`, `!.agents/agents/`, `!.agents/hooks.json`, `!.claude/skills`, and `!.claude/agents` un-ignored via `git check-ignore`; if `ensure_agents_unignored` aborts, `.claude/` consolidation and `_agents/*.json` pruning stay skipped.
   - **Bespoke skills, `.agents/agents/`, and SDLC overlap**: Resolve `[MANUAL MIGRATION]` collisions, review `custom-agent-sdlc-check` warning items for overlap with catalog duties, and map retained bespoke `.agents/skills/` and `.agents/agents/` entries in `AGENTS.md` `## SDLC Trigger Matrix`.
   - **Lowercase `agents.md`, docs-chain cutoffs, and guard parity**: Preserve deliberate directive symlinks or set `agents_md_word_ceiling`, tomorrow cutoffs (`approval_stamp_since`, `spec_mermaid_since`, `spec_alternatives_since`, `feature_map_rule_from`), `allow_inherited_root_stamps`, `legacy_max_number`, and `docs_index_unspeced` in `sdlc-guard.json`; when `gates` is excluded and `sdlc-guard.json` was deferred, verify AST-inherited `auto_baseline_guard` rules (`guard-ast-dynamic`) in `.claude/hooks/guard.py`.
   - **Hook deduplication & custom scripts**: Merge missing rules from `.sdlc/.backup/<UTC>/upstream/` when `_agents/hooks.json` or customized `.agents/hooks.json` was kept.

4. **Verify and Activate Hooks**:
   - Run `python3 scripts/sdlc_doctor.py --json`, `python3 scripts/agent_surfaces.py check`, `python3 scripts/check_agents_md.py`, `python3 scripts/check_docs_chain.py`, and `python3 scripts/generate_docs_index.py --check` (or the repository's custom check script on `foreign-sdlc`).
   - Once checks pass, activate hooks with `bash scripts/install-hooks.sh` (or `bash scripts/update-sdlc.sh --adopt --activate-hooks --yes`).

## Do NOT use when
- Starting a greenfield project from scratch (use `bootstrap.sh` `init` without `--adopt`).
- Updating an already-managed repository without onboarding changes (use `bash scripts/update-sdlc.sh`).
- Auditing spec-to-code implementation drift on an already-onboarded repo (→ `drift-report`).

## Output checklist
- [ ] Read-only `--adopt --audit --json` output reviewed before any write.
- [ ] Non-overlapping `--components` selected (`baseline,surfaces` for custom SDLC; `ci` omitted when workflows exist).
- [ ] `.agents/` un-ignored; `.claude/` -> `.agents/` consolidation, `_agents/*.json` pruning, and `custom-agent-sdlc-check` items reconciled in `AGENTS.md` with `_agents/rules/*` untouched.
- [ ] `00-ROADMAP.md` skip (`roadmap-incompatible-docs-chain`), hook deduplication (`existing-antigravity-hooks` / `PreToolUse`-only `.agents/hooks.json`), and active or deferred `sdlc-guard.json` (`dormant-guard-config-deferred`, AST-inherited `auto_baseline_guard`) verified.
- [ ] `scripts/sdlc_doctor.py --json` and `scripts/check_docs_chain.py` pass before activating `core.hooksPath`.
