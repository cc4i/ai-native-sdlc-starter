# @PROJECT_NAME@

[![SDLC: AI-Native](https://img.shields.io/badge/SDLC-AI--Native-brightgreen.svg)](docs/plans/00-ROADMAP.md)

Project: **@PROJECT_NAME@**  
Stack: **@STACK@**

---

## 🚀 Quickstart & Verification Commands

```bash
# Run full verification loop (gates + lint + tests)
make verify

# Run automated tests
make test

# Run continuous AI evaluations
make eval

# Check telemetry control bands
make check-bands

# Safely update managed SDLC engine files
make update-sdlc ARGS="--dry-run"

# Scaffold new feature intent (YYYY-MM-DD-<slug>-intent.md)
make new-intent TITLE="My Feature Name"
```

---

## 📁 Repository Structure & Artifact Chain

- `docs/intent/`: Originator problem statements & requirements.
- `docs/specs/`: Technical specifications with Gherkin scenarios.
- `docs/plans/`: Micro-stepped TDD execution plans and roadmap (`docs/plans/00-ROADMAP.md`).
- `docs/reviews/`: PR Review audit reports.
- `@REVIEW_REL@`: Code review severity policy (Blocker, Important, Nit).
- `docs/FEATURE-MAP.md`: Living feature surface map enforced by `@SDLC_SCRIPTS_REL@/check_feature_map.py`.
- `docs/INDEX.md`: Generated artifact index (`@SDLC_SCRIPTS_REL@/generate_docs_index.py`).
- `docs/references/lessons.md`: Post-mortems and empirical measurements.
- `docs/references/operational-recipes.md`: Hardening templates (.env parity, test-DB flock, offline CI).
- `docs/references/companion-plugins.md`: Optional non-blocking companion plugin integrations.
- `@GUARD_CFG_REL@`: Safety guard configuration for Claude Code and Antigravity (`@SDLC_SCRIPTS_REL@/agent_guard.py`), including the `code_prefixes` that require an approved plan.
- `.github/workflows/sdlc-ci.yml`: Generated CI with the `Docs & SDLC Gates (zero-dependency)` and `Verify Review Policies & Harness` checks; bootstrap with `--no-ci` to skip it, or run `--update --with-ci` to restore it.

---

## 🧩 Optional Companion Plugins (Recommended, Not Required)

External companion plugins enhance Stage 1 ideation, Goldfish adversarial review, and drift detection while leaving `make verify` and `make eval` non-blocking when omitted. See `docs/references/companion-plugins.md` for full setup details:

@COMPANION_PLUGINS@

---

## 🤖 Universal Agent Directives

- **Rules**: `AGENTS.md` is the single rulebook (SDLC Trigger Matrix, Tool Support Matrix, Companion Plugin Overlay). `CLAUDE.md` imports it for Claude Code.
- **Skills**: `.agents/skills/` (Claude Code via the `.claude/skills` symlink; run any skill as `/<skill-name>` in Claude Code and Cursor).
- **Subagents**: `.agents/agents/` (`product-owner`, `architect`, `engineer`, `verifier`; Claude Code and Cursor via the `.claude/agents` symlink).
- **Safety guard**: `@SDLC_SCRIPTS_REL@/agent_guard.py` wired in `.claude/settings.json` (Claude Code) and `.agents/hooks.json` (Antigravity).
- **Consistency**: `python3 @SDLC_SCRIPTS_REL@/agent_surfaces.py check` runs in `make verify`; `sync` rebuilds symlinks and adapters.
