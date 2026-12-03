# Stage 1: Intent Artifacts (`intent/`)

This directory houses all Stage 1 intents: raw user problems, business requests, bug reports, and incident remediation intents.

## 🎯 Rules
1. **Originator's Voice**: Captured in plain language using [`../templates/intent.template.md`](../templates/intent.template.md) (incidents: [`../templates/incident-intent.template.md`](../templates/incident-intent.template.md)).
2. **Interview First**: Run the `intent-capture` skill (`/intent-capture` in Claude Code or Cursor, or ask any agent by name) or the `product-owner` subagent to interview you before drafting. `make new-intent TITLE="..."` scaffolds the file.
3. **Commit & Sign-off**: Every intent carries YAML front matter (`slug`, `kind: intent`, `status`). The Product Owner sets `status: accepted` before work advances to Stage 2a (`docs/specs/`). Regenerate `docs/INDEX.md` with `python3 scripts/generate_docs_index.py` after adding one.

## 📄 File Naming Convention
- `YYYY-MM-DD-<slug>-intent.md` (e.g., `2026-12-01-claims-status-intent.md`)
- `YYYY-MM-DD-incident-<slug>-intent.md` for incident intents, drafted by hand from the incident template
- Legacy numbered files (`000`–`012`) predate YAML front matter and are grandfathered.
