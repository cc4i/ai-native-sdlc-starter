---
name: drift-report
description: "Stage 6 (Maintain). Audit approved docs/specs/ specifications against the implementation code under the configured code_prefixes to surface semantic drift, missing features, incomplete models, and logic shortcuts. Invoke as /drift-report."
---

# Spec-to-Code Drift Audit Skill

Use this skill in Stage 6 (Maintain), after merges or refactors, to detect semantic drift between approved `docs/specs/*.md` and live code under the `code_prefixes` paths configured in `sdlc-guard.json` (never report guesses without direct file reads). Invoke it as `/drift-report` in Claude Code or Cursor, or delegate it to the `verifier` subagent.

## 🔍 Audit Categories

Inspect every active spec (`status: approved`, excluding `superseded` or `draft`) and classify observed discrepancies using `spec_path:section` vs `code_path:line` citations:

1. **Missing Features**: Accepted Gherkin scenarios or API/CLI contracts absent from implementation or tests.
2. **Incomplete Models**: Missing schema fields, validation rules, error codes, or edge-case guards promised by the spec.
3. **Logic Shortcuts**: Hardcoded bypasses, unapproved stubs, swallowed exceptions, or weakened assertions masking spec requirements.
4. **Architectural Divergence**: Module boundaries, persistence patterns, or call flows that evolved away from the spec's Mermaid diagram or contracts without a superseding amendment.

## 📋 Output Contract

- List specs audited, files inspected, and exact status (`CLEAN` or categorized findings with `spec_path:section` and `code_path:line`).
- Recommend concrete remediation: update code/tests to match spec, or draft a spec amendment / new Stage 1 intent if behavior intentionally changed.

## Do NOT use when
- Pre-merge review (→ `pr-review`).
- The spec is `draft` or `superseded`.
- You intend to fix drift in the same pass (→ report first; fixes go through `bug-fix` or a new intent).

## Output checklist
- [ ] Specs audited and files inspected listed.
- [ ] Each finding cites `spec_path:section`, `code_path:line`, and one of the 4 categories.
- [ ] Status `CLEAN` or findings.
- [ ] One remediation per finding (code fix via `bug-fix`, spec amendment, or new intent).
