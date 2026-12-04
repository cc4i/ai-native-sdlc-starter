# @PROJECT_NAME@ Feature Map

**Verified against `0000000` (@DATE_TODAY@).**

Living user-facing and developer-facing surface inventory for **@PROJECT_NAME@**.
`@SDLC_SCRIPTS_REL@/check_feature_map.py` enforces that branches modifying surface paths defined in `@SURFACE_CFG_REL@` update this file (or provide a `Feature-map: none - <reason>` git commit trailer).

---

## 1. Developer Commands (`Makefile`)

- `make verify`: Single-command verification loop (docs chain, index, directives, boundaries, feature map, lint, tests).
- `make eval`: Continuous AI regression evaluation suite.
- `make audit`: Artifact chain, directive, boundary, and feature-map checks.
- `make update-sdlc`: Safely upgrade managed SDLC scripts and templates (`@SDLC_SCRIPTS_REL@/update-sdlc.sh`).
- `make new-intent TITLE="..."`: Scaffold `docs/intent/YYYY-MM-DD-<slug>-intent.md`.

## 2. Automation & SDLC Gates (`@SDLC_SCRIPTS_REL@/`)

- Dual-harness safety guard: `@SDLC_SCRIPTS_REL@/agent_guard.py` + `@GUARD_CFG_REL@` (`.claude/settings.json` & `.agents/hooks.json`); `@SDLC_SCRIPTS_REL@/agent_surfaces.py` keeps skills, subagents, and adapters consistent.
- Docs & directive gates: `@SDLC_SCRIPTS_REL@/check_docs_chain.py`, `@SDLC_SCRIPTS_REL@/generate_docs_index.py`, `@SDLC_SCRIPTS_REL@/check_agents_md.py`.
- Configurable Tier 2 gates: `@SDLC_SCRIPTS_REL@/check_feature_map.py`, `@SDLC_SCRIPTS_REL@/mypy_ratchet.py`, `@SDLC_SCRIPTS_REL@/check_affected_tests.py`, `@SDLC_SCRIPTS_REL@/check_boundaries.py`.
