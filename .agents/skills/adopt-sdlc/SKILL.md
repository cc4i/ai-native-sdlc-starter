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
   - Keep `foreign-sdlc` repositories on `--components=baseline,surfaces` unless explicitly replacing custom validation scripts and CI.
   - Keep `brownfield` repositories with existing non-SDLC workflows on `--components=baseline,surfaces,gates` (without `--with-ci`) and `--stack=polyglot` when multiple stacks exist.
   - Apply once reviewed: `bootstrap.sh . --adopt --yes` (or pass explicit `--components=...`).

3. **Reconcile Audit Conflicts**:
   - **Gitignored `.agents/` or trailing-slash `.claude/*`**: Confirm `.gitignore` keeps `.agents/*`, `!.agents/skills/`, `!.agents/agents/`, `!.agents/hooks.json`, `!.claude/skills`, and `!.claude/agents` un-ignored via `git check-ignore`.
   - **Lowercase `agents.md` or symlinked directives**: Preserve existing symlinks unless migrating deliberately to canonical `AGENTS.md`; set `agents_md_word_ceiling` in `sdlc-guard.json` when baseline directives exceed 2500 words.
   - **Historical docs-chain & index entries**: Keep `auto_baseline_guard` tomorrow cutoffs (`approval_stamp_since`, `spec_mermaid_since`, `spec_alternatives_since`, `feature_map_rule_from`), `allow_inherited_root_stamps`, `legacy_max_number`, and `docs_index_unspeced` in `sdlc-guard.json`.
   - **Custom hooks or scripts**: Merge missing rules manually from `.sdlc/.backup/<UTC>/upstream/` or point `.agents/hooks.json` at custom hook scripts rather than overwriting bespoke guards.

4. **Verify and Activate Hooks**:
   - Run `python3 scripts/sdlc_doctor.py --json`, `python3 scripts/agent_surfaces.py check`, `python3 scripts/check_agents_md.py`, `python3 scripts/check_docs_chain.py`, and `python3 scripts/generate_docs_index.py --check`.
   - Once checks pass, activate hooks with `bash scripts/install-hooks.sh` (or `bash scripts/update-sdlc.sh --adopt --activate-hooks --yes`).

## Do NOT use when
- Starting a greenfield project from scratch (use `bootstrap.sh` `init` without `--adopt`).
- Updating an already-managed repository without onboarding changes (use `bash scripts/update-sdlc.sh`).
- Auditing spec-to-code implementation drift on an already-onboarded repo (→ `drift-report`).

## Output checklist
- [ ] Read-only `--adopt --audit --json` output reviewed before any write.
- [ ] Non-overlapping `--components` selected (`baseline,surfaces` for custom SDLC; `ci` omitted when workflows exist).
- [ ] `sdlc-guard.json` reviewed (`code_prefixes`, `allow_inherited_root_stamps`, `agents_md_word_ceiling`, `docs_index_unspeced`, cutoffs).
- [ ] `.agents/` un-ignored and all `conflicts` resolved or documented.
- [ ] `scripts/sdlc_doctor.py --json` and `scripts/check_docs_chain.py` pass before activating `core.hooksPath`.
